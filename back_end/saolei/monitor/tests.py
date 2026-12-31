from collections import Counter
from datetime import datetime, timezone
from io import StringIO
import json
from math import ceil
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.conf import settings
from django.core.management import call_command
from django.tasks import TaskResultStatus
from django.test import override_settings, SimpleTestCase, TestCase
from django.urls import resolve, Resolver404
from django_tasks_db.models import DBTaskResult, get_date_max
import psutil
from redis.exceptions import ConnectionError as RedisConnectionError

from minigame.utils import RANKINGS
from speedranking.pb_derived.cache import PBDerivedCache
from tournament.cache import TOURNAMENT_USER_CACHE_KEYS
from . import cache as monitor_cache, server_metrics, services


@override_settings(RATELIMIT_ENABLE=False)
class MonitorSnapshotTests(SimpleTestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'runtime' / 'monitor.json'
        setting = override_settings(MONITOR_SNAPSHOT_PATH=self.path)
        setting.enable()
        self.addCleanup(setting.disable)
        self.collectors = {}
        for name, result in (
            ('get_video_summary', {'total': 0, 'software': {}, 'level': {}, 'mode': {}, 'state': {}}),
            ('get_task_summary', {'total': 0, 'status': {'READY': 0}}),
            ('get_disk_usage', {'total': 100, 'used': 60, 'free': 40, 'video': 20, 'db': 10}),
            ('get_memory_usage', {'memory': ready_process(), 'redis': ready_redis()}),
        ):
            collector = patch.object(services, name, return_value=result)
            self.collectors[name] = collector.start()
            self.addCleanup(collector.stop)

    def read(self):
        return json.loads(self.path.read_text(encoding='utf-8'))

    def test_requests_only_read_published_file_and_missing_file_returns_503(self):
        self.assertEqual(self.client.get('/api/monitor/summary').status_code, 503)
        for collector in self.collectors.values():
            collector.assert_not_called()
        services.publish_monitor_snapshot()
        expected = self.read()
        self.assertEqual(set(expected), {'videosummary', 'tasksummary', 'diskusage', 'memoryusage'})
        for _ in range(2):
            response = self.client.get('/api/monitor/summary')
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response['Cache-Control'], 'no-cache')
            self.assertEqual(json.loads(b''.join(response.streaming_content)), expected)
            response.close()
        for collector in self.collectors.values():
            collector.assert_called_once_with()

    def test_failed_sections_keep_their_previous_sample_while_others_update(self):
        services.publish_monitor_snapshot()
        previous = self.read()
        self.collectors['get_task_summary'].side_effect = RuntimeError('database unavailable')
        self.collectors['get_disk_usage'].return_value = {'invalid': 'disk sample'}
        self.collectors['get_video_summary'].return_value = {'total': 1, 'software': {'a': 1}, 'level': {}, 'mode': {}, 'state': {}}
        memory = self.collectors['get_memory_usage'].return_value
        memory['memory'] = {**memory['memory'], 'status': 'unavailable', 'reason': 'permission_denied', 'sampled_at': None, 'total_bytes': None, 'groups': None}
        memory['redis'] = {**memory['redis'], 'sampled_at': datetime(2026, 10, 25, tzinfo=timezone.utc)}
        with self.assertLogs('monitor.services', level='ERROR'):
            services.publish_monitor_snapshot()
        current = self.read()
        self.assertEqual(current['tasksummary'], previous['tasksummary'])
        self.assertEqual(current['diskusage'], previous['diskusage'])
        self.assertEqual(current['memoryusage']['memory'], previous['memoryusage']['memory'])
        self.assertNotEqual(current['memoryusage']['redis']['sampled_at'], previous['memoryusage']['redis']['sampled_at'])
        self.assertEqual(current['videosummary']['total'], 1)

    def test_initial_partial_failure_leaves_only_that_section_null(self):
        self.collectors['get_task_summary'].side_effect = RuntimeError('database unavailable')
        with self.assertLogs('monitor.services', level='ERROR'):
            services.publish_monitor_snapshot()
        current = self.read()
        self.assertIsNone(current['tasksummary'])
        self.assertIsNotNone(current['diskusage']['sampled_at'])

    def test_atomic_publication_keeps_old_file_until_replacement_and_cleans_failed_write(self):
        services.publish_monitor_snapshot()
        previous = self.path.read_bytes()
        replace = os.replace

        def check_replacement(source, destination):
            self.assertEqual(self.path.read_bytes(), previous)
            self.assertEqual(Path(source).parent, self.path.parent)
            self.assertEqual(json.loads(Path(source).read_text(encoding='utf-8'))['tasksummary']['total'], 2)
            replace(source, destination)

        self.collectors['get_task_summary'].return_value = {'total': 2, 'status': {'READY': 2}}
        with patch.object(services.os, 'replace', side_effect=check_replacement):
            services.publish_monitor_snapshot()
        self.assertEqual(self.read()['tasksummary']['total'], 2)
        previous = self.path.read_bytes()
        with patch.object(services.os, 'replace', side_effect=OSError('disk error')), self.assertRaises(OSError):
            services.publish_monitor_snapshot()
        self.assertEqual(self.path.read_bytes(), previous)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_manual_command_publishes_snapshot(self):
        call_command('refresh_monitor_snapshot', stdout=StringIO())
        self.assertEqual(self.read()['tasksummary']['total'], 0)

    def test_invalid_previous_file_is_rebuilt(self):
        self.path.parent.mkdir()
        self.path.write_text('{incomplete', encoding='utf-8')
        with self.assertLogs('monitor.services', level='WARNING'):
            services.publish_monitor_snapshot()
        self.assertEqual(self.read()['tasksummary']['total'], 0)

    def test_old_statistics_and_world_monitor_routes_are_absent(self):
        for path in ('/api/monitor/diskusage', '/api/monitor/tasksummary', '/api/monitor/videosummary', '/api/monitor/memoryusage', '/api/common/diskusage', '/api/common/tasksummary', '/api/common/videosummary', '/monitor/io_cpus/', '/monitor/capacity/'):
            with self.subTest(path=path), self.assertRaises(Resolver404):
                resolve(path)


