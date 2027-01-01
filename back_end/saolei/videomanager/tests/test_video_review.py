from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.files.base import ContentFile
from django.db import connection
from django.test import Client, override_settings, TestCase
from django.test.utils import CaptureQueriesContext

from config.text_choices import MS_TextChoices
from msuser.models import UserMS
from userprofile.models import UserProfile
from utils.ranking_lock import RankingRefreshBusy
from ..models import ExpandVideoModel, VideoModel


class VideoReviewTests(TestCase):
    list_url = '/api/video/admin/review'
    approve_url = '/api/video/admin/approve'

    def setUp(self):
        media = TemporaryDirectory()
        self.addCleanup(media.cleanup)
        configuration = override_settings(MEDIA_ROOT=media.name)
        configuration.enable()
        self.addCleanup(configuration.disable)
        self.mocks = {}
        for target in ['speedranking.services._sync_video', 'effranking.services._sync_video', 'videomanager.cache.video_updates_cache.add_bulk']:
            replacement = patch(target)
            self.mocks[target] = replacement.start()
            self.addCleanup(replacement.stop)
        self.userms = UserMS.objects.create(identifiers=['review'])
        self.owner = UserProfile.objects.create_user(username='review-owner', email='review-owner@example.com', userms=self.userms)
        self.staff = UserProfile.objects.create_user(username='review-staff', email='review-staff@example.com', is_staff=True)
        self.pending = self.make_video(MS_TextChoices.State.PLAIN)

    def make_video(self, state):
        return VideoModel.objects.create(
            player=self.owner, video=ExpandVideoModel.objects.create(identifier='review'),
            file=ContentFile(b'fixture', name='review.evf'), file_size=7, software='e', level='b', mode='00', bv=4, timems=1000, state=state,
        )

    def approve(self):
        return self.client.post(self.approve_url, {'id': self.pending.pk}, content_type='application/json')

    def test_requires_staff(self):
        for state in (MS_TextChoices.State.PLAIN, MS_TextChoices.State.FROZEN):
            VideoModel.objects.filter(pk=self.pending.pk).update(state=state)
            for user in (None, self.owner):
                with self.subTest(state=state, user=user):
                    self.client.logout()
                    if user is not None:
                        self.client.force_login(user)
                    self.assertEqual(self.client.get(self.list_url).status_code, 403)
                    self.assertEqual(self.approve().status_code, 403)
                    self.pending.refresh_from_db()
                    self.assertEqual(self.pending.state, state)

    def test_lists_public_pending_oldest_first_and_frozen_newest_first(self):
        self.client.force_login(self.staff)
        other = self.make_video(MS_TextChoices.State.PLAIN)
        frozen = self.make_video(MS_TextChoices.State.FROZEN)
        later_frozen = self.make_video(MS_TextChoices.State.FROZEN)
        hidden = self.make_video(MS_TextChoices.State.PLAIN)
        self.make_video(MS_TextChoices.State.OFFICIAL)
        VideoModel.objects.filter(pk=hidden.pk).update(ongoing_tournament=True)
        # Equal timestamps must still have deterministic ordering by ID.
        VideoModel.objects.all().update(upload_time=datetime(2026, 12, 1, tzinfo=timezone.utc))
        response = self.client.get(self.list_url, {'count': 1})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertIn('no-store', response['Cache-Control'])
        self.assertEqual(response.json()['total'], 2)
        self.assertEqual([row['id'] for row in response.json()['items']], [self.pending.pk])
        self.assertEqual(response.json()['items'][0]['player'], self.owner.pk)
        self.assertFalse(response.json()['items'][0]['ongoing_tournament'])
        self.assertEqual(response.json()['items'][0]['freeze_reason'], '')
        second = self.client.get(self.list_url, {'start': 2, 'count': 1})
        self.assertEqual([row['id'] for row in second.json()['items']], [other.pk])
        result = self.client.get(self.list_url, {'state': 'b'}).json()
        self.assertEqual(result['total'], 2)
        self.assertEqual([row['id'] for row in result['items']], [later_frozen.pk, frozen.pk])

    def test_lists_freeze_reasons_in_one_query_for_the_page(self):
        self.client.force_login(self.staff)
        reason = '历史原因\n<script>plain text</script>'
        videos = [self.pending, *(self.make_video(MS_TextChoices.State.PLAIN) for _ in range(3))]
        ExpandVideoModel.objects.filter(pk=self.pending.video_id).update(freeze_reason=reason)
        # Count only replay queries so authentication/session caching does not affect the assertion.
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(self.list_url)
        video_queries = [query['sql'] for query in queries if 'videomanager_' in query['sql']]
        self.assertEqual(len(video_queries), 2, video_queries)
        self.assertEqual(response.status_code, 200, response.content)
        items = response.json()['items']
        self.assertEqual({row['id'] for row in items}, {video.pk for video in videos})
        expected = {video.pk: '' for video in videos}
        expected[self.pending.pk] = reason
        self.assertEqual({row['id']: row['freeze_reason'] for row in items}, expected)
        public = self.client.get('/api/video/review_queue')
        self.assertEqual(public.status_code, 200, public.content)
        self.assertTrue(all('freeze_reason' not in row for row in public.json()))
        VideoModel.objects.filter(pk=self.pending.pk).update(state=MS_TextChoices.State.FROZEN)
        frozen = self.client.get(self.list_url, {'state': 'b'})
        self.assertEqual(frozen.json()['items'][0]['freeze_reason'], reason)

    def test_pagination_reaches_beyond_one_thousand_records(self):
        self.client.force_login(self.staff)
        ExpandVideoModel.objects.bulk_create([ExpandVideoModel(identifier=f'bulk-review-{index}') for index in range(1001)])
        expansion_ids = ExpandVideoModel.objects.filter(identifier__startswith='bulk-review-').values_list('pk', flat=True)
        VideoModel.objects.bulk_create([
            VideoModel(player=self.owner, video_id=pk, file='videos/bulk-review.evf', software='e', level='b', mode='00', bv=4, timems=1000)
            for pk in expansion_ids
        ])
        response = self.client.get(self.list_url, {'start': 1001})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['total'], 1002)
        self.assertEqual(len(response.json()['items']), 2)

    def test_validates_list_parameters(self):
        self.client.force_login(self.staff)
        for params in ({'state': 'c'}, {'state': 'invalid'}, {'start': 0}, {'count': 0}, {'count': 101}):
            with self.subTest(params=params):
                self.assertEqual(self.client.get(self.list_url, params).status_code, 422)

    def test_approval_derives_state_and_preserves_reason_file_and_upload_time(self):
        self.client.force_login(self.staff)
        original_time = self.pending.upload_time
        original_file = self.pending.file.name
        reason = 'old reason\n保留原因'
        cases = [('review', self.userms.pk, 'c'), ('other', self.userms.pk, 'd'), ('', self.userms.pk, 'd'), ('review', None, 'd')]
        for state in (MS_TextChoices.State.PLAIN, MS_TextChoices.State.FROZEN):
            for identifier, userms_id, expected in cases:
                with self.subTest(state=state, identifier=identifier, userms_id=userms_id):
                    UserProfile.objects.filter(pk=self.owner.pk).update(userms_id=userms_id)
                    VideoModel.objects.filter(pk=self.pending.pk).update(state=state)
                    ExpandVideoModel.objects.filter(pk=self.pending.video_id).update(identifier=identifier, freeze_reason=reason)
                    for mocked in self.mocks.values():
                        mocked.reset_mock()
                    with self.captureOnCommitCallbacks(execute=True):
                        response = self.approve()
                    self.assertEqual(response.status_code, 200, response.content)
                    self.assertEqual(response.json(), {'id': self.pending.pk, 'state': expected, 'freeze_reason': reason})
                    self.pending.refresh_from_db()
                    self.pending.video.refresh_from_db()
                    self.assertEqual(self.pending.state, expected)
                    self.assertEqual(self.pending.video.freeze_reason, reason)
                    self.assertEqual(self.pending.upload_time, original_time)
                    self.assertEqual(self.pending.file.name, original_file)
                    self.assertEqual(Path(self.pending.file.path).read_bytes(), b'fixture')
                    details = self.client.get(f'/api/video/admin/detail/{self.pending.pk}')
                    self.assertEqual(details.json()['video__freeze_reason'], reason)
                    self.mocks['speedranking.services._sync_video'].assert_called_once_with(self.pending.pk, self.owner.pk)
                    self.mocks['effranking.services._sync_video'].assert_called_once()
                    published = list(self.mocks['videomanager.cache.video_updates_cache.add_bulk'].call_args.args[0])
                    self.assertEqual(published[0]['state'], expected)

    def test_approval_rejects_states_other_than_pending_or_frozen(self):
        self.client.force_login(self.staff)
        ExpandVideoModel.objects.filter(pk=self.pending.video_id).update(freeze_reason='retained reason')
        for state in ('c', 'd', 'e'):
            with self.subTest(state=state):
                VideoModel.objects.filter(pk=self.pending.pk).update(state=state)
                response = self.approve()
                self.assertEqual(response.status_code, 409, response.content)
                self.pending.refresh_from_db()
                self.pending.video.refresh_from_db()
                self.assertEqual(self.pending.state, state)
                self.assertEqual(self.pending.video.freeze_reason, 'retained reason')

    def test_rejects_invalid_and_missing_video_ids(self):
        self.client.force_login(self.staff)
        for payload in ({}, {'id': None}):
            with self.subTest(payload=payload):
                response = self.client.post(self.approve_url, payload, content_type='application/json')
                self.assertEqual(response.status_code, 422, response.content)
        for value in (0, -1, True, 1.5, str(self.pending.pk), 2**63):
            with self.subTest(value=value):
                response = self.client.post(self.approve_url, {'id': value}, content_type='application/json')
                self.assertEqual(response.status_code, 422, response.content)
        response = self.client.post(self.approve_url, {'id': self.pending.pk + 1000}, content_type='application/json')
        self.assertEqual(response.status_code, 404, response.content)

    def test_failed_approval_preserves_state_reason_and_file(self):
        self.client.force_login(self.staff)
        ExpandVideoModel.objects.filter(pk=self.pending.video_id).update(freeze_reason='retained reason')
        for state in (MS_TextChoices.State.PLAIN, MS_TextChoices.State.FROZEN):
            with self.subTest(state=state):
                VideoModel.objects.filter(pk=self.pending.pk).update(state=state)
                with patch.object(VideoModel, 'save', side_effect=RuntimeError('save failed')):
                    with self.assertRaisesMessage(RuntimeError, 'save failed'):
                        self.approve()
                self.pending.refresh_from_db()
                self.pending.video.refresh_from_db()
                self.assertEqual(self.pending.state, state)
                self.assertEqual(self.pending.video.freeze_reason, 'retained reason')
                self.assertEqual(Path(self.pending.file.path).read_bytes(), b'fixture')

    def test_ranking_rebuild_rejects_approval_before_modification(self):
        self.client.force_login(self.staff)
        for state in (MS_TextChoices.State.PLAIN, MS_TextChoices.State.FROZEN):
            with self.subTest(state=state):
                VideoModel.objects.filter(pk=self.pending.pk).update(state=state)
                with patch('utils.ranking_lock.ranking_access', side_effect=RankingRefreshBusy):
                    response = self.approve()
                self.assertEqual(response.status_code, 503, response.content)
                self.assertEqual(response['Retry-After'], '1')
                self.pending.refresh_from_db()
                self.assertEqual(self.pending.state, state)

    def test_approval_requires_valid_csrf_and_trusted_origin(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.staff)
        payload = {'id': self.pending.pk}
        self.assertEqual(client.post(self.approve_url, payload, content_type='application/json').status_code, 403)
        access = client.get('/api/userprofile/admin/csrf')
        token = access.json()['csrf_token']
        for headers in ({'HTTP_X_CSRFTOKEN': 'invalid'}, {'HTTP_X_CSRFTOKEN': token, 'HTTP_ORIGIN': 'https://untrusted.example'}):
            self.assertEqual(client.post(self.approve_url, payload, content_type='application/json', **headers).status_code, 403)
        for state in (MS_TextChoices.State.PLAIN, MS_TextChoices.State.FROZEN):
            with self.subTest(state=state):
                VideoModel.objects.filter(pk=self.pending.pk).update(state=state)
                response = client.post(self.approve_url, payload, content_type='application/json', HTTP_X_CSRFTOKEN=token)
                self.assertEqual(response.status_code, 200, response.content)

    def test_old_unfreeze_endpoint_is_removed(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get('/api/video/admin/unfreeze').status_code, 404)
        self.assertEqual(self.client.post('/api/video/admin/unfreeze', {'id': self.pending.pk}, content_type='application/json').status_code, 404)
