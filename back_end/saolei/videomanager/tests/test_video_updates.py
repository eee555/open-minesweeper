from datetime import datetime, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

from django.db import transaction
from django.test import override_settings, SimpleTestCase, TestCase
from redis.client import Pipeline
from redis.exceptions import ConnectionError as RedisConnectionError

from common.apscheduler import cleanup_video_updates
from config.text_choices import Tournament_TextChoices
from identifier.models import Identifier
from identifier.services import bind_identifier, unbind_identifier
from msuser.models import UserMS
from tournament.models import Tournament
from tournament.services import reveal_videos_for_tournament
from userprofile.models import UserProfile
from ..cache import cache, serialize_video_update, video_updates_cache, VIDEO_UPDATES_MIN_KEEP, VIDEO_UPDATES_RETENTION_MS, VideoUpdatesCache
from ..models import ExpandVideoModel, VideoModel


class VideoUpdatesCacheTests(SimpleTestCase):
    def setUp(self):
        self.updates = VideoUpdatesCache(f'test:video-updates:{uuid4().hex}')
        self.addCleanup(cache.delete, self.updates.key, self.updates.metadata_key)
        self.now = 1_900_000_000_000
        self.enterContext(patch('videomanager.cache.video_update_timestamp', side_effect=lambda: self.now))

    def video(self, video_id, *, missing=False):
        if missing:
            return {'id': video_id}
        return {'id': video_id, 'player_id': 1, 'state': 'c', 'upload_time': '2026-12-03T00:00:00.123456+00:00', 'ongoing_tournament': False}

    def seed(self, scores, *, missing_ids=()):
        cache.zadd(self.updates.key, scores)
        cache.hset(self.updates.metadata_key, mapping={video_id: json.dumps({key: value for key, value in self.video(video_id, missing=video_id in missing_ids).items() if key != 'id'}) for video_id in scores})

    def test_bulk_write_deduplicates_and_publication_time_never_goes_backwards(self):
        self.updates.add_bulk([self.video(1), self.video(2), self.video(1)])
        self.now += 1
        self.updates.add_bulk([self.video(1, missing=True)])
        self.now -= 1
        self.updates.add_bulk([self.video(3)])
        rows = self.updates.since(self.now)
        self.assertEqual([(row['id'], row['updated_at']) for row in rows], [(2, self.now), (1, self.now + 1), (3, self.now + 1)])
        self.assertEqual(rows[1], {'id': 1, 'updated_at': self.now + 1})
        self.assertEqual(cache.hget(self.updates.metadata_key, 1), b'{}')
        self.assertEqual(rows[0]['upload_time'], self.video(2)['upload_time'])

    def test_query_includes_boundary_and_retained_old_rows_without_truncating(self):
        cutoff = self.now - VIDEO_UPDATES_RETENTION_MS
        self.seed({1: cutoff - 1, 2: cutoff, 3: self.now - 1})
        self.updates.add_bulk(self.video(video_id) for video_id in range(4, 2005))
        rows = self.updates.since(0)
        self.assertEqual(len(rows), 2004)
        self.assertEqual([row['id'] for row in rows[:3]], [1, 2, 3])
        self.assertEqual(self.updates.since(cutoff)[0]['id'], 2)
        self.assertEqual(len(self.updates.since(self.now)), 2001)
        self.assertEqual(self.updates.since(self.now + 1), [])
        self.assertEqual(cache.zcard(self.updates.key), 2004)

    def test_latest_returns_the_top_1000_in_newest_first_order(self):
        self.seed({video_id: self.now + video_id for video_id in range(1, 2001)})
        self.assertEqual([row['id'] for row in self.updates.latest()], list(range(2000, 1000, -1)))

    def test_cleanup_removes_only_expired_excess_and_matching_metadata(self):
        cutoff = self.now - VIDEO_UPDATES_RETENTION_MS
        self.seed({1: cutoff - 1, 2: cutoff, **dict.fromkeys(range(3, 2004), self.now)})
        with patch.object(video_updates_cache, 'key', self.updates.key):
            self.assertEqual(cleanup_video_updates(), 1)
        self.assertFalse(cache.hexists(self.updates.metadata_key, 1))
        self.assertTrue(cache.hexists(self.updates.metadata_key, 2))
        self.assertEqual(cache.zcard(self.updates.key), 2002)
        self.assertEqual(self.updates.trim(), 0)

    def test_cleanup_always_keeps_latest_1000_including_deletions(self):
        for size in (1, 999, 1000, 1001, 2505):
            with self.subTest(size=size):
                cache.delete(self.updates.key, self.updates.metadata_key)
                self.seed({video_id: self.now - VIDEO_UPDATES_RETENTION_MS - 10000 + video_id for video_id in range(1, size + 1)}, missing_ids=[size])
                self.assertEqual(self.updates.trim(), max(0, size - VIDEO_UPDATES_MIN_KEEP))
                rows = self.updates.latest()
                self.assertEqual(len(rows), min(size, VIDEO_UPDATES_MIN_KEEP))
                self.assertEqual(rows[0]['id'], size)
                self.assertEqual(set(rows[0]), {'id', 'updated_at'})
                self.assertEqual(cache.hlen(self.updates.metadata_key), len(rows))
                self.assertEqual(len(self.updates.since(0)), len(rows))

    def test_write_failure_is_logged_without_raising(self):
        with patch.object(cache, 'transaction', side_effect=RedisConnectionError('offline')), self.assertLogs('videomanager', level='ERROR'):
            self.updates.add_bulk([self.video(1), self.video(2)])

    def test_missing_metadata_keeps_the_changed_id_for_local_invalidation(self):
        self.updates.add_bulk([self.video(1), self.video(2)])
        cache.hdel(self.updates.metadata_key, 1)
        self.assertEqual(self.updates.since(self.now)[0], {'id': 1, 'updated_at': self.now})
        self.assertEqual(self.updates.latest()[0]['id'], 2)

    def test_peak_bulk_write_uses_two_native_batch_commands(self):
        commands = []
        execute = Pipeline.execute

        def capture(pipe, *args, **kwargs):
            commands.extend(command for command, options in pipe.command_stack)
            return execute(pipe, *args, **kwargs)

        with patch.object(Pipeline, 'execute', new=capture):
            self.updates.add_bulk(self.video(video_id) for video_id in range(1, 40001))
        self.assertEqual([command[0] for command in commands], ['ZADD', 'HSET'])
        self.assertEqual(cache.zcard(self.updates.key), 40000)
        self.assertEqual(cache.hlen(self.updates.metadata_key), 40000)
        self.assertEqual(len(self.updates.latest()), VIDEO_UPDATES_MIN_KEEP)

    def test_concurrent_publication_rechecks_latest_timestamp(self):
        execute = Pipeline.execute
        concurrent_write = False
        future = self.now + 10

        def publish_concurrently(pipe, *args, **kwargs):
            nonlocal concurrent_write
            if not concurrent_write:
                concurrent_write = True
                with patch('videomanager.cache.video_update_timestamp', return_value=future):
                    self.updates.add_bulk([self.video(2, missing=True)])
            return execute(pipe, *args, **kwargs)

        with patch.object(Pipeline, 'execute', new=publish_concurrently):
            self.updates.add_bulk([self.video(1)])
        rows = self.updates.since(future)
        self.assertEqual([(row['id'], row['updated_at']) for row in rows], [(1, future), (2, future)])
        self.assertEqual(rows[1], {'id': 2, 'updated_at': future})

    def test_cleanup_rechecks_refreshed_entries_and_concurrent_cleanup(self):
        for operation in ('refresh', 'cleanup'):
            with self.subTest(operation=operation):
                cache.delete(self.updates.key, self.updates.metadata_key)
                cutoff = self.now - VIDEO_UPDATES_RETENTION_MS
                self.seed({video_id: cutoff - 2000 + video_id for video_id in range(1, 1002)})
                execute = Pipeline.execute
                concurrent_change = False

                def change_concurrently(pipe, *args, operation=operation, execute=execute, **kwargs):
                    nonlocal concurrent_change
                    if not concurrent_change:
                        concurrent_change = True
                        if operation == 'refresh':
                            self.updates.add_bulk([self.video(1, missing=True)])
                        else:
                            self.updates.trim()
                    return execute(pipe, *args, **kwargs)

                with patch.object(Pipeline, 'execute', new=change_concurrently):
                    self.assertEqual(self.updates.trim(), 1 if operation == 'refresh' else 0)
                self.assertEqual(cache.zcard(self.updates.key), VIDEO_UPDATES_MIN_KEEP)
                self.assertEqual(cache.hlen(self.updates.metadata_key), VIDEO_UPDATES_MIN_KEEP)
                if operation == 'refresh':
                    self.assertEqual(self.updates.latest()[0]['id'], 1)
                    self.assertEqual(self.updates.latest()[0], {'id': 1, 'updated_at': self.now})
                    self.assertIsNone(cache.zscore(self.updates.key, 2))
                else:
                    self.assertIsNone(cache.zscore(self.updates.key, 1))

    def test_hourly_scheduler_executes_cleanup_directly(self):
        from common.apscheduler import register_jobs

        scheduler = MagicMock(timezone=timezone.utc)
        with patch('common.apscheduler.DjangoJob.objects'):
            register_jobs(scheduler)
        job = next(item for item in scheduler.add_job.call_args_list if item.kwargs.get('id') == 'cleanup_video_updates_hourly')
        self.assertIs(job.args[0], cleanup_video_updates)
        trigger = job.kwargs['trigger']
        start = datetime(2026, 12, 3, 12, 15, tzinfo=timezone.utc)
        first = trigger.get_next_fire_time(None, start)
        self.assertEqual(first, datetime(2026, 12, 3, 13, tzinfo=timezone.utc))
        self.assertEqual(trigger.get_next_fire_time(first, first), datetime(2026, 12, 3, 14, tzinfo=timezone.utc))
        with patch('common.apscheduler.video_updates_cache') as cleanup_cache:
            cleanup_cache.trim.return_value = 3
            self.assertEqual(cleanup_video_updates(), 3)
        cleanup_cache.trim.assert_called_once_with()