class MonitorStatisticsTests(TestCase):
    def test_task_summary_includes_empty_statuses(self):
        DBTaskResult.objects.create(status=TaskResultStatus.READY, args_kwargs={'args': [], 'kwargs': {}}, run_after=get_date_max())
        self.assertEqual(services.get_task_summary(), {
            'total': 1,
            'status': {str(status): int(status == TaskResultStatus.READY) for status in TaskResultStatus},
        })

    def test_empty_video_summary_retains_all_choice_groups(self):
        result = services.get_video_summary()
        self.assertEqual(result['total'], 0)
        for name in ('software', 'level', 'mode', 'state'):
            self.assertTrue(result[name])
            self.assertTrue(all(count == 0 for count in result[name].values()))

    def test_disk_usage_preserves_response_fields(self):
        with (
            patch.object(services.psutil, 'disk_usage', return_value=SimpleNamespace(total=100, used=60, free=40)),
            patch.object(services, 'get_db_size', return_value=10),
        ):
            result = services.get_disk_usage()
        self.assertEqual(result, {'total': 100, 'used': 60, 'free': 40, 'video': None, 'db': 10})


def ready_process():
    return {
        'status': 'ready', 'reason': None, 'sampled_at': datetime(2026, 10, 15, tzinfo=timezone.utc),
        'metric': 'pss', 'total_bytes': 60,
        'groups': dict.fromkeys(server_metrics.PROCESS_GROUPS, 10),
        'host': {'total_bytes': 1000, 'available_bytes': 500}, 'unreadable_processes': 0,
    }


def ready_redis():
    return {
        'status': 'ready', 'reason': None, 'sampled_at': datetime(2026, 10, 15, tzinfo=timezone.utc),
        'metric': 'redis_allocated', 'total_bytes': 100,
        'groups': {'pb_rankings': 10, 'other_rankings': 20, 'latest_videos': 30, 'other': 40},
        'estimated': True, 'samples': 5,
    }


