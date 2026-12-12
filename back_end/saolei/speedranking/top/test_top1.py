from io import StringIO
from unittest.mock import patch
from uuid import uuid4

from django.core.management import call_command
from django.test import override_settings, TestCase

from .cache import TopRankingCache
from .services import rebuild_top1_player_record, top1_scores, write_records
from .utils import RANK_FIELDS, TOP1_FIELDS
from ..cache import cache, pipeline


@override_settings(RATELIMIT_ENABLE=False)
class Top1RankingTests(TestCase):
    def setUp(self):
        self.namespace = f'test:top1:{uuid4().hex}'
        self.ranking = TopRankingCache(namespace=self.namespace)
        self.addCleanup(self.cleanup_cache)

    def cleanup_cache(self):
        keys = list(cache.scan_iter(match=f'{self.namespace}:*'))
        if keys:
            cache.delete(*keys)

    def write(self, previous, records, force_fields=None):
        with pipeline() as pipe:
            affected = write_records(pipe, previous, records, self.ranking, force_fields)
            pipe.execute()
        return affected

    def factory(self, namespace='speedranking'):
        if namespace == 'speedranking':
            return self.ranking
        return TopRankingCache(namespace=f'{self.namespace}:{namespace}')

    def test_values_complete_membership_and_cache_only_api(self):
        record = {
            'std:bt': {'videos': [{'video_id': 10, 'value': 0}]},
            'std:bb': {'videos': [{'video_id': 11, 'value': 1.234567}]},
            'std:bs': {'videos': [{'video_id': 12, 'value': 2}]},
            'std:is': {'videos': [{'video_id': 13, 'value': 3}]},
            'std:es': {'videos': [{'video_id': 14, 'value': 4}]},
        }
        records = {1: record, 2: {'std:bt': {'videos': [{'video_id': 20, 'value': 1000}]}}}
        self.write({1: {}, 2: {}}, records)
        self.assertEqual(len(TOP1_FIELDS), 24)
        for field in TOP1_FIELDS:
            self.assertEqual(cache.zcard(self.ranking.top1_key(field)), 2)
        scores = top1_scores(record)
        self.assertEqual(scores['std:bt'], 0)
        self.assertEqual(scores['std:sumt'], -2 * 999999)
        self.assertEqual(scores['std:sums'], 2 * 36 + 3 * 162 + 4 * 435)
        self.assertEqual(scores['nf:sumt'], -3 * 999999)
        self.assertEqual(scores['nf:sumb'], 0)
        with patch('speedranking.top.api.TopRankingCache', return_value=self.ranking), self.assertNumQueries(0):
            response = self.client.get('/api/speedranking/top/top1/rank', {'level': 'b', 'stat': 't', 'end': 1})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json(), {'count': 2, 'players': [{'player_id': 1, 'records': record}]})
        self.assertEqual(self.ranking.get_record(1), record)
        self.assertEqual(self.client.post('/api/speedranking/top/top1/admin/rebuild_record', {'player_id': 1, 'level': 'sum', 'stat': 't'}).status_code, 403)

    def test_first_changes_without_mean_changes_force_repair_and_removal(self):
        before = {'std:bt': {'videos': [{'video_id': 10, 'value': 1000}, {'video_id': 11, 'value': 3000}]}}
        self.write({1: {}}, {1: before})
        after = {'std:bt': {'videos': [{'video_id': 10, 'value': 2000}, {'video_id': 11, 'value': 2000}]}}
        self.assertEqual(self.write({1: before}, {1: after}), set())
        self.assertEqual(cache.zscore(self.ranking.top1_key('std:bt'), 1), -2000)
        self.assertEqual(cache.zscore(self.ranking.top1_key('std:sumt'), 1), -2000 - 2 * 999999)
        cache.zadd(self.ranking.top1_key('std:bt'), {'1': 123})
        cache.zadd(self.ranking.top1_key('std:sumt'), {'1': 123})
        self.write({1: after}, {1: after}, {1: {'std:bt'}})
        self.assertEqual(cache.zscore(self.ranking.top1_key('std:bt'), 1), -2000)
        cache.zadd(self.ranking.top1_key('std:sumt'), {'1': 123})
        with patch('speedranking.top.services.TopRankingCache', return_value=self.ranking), self.assertNumQueries(0):
            repaired = rebuild_top1_player_record(1, 'sum', 't', False)
        self.assertEqual(repaired['records'], after)
        self.assertEqual(cache.zscore(self.ranking.top1_key('std:sumt'), 1), -2000 - 2 * 999999)
        self.write({1: after}, {1: {}})
        for field in TOP1_FIELDS:
            self.assertIsNone(cache.zscore(self.ranking.top1_key(field), 1))

    def test_cache_rebuild_publishes_only_top1_and_preserves_old_indexes_on_failure(self):
        record = {'std:bt': {'videos': [{'video_id': 10, 'value': 1000}]}}
        self.write({1: {}}, {1: record})
        cache.zadd(self.ranking.top1_key('std:bt'), {'999': 123})
        shared = cache.hgetall(self.ranking.detail_key)
        means = [cache.zscore(self.ranking.rank_key(field), 1) for field in RANK_FIELDS]
        with patch('speedranking.top.services.TopRankingCache', side_effect=self.factory), self.assertNumQueries(0):
            call_command('rebuild_top1_ranks', batch_size=1, stdout=StringIO())
        self.assertEqual(cache.zcard(self.ranking.top1_key('std:bt')), 1)
        self.assertEqual(cache.hgetall(self.ranking.detail_key), shared)
        self.assertEqual([cache.zscore(self.ranking.rank_key(field), 1) for field in RANK_FIELDS], means)
        snapshot = [cache.zscore(self.ranking.top1_key(field), 1) for field in TOP1_FIELDS]
        with patch('speedranking.top.services.TopRankingCache', side_effect=self.factory), patch.object(TopRankingCache, 'publish_top1_to', side_effect=RuntimeError('publish failed')), self.assertLogs('speedranking', level='ERROR'):
            with self.assertRaisesMessage(RuntimeError, 'publish failed'):
                call_command('rebuild_top1_ranks', stdout=StringIO())
        self.assertEqual([cache.zscore(self.ranking.top1_key(field), 1) for field in TOP1_FIELDS], snapshot)
        cache.hdel(self.ranking.detail_key, 1)
        with patch('speedranking.top.services.TopRankingCache', side_effect=self.factory), self.assertNumQueries(0):
            call_command('rebuild_top1_ranks', stdout=StringIO())
        self.assertEqual(cache.exists(*self.ranking.top1_keys), 0)