@override_settings(RATELIMIT_ENABLE=False)
class VideoUpdatesTests(TestCase):
    def setUp(self):
        self.now = 1_900_000_000_000
        directory = self.enterContext(TemporaryDirectory())
        self.enterContext(override_settings(TOP_RANKING_LOCK_PATH=Path(directory) / 'ranking.sqlite3'))
        self.enterContext(patch('videomanager.cache.video_update_timestamp', side_effect=lambda: self.now))
        self.enterContext(patch.object(video_updates_cache, 'key', f'test:video-updates:{uuid4().hex}'))
        self.addCleanup(cache.delete, video_updates_cache.key, video_updates_cache.metadata_key)
        for target in (
            'speedranking.services._sync_video', 'effranking.services._sync_video',
            'customranking.services.sync_video', 'medal.signals.enqueue_player_refresh',
        ):
            self.enterContext(patch(target))
        with self.captureOnCommitCallbacks(execute=True):
            self.userms = UserMS.objects.create()
            self.user = UserProfile.objects.create_user(username='video-updates', email='updates@example.com', userms=self.userms)
            self.public = self.create_video()
            self.private = self.create_video(ongoing=True)
        self.now += 100

    def create_video(self, *, ongoing=False, player=None):
        return VideoModel.objects.create(
            player=player or self.user, video=ExpandVideoModel.objects.create(identifier='updates-fixture'),
            file='videos/updates-fixture.evf', software='e', level='b', state='d',
            bv=4, timems=1000, ongoing_tournament=ongoing,
        )

    def read(self, since=0, *, full=False):
        response = self.client.get('/api/video/updates', {'since': since})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertIn('no-store', response['Cache-Control'])
        payload = response.json()
        self.assertEqual(set(payload), {'next_since', 'items'})
        rows = payload['items']
        self.assertTrue(all('updated_at' not in row for row in rows))
        self.assertTrue(all('deleted' not in row for row in rows))
        return rows if full else [row['id'] for row in rows]

    def test_create_and_actual_public_field_changes_are_published(self):
        self.assertEqual(self.read(), [self.public.pk])
        for field, value in (('version', 'new parser'), ('cell8', 2), ('board', b'\x01' * 8), ('timems', 1200)):
            self.now += 1
            with self.subTest(field=field), self.captureOnCommitCallbacks(execute=True):
                setattr(self.public, field, value)
                self.public.save(update_fields=[field])
            self.assertEqual(self.read(self.now), [self.public.pk])

    def test_expected_win_metrics_publish_incremental_updates(self):
        self.assertEqual(self.read(), [self.public.pk])
        cases = [({'ebspw': 12.5}, ['ebspw']), ({'etpw': 3.25}, ['etpw']), ({'ebspw': 15.0, 'etpw': 4.0}, ['ebspw', 'etpw']), ({'etpw': 5.0}, None)]
        for values, update_fields in cases:
            self.now += 1
            with self.subTest(update_fields=update_fields), self.captureOnCommitCallbacks(execute=True):
                for field, value in values.items():
                    setattr(self.public, field, value)
                self.public.save(update_fields=update_fields)
            self.assertEqual(self.read(self.now), [self.public.pk])

    def test_dynamic_metadata_is_available_with_update_ids(self):
        row = self.read(full=True)[0]
        self.assertEqual(row['player'], self.user.pk)
        existing = self.client.get('/api/video/abstractbulk', {'first': self.public.pk, 'count': 1}).json()[0]
        self.assertEqual(row['upload_time'], existing['upload_time'])
        self.assertEqual(row['state'], self.public.state)
        self.assertFalse(row['ongoing_tournament'])

    def test_latest_cursor_drives_incremental_refresh_and_replays_same_millisecond_changes(self):
        latest = self.client.get('/api/video/updates/latest').json()
        self.assertEqual(set(latest), {'next_since', 'items', 'since_index'})
        self.assertEqual(latest['next_since'], self.now - 100)
        self.assertNotIn('updated_at', latest['items'][0])
        with self.captureOnCommitCallbacks(execute=True):
            self.public.state = 'a'
            self.public.save(update_fields=['state'])
        changes = self.client.get('/api/video/updates', {'since': latest['next_since']}).json()
        self.assertEqual(changes['next_since'], self.now)
        self.assertEqual([row['id'] for row in changes['items']], [self.public.pk])
        self.assertEqual(changes['items'][0]['state'], 'a')
        with self.captureOnCommitCallbacks(execute=True):
            other = self.create_video()
        replay = self.client.get('/api/video/updates', {'since': changes['next_since']}).json()
        self.assertEqual(replay['next_since'], changes['next_since'])
        self.assertEqual({row['id'] for row in replay['items']}, {self.public.pk, other.pk})

    def test_latest_since_index_splits_the_full_window(self):
        base = self.now
        with self.captureOnCommitCallbacks(execute=True):
            other = self.create_video()
        latest = self.client.get('/api/video/updates/latest', {'since': base - 100}).json()
        self.assertEqual([row['id'] for row in latest['items']], [other.pk, self.public.pk])
        self.assertEqual(latest['since_index'], 2)
        self.assertEqual(latest['next_since'], base)

        self.now += 1
        with self.captureOnCommitCallbacks(execute=True):
            newest = self.create_video()
        narrowed = self.client.get('/api/video/updates/latest', {'since': base}).json()
        self.assertEqual([row['id'] for row in narrowed['items']], [newest.pk, other.pk, self.public.pk])
        self.assertEqual(narrowed['since_index'], 2)

        replay = self.client.get('/api/video/updates/latest', {'since': self.now}).json()
        self.assertEqual(replay['since_index'], 1)
        empty = self.client.get('/api/video/updates/latest', {'since': self.now + 1}).json()
        self.assertEqual(empty['next_since'], self.now + 1)
        self.assertEqual([row['id'] for row in empty['items']], [newest.pk, other.pk, self.public.pk])
        self.assertEqual(empty['since_index'], 0)

    def test_empty_responses_keep_supplied_cursor_and_empty_latest_starts_at_zero(self):
        since = self.now + 1000
        self.assertEqual(self.client.get('/api/video/updates', {'since': since}).json(), {'next_since': since, 'items': []})
        cache.delete(video_updates_cache.key, video_updates_cache.metadata_key)
        self.assertEqual(self.client.get('/api/video/updates/latest').json(), {'next_since': 0, 'items': [], 'since_index': 0})
        self.assertEqual(self.client.get('/api/video/updates', {'since': since}).json(), {'next_since': since, 'items': []})

    def test_cursor_uses_maximum_read_timestamp_before_visibility_filtering(self):
        video_updates_cache.add_bulk([serialize_video_update(self.private)])
        for path, params in (('/api/video/updates', {'since': 0}), ('/api/video/updates/latest', {})):
            with self.subTest(path=path):
                response = self.client.get(path, params)
                self.assertEqual(response.status_code, 200, response.content)
                payload = response.json()
                self.assertEqual(payload['next_since'], self.now)
                self.assertEqual([row['id'] for row in payload['items']], [self.public.pk])
                self.assertNotIn('updated_at', payload['items'][0])

    def test_latest_limits_before_deleted_records_and_keeps_oldest_floor(self):
        rows = [{'id': self.private.pk + 10000 + index} for index in range(1000)]
        video_updates_cache.add_bulk(rows)
        response = self.client.get('/api/video/updates/latest')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['next_since'], self.now)
        self.assertEqual(len(response.json()['items']), 1000)
        self.assertEqual(response.json()['items'], sorted(rows, key=lambda row: str(row['id']), reverse=True))
        self.assertNotIn(self.public.pk, {row['id'] for row in response.json()['items']})
        self.now += VIDEO_UPDATES_RETENTION_MS + 1
        self.assertEqual(video_updates_cache.trim(), 1)
        self.assertEqual(len(self.read()), 1000)
        self.assertEqual(len(self.client.get('/api/video/updates/latest').json()['items']), 1000)

    def test_latest_uses_modification_order_for_every_public_state(self):
        with self.captureOnCommitCallbacks(execute=True):
            other = self.create_video()
        self.now += 1
        with self.captureOnCommitCallbacks(execute=True):
            self.public.state = 'a'
            self.public.save(update_fields=['state'])
        response = self.client.get('/api/video/updates/latest')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual([row['id'] for row in response.json()['items']], [self.public.pk, other.pk])
        self.assertEqual(response.json()['items'][0]['state'], 'a')

    def test_same_values_and_internal_storage_changes_do_not_publish(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.public.save(update_fields=['timems'])
            self.public.stored_file_size = 100
            self.public.compression_failed = True
            self.public.save(update_fields=['stored_file_size', 'compression_failed'])
        self.assertEqual(self.read(self.now), [])

    def test_expanded_identifiers_publish_but_admin_only_fields_do_not(self):
        for field, value in (('identifier', 'changed'), ('tournament_identifier', ['new-token'])):
            self.now += 1
            with self.captureOnCommitCallbacks(execute=True):
                setattr(self.public.video, field, value)
                self.public.video.save(update_fields=[field])
            self.assertEqual(self.read(self.now), [self.public.pk])
        self.now += 1
        with self.captureOnCommitCallbacks(execute=True):
            self.public.video.save(update_fields=['identifier'])
            self.public.video.freeze_reason = 'staff note'
            self.public.video.save(update_fields=['freeze_reason'])
        self.assertEqual(self.read(self.now), [])

    def test_changes_are_not_published_before_commit_or_after_rollback(self):
        with self.captureOnCommitCallbacks(execute=True):
            with self.assertRaisesMessage(RuntimeError, 'rollback'), transaction.atomic():
                self.public.version = 'rolled back'
                self.public.save(update_fields=['version'])
                self.public.video.identifier = 'rolled back'
                self.public.video.save(update_fields=['identifier'])
                self.assertEqual(self.read(self.now), [])
                raise RuntimeError('rollback')
        self.assertEqual(self.read(self.now), [])

    def test_deleted_public_video_is_republished_and_details_disappear(self):
        video_id = self.public.pk
        with self.captureOnCommitCallbacks(execute=True):
            self.public.delete()
            self.assertEqual(self.read(self.now), [])
        self.assertEqual(self.read(self.now), [video_id])
        self.assertEqual(self.read(self.now, full=True), [{'id': video_id}])
        self.assertEqual(cache.hget(video_updates_cache.metadata_key, video_id), b'{}')
        details = self.client.get('/api/video/staticdetailbatch', {'ids': str(video_id)})
        self.assertEqual(details.status_code, 200)
        self.assertEqual(details.json(), [])

    def test_deletion_rollback_does_not_publish(self):
        video_id = self.public.pk
        with self.captureOnCommitCallbacks(execute=True):
            with self.assertRaisesMessage(RuntimeError, 'rollback'), transaction.atomic():
                self.public.delete()
                raise RuntimeError('rollback')
        self.assertTrue(VideoModel.objects.filter(pk=video_id).exists())
        self.assertEqual(self.read(self.now), [])

    def test_queryset_expansion_and_user_cascade_deletions_publish(self):
        for origin in ('queryset', 'expansion', 'user'):
            with self.subTest(origin=origin):
                with self.captureOnCommitCallbacks(execute=True):
                    player = UserProfile.objects.create_user(username=f'updates-{origin}', email=f'{origin}@example.com', userms=UserMS.objects.create())
                    video = self.create_video(player=player)
                video_id = video.pk
                self.now += 1
                with self.captureOnCommitCallbacks(execute=True):
                    if origin == 'queryset':
                        VideoModel.objects.filter(pk=video_id).defer('ongoing_tournament').delete()
                    elif origin == 'expansion':
                        video.video.delete()
                    else:
                        player.delete()
                self.assertEqual(self.read(self.now), [video_id])

    def test_hidden_videos_and_their_deletions_are_not_published(self):
        video_id = self.private.pk
        with self.captureOnCommitCallbacks(execute=True):
            self.private.version = 'still private'
            self.private.save(update_fields=['version'])
            self.private.delete()
        self.assertIsNone(cache.zscore(video_updates_cache.key, video_id))
        self.assertEqual(self.read(self.now), [])

    def test_api_filters_current_hidden_rows_and_keeps_missing_ids_for_all_callers(self):
        missing_id = self.private.pk + 100000
        missing = SimpleNamespace(pk=missing_id, player_id=self.user.pk, upload_time=self.public.upload_time, state='c')
        # A stale live snapshot must not revive a deleted video through the browser's static cache.
        video_updates_cache.add_bulk([serialize_video_update(self.public), serialize_video_update(self.private), serialize_video_update(missing)])
        expected = {self.public.pk, missing_id}
        self.assertEqual(set(self.read()), expected)
        self.assertEqual(next(row for row in self.read(full=True) if row['id'] == missing_id), {'id': missing_id})
        self.user.is_staff = True
        self.user.save(update_fields=['is_staff'])
        self.client.force_login(self.user)
        self.assertEqual(set(self.read()), expected)

    def test_visibility_is_rechecked_when_publishing_after_commit(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.private.ongoing_tournament = False
            self.private.save(update_fields=['ongoing_tournament'])
            self.private.ongoing_tournament = True
            self.private.save(update_fields=['ongoing_tournament'])
        self.assertIsNone(cache.zscore(video_updates_cache.key, self.private.pk))
        with self.captureOnCommitCallbacks(execute=True):
            self.private.ongoing_tournament = False
            self.private.save(update_fields=['ongoing_tournament'])
        self.assertEqual(self.read(self.now), [self.private.pk])

    def test_identifier_binding_and_unbinding_publish_in_one_bulk_write(self):
        with self.captureOnCommitCallbacks(execute=True):
            other = self.create_video()
        identifier = Identifier.objects.create(identifier='updates-fixture', safe=True)
        for operation in (bind_identifier, unbind_identifier):
            self.now += 1
            with self.subTest(operation=operation.__name__), patch.object(cache, 'transaction', wraps=cache.transaction) as write, self.captureOnCommitCallbacks(execute=True):
                self.assertEqual(operation(identifier, self.userms), 3)
            write.assert_called_once()
            self.assertEqual(set(self.read(self.now)), {self.public.pk, other.pk})

    def test_tournament_bulk_reveal_publishes_all_changed_videos(self):
        Tournament.objects.bulk_create([Tournament(state=Tournament_TextChoices.State.AWARDED)])
        tournament = Tournament.objects.get()
        with self.captureOnCommitCallbacks(execute=True):
            other = self.create_video(ongoing=True)
        tournament.videos.add(self.private, other)
        with patch.object(cache, 'transaction', wraps=cache.transaction) as write, self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(reveal_videos_for_tournament(tournament), 2)
            self.assertEqual(self.read(self.now), [])
        write.assert_called_once()
        self.assertEqual(set(self.read(self.now)), {self.private.pk, other.pk})

    def test_query_redis_failure_returns_503_and_write_failure_keeps_saved_data(self):
        with patch.object(cache, 'zrangebyscore', side_effect=RedisConnectionError('offline')), self.assertLogs('videomanager', level='ERROR'):
            response = self.client.get('/api/video/updates', {'since': 0})
        self.assertEqual(response.status_code, 503)
        self.assertNotIn('offline', response.content.decode())
        with patch.object(cache, 'transaction', side_effect=RedisConnectionError('offline')), self.assertLogs('videomanager', level='ERROR'), self.captureOnCommitCallbacks(execute=True):
            self.public.version = 'saved despite Redis failure'
            self.public.save(update_fields=['version'])
        self.public.refresh_from_db()
        self.assertEqual(self.public.version, 'saved despite Redis failure')

    def test_since_is_required_and_must_be_a_nonnegative_integer_timestamp(self):
        for params in ({}, {'since': '-1'}, {'since': 'nan'}, {'since': '1.5'}, {'since': str(2**53)}, {'since': 'invalid'}):
            with self.subTest(params=params):
                self.assertEqual(self.client.get('/api/video/updates', params).status_code, 422)
        for params in ({'since': '-1'}, {'since': 'nan'}, {'since': '1.5'}, {'since': str(2**53)}, {'since': 'invalid'}):
            with self.subTest(latest_params=params):
                self.assertEqual(self.client.get('/api/video/updates/latest', params).status_code, 422)
        self.assertEqual(self.read(self.now + 1000), [])

    def test_latest_redis_failure_returns_503(self):
        with patch.object(cache, 'zrevrange', side_effect=RedisConnectionError('offline')), self.assertLogs('videomanager', level='ERROR'):
            response = self.client.get('/api/video/updates/latest', {'since': 0})
        self.assertEqual(response.status_code, 503)
        self.assertNotIn('offline', response.content.decode())