class ProcessMemoryTests(SimpleTestCase):
    def process(self, pid, name, command=None, cwd=None, pss=10, rss=100):
        return SimpleNamespace(
            pid=pid, info={'name': name, 'exe': name, 'cmdline': command or []},
            cwd=MagicMock(return_value=str(cwd or settings.BASE_DIR)),
            memory_full_info=MagicMock(return_value=SimpleNamespace(pss=pss, rss=rss)),
            memory_info=MagicMock(return_value=SimpleNamespace(rss=rss)),
        )

    def collect(self, processes, platform='linux', deadline=float('inf')):
        with (
            patch.object(server_metrics.sys, 'platform', platform),
            patch.object(server_metrics, '_is_containerized', return_value=False),
            patch.object(server_metrics.psutil, 'process_iter', return_value=processes),
            patch.object(server_metrics.psutil, 'virtual_memory', return_value=SimpleNamespace(total=10000, available=5000)),
        ):
            return server_metrics.collect_process_memory(settings.BASE_DIR, deadline)

    def test_pss_groups_uwsgi_master_and_workers_without_double_counting_pids(self):
        master = self.process(1, 'uwsgi')
        processes = [
            master, master, self.process(2, 'uwsgi'),
            self.process(3, 'python3', ['python3', '-u', 'manage.py', 'runapscheduler']),
            self.process(4, 'redis-server'), self.process(5, 'mysqld'),
            self.process(6, 'python3', ['python3', 'manage.py', 'db_worker_robust']),
            self.process(7, 'bash', ['bash', 'run_background.sh', 'apscheduler']),
        ]
        result = self.collect(processes)
        self.assertEqual(result['groups'], {'uwsgi': 20, 'apscheduler': 10, 'redis': 10, 'mysql': 10, 'db_worker': 10, 'other': 10})
        self.assertEqual(result['total_bytes'], 70)
        self.assertEqual(result['metric'], 'pss')

    def test_other_project_management_process_is_not_counted_as_this_scheduler(self):
        process = self.process(1, 'python3', ['python3', 'manage.py', 'runapscheduler'], cwd=Path(settings.BASE_DIR) / 'other')
        self.assertEqual(self.collect([process])['groups']['other'], 10)

    def test_rss_fallback_applies_to_the_entire_sample(self):
        processes = [self.process(1, 'uwsgi'), self.process(2, 'mysqld')]
        result = self.collect(processes, platform='win32')
        self.assertEqual(result['metric'], 'rss')
        self.assertEqual(result['total_bytes'], 200)
        for process in processes:
            process.memory_full_info.assert_not_called()

    def test_exited_process_is_skipped(self):
        gone = self.process(1, 'uwsgi')
        gone.memory_full_info.side_effect = psutil.NoSuchProcess(1)
        self.assertEqual(self.collect([gone, self.process(2, 'uwsgi')])['total_bytes'], 10)

    def test_permission_denied_never_publishes_a_partial_total(self):
        denied = self.process(1, 'mysqld')
        denied.memory_full_info.side_effect = psutil.AccessDenied(1)
        with self.assertRaises(server_metrics.CollectionError) as caught:
            self.collect([denied, self.process(2, 'uwsgi')])
        self.assertEqual(caught.exception.reason, 'permission_denied')
        self.assertEqual(caught.exception.unreadable_processes, 1)

    def test_linux_does_not_mix_rss_into_pss(self):
        process = self.process(1, 'uwsgi')
        process.memory_full_info.return_value = SimpleNamespace(rss=100)
        with self.assertRaises(server_metrics.CollectionError) as caught:
            self.collect([process])
        self.assertEqual(caught.exception.reason, 'unsupported_metric')

    def test_process_count_and_time_budgets(self):
        with patch.object(server_metrics, 'MAX_PROCESSES', 1), self.assertRaises(server_metrics.CollectionError) as caught:
            self.collect([self.process(1, 'uwsgi'), self.process(2, 'uwsgi')])
        self.assertEqual(caught.exception.reason, 'budget_exceeded')
        with self.assertRaises(server_metrics.CollectionError) as caught:
            self.collect([self.process(1, 'uwsgi')], deadline=0)
        self.assertEqual(caught.exception.reason, 'budget_exceeded')

    def test_container_scope_is_not_reported_as_complete_host_memory(self):
        with patch.object(server_metrics, '_is_containerized', return_value=True), self.assertRaises(server_metrics.CollectionError) as caught:
            server_metrics.collect_process_memory(settings.BASE_DIR, float('inf'))
        self.assertEqual(caught.exception.reason, 'unsupported_scope')


class RedisMemoryTests(SimpleTestCase):
    NON_MINIGAME_RANKING_KEYS = 141 + len(TOURNAMENT_USER_CACHE_KEYS)  # Fixed ranking keys plus registered tournament zsets.

    def redis_client(self, fields=None, sizes=None, total=1000):
        client = MagicMock()
        client.hkeys.return_value = [b'std:b:4', b'nf:e:381'] if fields is None else fields
        client.info.return_value = {'used_memory': total}
        sizes = sizes or {}
        pending = []
        pipe = client.pipeline.return_value.__enter__.return_value
        pipe.memory_usage.side_effect = lambda key, samples: pending.append(key)

        def execute():
            values = [sizes.get(key) for key in pending]
            pending.clear()
            return values

        pipe.execute.side_effect = execute
        return client, pipe

    def collect(self, client, players=(7, 8), deadline=float('inf')):
        with patch.object(monitor_cache, 'get_redis_connection', return_value=client):
            return monitor_cache.collect_redis_memory(iter(players), deadline)

    def test_only_known_keys_are_measured_and_categories_reconcile(self):
        sizes = {
            'speedranking:pb:counts': 10, 'speedranking:pb:std:b:4': 20, 'speedranking:pb:nf:e:381': 30,
            'speedranking:pb:player:7': 40, 'speedranking:saolei:records': 50,
            'speedranking:strict_ng:records': 25, 'speedranking:strict_ng_nf:sumb': 15,
            'customranking:pluck:c8_8_40:detail': 60, 'tournament:user:score_current': 70, 'video:recent-updates:metadata': 80, 'video:recent-updates': 15,
            'tournament:user:general_total': 11,
            'speedranking:top:records': 90, 'speedranking:top:anchors': 10,
            'speedranking:top:top1:std:sumt': 20,
            'effranking:thrp:records': 10, 'effranking:thrp:b': 20, 'effranking:thrp:i': 30,
            'effranking:thrp:e': 40, 'effranking:thrp:sum': 50, 'effranking:thrp:e_nf': 60,
            'effranking:thrp_rkc:records': 10, 'effranking:thrp_rkc:b': 20, 'effranking:thrp_rkc:i': 30,
            'effranking:thrp_rkc:e': 40, 'effranking:thrp_rkc:sum': 50,
            'effranking:nf_ioe:records': 10, 'effranking:nf_ioe:b': 20, 'effranking:nf_ioe:i': 30,
            'effranking:nf_ioe:e': 40, 'effranking:nf_ioe:sum': 50,
            'effranking:tpe:records': 1, 'effranking:tpe:i': 2, 'effranking:tpe:e': 3, 'effranking:tpe:sum': 4,
            'effranking:tpe:i2': 1, 'effranking:tpe:i3': 1, 'effranking:tpe:e2': 1,
            'effranking:tpe:e3': 1, 'effranking:tpe:sum2': 1, 'effranking:tpe:sum3': 1,
            'minigame:rank:v1:left-click-b-50-v1': 11, 'minigame:detail:v1:left-click-b-50-v1': 12,
            'minigame:ready:v1:left-click-b-50-v1': 1,
            'minigame:rank:v1:multi-touch-e-87.5-v1': 13, 'minigame:detail:v1:multi-touch-e-87.5-v1': 14,
            'minigame:ready:v1:multi-touch-e-87.5-v1': 1,
            'minigame:rank:v1:reaction-b-25-v1': 5, 'minigame:detail:v1:reaction-b-25-v1': 6,
            'minigame:ready:v1:reaction-b-25-v1': 1,
        }
        client, pipe = self.redis_client(sizes=sizes, total=1200)
        result = self.collect(client, players=(7, 8, 7))
        measured = Counter(call.args[0] for call in pipe.memory_usage.call_args_list)
        self.assertTrue(all(count == 1 for count in measured.values()))
        self.assertEqual(len([key for key in measured if not key.startswith(('speedranking:pb:', 'speedranking:pb_derived:')) and key not in ('video:recent-updates:metadata', 'video:recent-updates')]), self.NON_MINIGAME_RANKING_KEYS + 3 * len(RANKINGS))
        self.assertEqual(len([key for key in measured if key.startswith('speedranking:pb_derived:')]), len(list(PBDerivedCache().keys())))
        self.assertEqual(result['groups']['pb_rankings'], 100)
        self.assertEqual(result['groups']['other_rankings'], 941)
        for key in TOURNAMENT_USER_CACHE_KEYS.values():
            self.assertIn(key, measured)
        self.assertEqual(len([key for key in measured if key.startswith('speedranking:strict_ng')]), 18)
        self.assertEqual(len([key for key in measured if key.startswith('minigame:')]), 3 * len(RANKINGS))
        self.assertEqual(result['groups']['latest_videos'], 95)
        self.assertEqual(sum(result['groups'].values()), result['total_bytes'])
        self.assertNotIn('freeze_queue', measured)
        self.assertNotIn('review_queue', measured)
        self.assertNotIn('newest_queue', measured)
        for call in pipe.memory_usage.call_args_list:
            self.assertEqual(call.kwargs, {'samples': 5})
        client.pipeline.assert_called_with(transaction=False)
        for method in ('scan', 'scan_iter', 'keys', 'zrange', 'zscan_iter'):
            getattr(client, method).assert_not_called()

    def test_missing_keys_are_zero_and_all_other_memory_is_a_residual(self):
        client, _ = self.redis_client()
        result = self.collect(client)
        self.assertEqual(result['groups'], {'pb_rankings': 0, 'other_rankings': 0, 'latest_videos': 0, 'other': 1000})

    def test_missing_or_invalid_metadata_is_unavailable(self):
        for fields in ([], [b'bad:b:1'], [b'std:b:01'], [b'nf:unknown:1'], [b'\xff']):
            with self.subTest(fields=fields), self.assertRaises(server_metrics.CollectionError) as caught:
                client, _ = self.redis_client(fields=fields)
                self.collect(client)
            self.assertEqual(caught.exception.reason, 'metadata_unavailable')

    def test_sampling_inconsistency_is_not_clamped_into_a_chart(self):
        client, _ = self.redis_client(sizes={'video:recent-updates': 1001})
        with self.assertRaises(server_metrics.CollectionError) as caught:
            self.collect(client)
        self.assertEqual(caught.exception.reason, 'inconsistent_snapshot')

    def test_known_key_and_time_budgets_do_not_publish_partial_results(self):
        client, _ = self.redis_client()
        with patch.object(monitor_cache, 'MAX_MEMORY_KEYS', 3), self.assertRaises(server_metrics.CollectionError) as caught:
            self.collect(client)
        self.assertEqual(caught.exception.reason, 'budget_exceeded')
        with self.assertRaises(server_metrics.CollectionError) as caught:
            self.collect(client, deadline=0)
        self.assertEqual(caught.exception.reason, 'budget_exceeded')

    def test_large_user_list_uses_bounded_pipelines(self):
        client, pipe = self.redis_client()
        players = range(1, 251)
        self.collect(client, players=players)
        pb_keys = 1 + len(client.hkeys.return_value) + len(players) + len(list(PBDerivedCache().keys()))
        other_ranking_keys = self.NON_MINIGAME_RANKING_KEYS + 3 * len(RANKINGS)
        expected_keys = pb_keys + other_ranking_keys + 2  # Latest-video queue and recent-update index.
        self.assertEqual(pipe.memory_usage.call_count, expected_keys)
        self.assertEqual(pipe.execute.call_count, ceil(expected_keys / monitor_cache.MEMORY_BATCH_SIZE))


class MemoryCollectionTests(SimpleTestCase):
    def setUp(self):
        scope = patch.object(services, '_check_local_services')
        scope.start()
        self.addCleanup(scope.stop)

    def test_permission_failure_does_not_hide_redis(self):
        with (
            patch.object(services, 'collect_process_memory', side_effect=server_metrics.CollectionError('permission_denied', 2)),
            patch.object(services, 'collect_redis_memory', return_value=ready_redis()),
        ):
            data = services.get_memory_usage()
        self.assertEqual(data['memory']['status'], 'unavailable')
        self.assertEqual(data['memory']['reason'], 'permission_denied')
        self.assertIsNone(data['memory']['groups'])
        self.assertEqual(data['memory']['unreadable_processes'], 2)
        self.assertEqual(data['redis']['status'], 'ready')

    def test_redis_failure_does_not_hide_process_memory_or_leak_exceptions(self):
        with (
            patch.object(services, 'collect_process_memory', return_value=ready_process()),
            patch.object(services, 'collect_redis_memory', side_effect=RedisConnectionError('secret connection details')),
        ):
            data = services.get_memory_usage()
        self.assertEqual(data['memory']['status'], 'ready')
        self.assertEqual(data['redis']['reason'], 'redis_unavailable')
        self.assertNotIn('secret', str(data))

    def test_player_ids_are_read_in_bounded_primary_key_batches(self):
        with patch.object(services.UserProfile, 'objects') as objects:
            query = objects.filter.return_value.order_by.return_value.values_list.return_value
            query.__getitem__.side_effect = [[1, 3], [9], []]
            self.assertEqual(list(services._player_ids(float('inf'))), [1, 3, 9])
        self.assertEqual([call.kwargs for call in objects.filter.call_args_list], [{'pk__gt': 0}, {'pk__gt': 3}, {'pk__gt': 9}])


class LocalServicesTests(SimpleTestCase):
    def test_remote_service_configuration_is_not_reported_as_local_memory(self):
        with override_settings(CACHES={**settings.CACHES, 'saolei_website': {'LOCATION': 'redis://remote.example:6379/0'}}):
            with self.assertRaises(server_metrics.CollectionError) as caught:
                services._check_local_services()
        self.assertEqual(caught.exception.reason, 'unsupported_scope')
