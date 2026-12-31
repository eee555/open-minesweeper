from copy import deepcopy
import json
from unittest.mock import patch

from django.test import override_settings, SimpleTestCase

from effranking.nf_ioe.cache import NFIOERankingCache
from effranking.nf_ioe.utils import empty_record as empty_ioe
from effranking.path.cache import PathRankingCache
from effranking.path.utils import empty_record as empty_path
from effranking.services import _write_with_news
from effranking.thrp.cache import ThrpRankingCache
from effranking.tpe.cache import TPERankingCache
from effranking.tpe.utils import empty_record as empty_tpe
from speedranking.news import prepare_news
from speedranking.pb.cache import PBRankingCache
from speedranking.pb.utils import SCORE_TIME_FACTOR
from speedranking.pb_derived.cache import PBDerivedCache
from speedranking.services import _news_targets, _read_records, _write_records
from speedranking.strict_ng.cache import SpeedRankingCache
from speedranking.strict_ng.utils import RANK_STATS, set_stat
from speedranking.top.cache import TopRankingCache
from speedranking.top.utils import SOFT_FIELDS
from .cache import cache, flush, queue_key, read_events
from .services import emit
from .utils import target_channels


def pb_payload(rank=1):
    return {'field': 'std:b:10', 'old': None, 'new': {'timems': 1000, 'video_id': 9, 'rank': rank}}


def part(value, video_id, **kwargs):
    return {'value': value, 'video_id': video_id, **kwargs}


class NewsRoutingTests(SimpleTestCase):
    def test_independent_thresholds_and_inclusive_boundaries(self):
        cases = [
            ('pb', '', 10, 0, ('all', 'pb')), ('pb', '', 40, 0, ('pb',)), ('pb', '', 41, 0, ()),
            ('lsf', '', 36, 0, ('all', 'lsf')), ('lsf', '', 108, 0, ('lsf',)), ('lsf', '', 109, 0, ()),
            ('strict_ng', 'bt', 10, 0, ('all',)), ('strict_ng', 'eb', 11, 0, ()), ('strict_ng', 'sumt', 1, 0, ()),
            ('eff', 'thrp:b', 20, 1.49, ('all',)), ('eff', 'thrp:b', 21, 1.5, ('eff',)),
            ('eff', 'thrp:i', 20, 1.3, ('all', 'eff')), ('eff', 'thrp:e', 21, 1.2, ('eff',)),
            ('eff', 'thrp_rkc:b', 20, 1.49, ('all',)), ('eff', 'thrp_rkc:e', 21, 1.2, ('eff',)),
            ('eff', 'thrp_rkc:sum', 1, 5, ()), ('eff', 'thrp_rkc:e_nf', 1, 1, ()),
            ('eff', 'thrp:sum', 1, 5, ()), ('eff', 'thrp:e_nf', 100, 1, ('all', 'eff')),
            ('eff', 'thrp:e_nf', 1, 0.99, ()), ('eff', 'nf_ioe:b', 21, 1, ('eff',)),
            ('eff', 'nf_ioe:i', 1, 0.99, ('all',)), ('eff', 'nf_ioe:e', 21, 0.9, ('eff',)),
            ('eff', 'nf_ioe:sum', 1, 3, ()), ('eff', 'path:e_path', 21, 5, ('eff',)),
            ('eff', 'path:sum_path', 20, 5, ('all',)), ('eff', 'path:sum_path', 21, 5, ()),
            ('eff', 'tpe:e3', 21, 5, ('eff',)), ('eff', 'tpe:sum3', 20, 5, ('all',)),
        ]
        for category, field, rank, value, expected in cases:
            with self.subTest(category=category, field=field, rank=rank, value=value):
                self.assertEqual(target_channels(category, {'field': field, 'new': {'rank': rank, 'value': value}}), expected)
        self.assertEqual(target_channels('pb', {'new': {'rank': None}}), ())


@override_settings(RATELIMIT_ENABLE=False)
class NewsCacheTests(SimpleTestCase):
    def setUp(self):
        flush()
        self.addCleanup(flush)

    def test_general_and_section_have_independent_payloads(self):
        for category, extra in (('pb', 'derived'), ('lsf', 'changes'), ('eff', 'sum')):
            payload = pb_payload()
            if category == 'eff':
                payload['field'] = 'thrp:b'
                payload['new'] = {'value': 1.5, 'rank': 1}
            payload[extra] = {'only': 'section'}
            emit(category, 7, payload)
            general, section = read_events()[0], read_events(category)[0]
            self.assertEqual(general['id'], section['id'])
            self.assertEqual(general['occurred_at'], section['occurred_at'])
            self.assertEqual(general['payload'], {key: value for key, value in payload.items() if key != extra})
            self.assertEqual(section['payload'][extra], {'only': 'section'})

    def test_each_queue_retains_its_latest_100_independently(self):
        for index in range(103):
            emit('pb', index, pb_payload())
        oldest_section = read_events('pb', 100)[-1]['id']
        for index in range(100):
            emit('strict_ng', index, {'ranking_name': 'strict_ng', 'field': 'bt', 'new': {'rank': 1}})
        self.assertEqual(cache.llen(queue_key()), 100)
        self.assertEqual(cache.llen(queue_key('pb')), 100)
        self.assertEqual(read_events('pb', 100)[-1]['id'], oldest_section)
        self.assertTrue(all(event['category'] == 'strict_ng' for event in read_events(limit=100)))

    def test_write_order_is_used_even_for_equal_or_reversed_timestamps(self):
        with patch('news.cache.time.time', side_effect=[10, 10, 9]):
            for player_id in (1, 2, 3):
                emit('pb', player_id, pb_payload())
        self.assertEqual([event['player_id'] for event in read_events()], [3, 2, 1])
        cache.lpush(queue_key(), '{invalid')
        self.assertEqual(len(read_events()), 3)

    def test_api_defaults_caps_and_invalid_channel_fallback(self):
        for index in range(100):
            emit('pb', index, pb_payload(40))
        self.assertEqual(len(self.client.get('/api/news/events?category=pb').json()), 50)
        data = self.client.get('/api/news/events?category=pb&limit=999').json()
        self.assertEqual(len(data), 100)
        self.assertEqual(data[0]['player_id'], 99)
        self.assertEqual(self.client.get('/api/news/events?category=unknown').json(), [])
        flush()
        self.assertEqual(self.client.get('/api/news/events?category=pb').json(), [])

    def test_publish_errors_are_logged_without_escaping(self):
        with patch('news.signals.publish', side_effect=RuntimeError('offline')), self.assertLogs('news.signals', level='ERROR'):
            emit('pb', 1, pb_payload())


class SpeedNewsTests(SimpleTestCase):
    def setUp(self):
        rankings = [PBRankingCache(), PBDerivedCache(), TopRankingCache(), *[SpeedRankingCache(name, stats=RANK_STATS) for name in ('strict_ng', 'strict_ng_nf')]]
        flush()
        self.addCleanup(flush)
        for ranking in rankings:
            ranking.flush()
            self.addCleanup(ranking.flush)

    def write_pb(self, fields, targets=True):
        previous = _read_records([1])
        changes = {(1, field): (video_id, timems * SCORE_TIME_FACTOR) for field, video_id, timems in fields}
        _write_records(previous, {}, {}, changes, {}, news_targets={1: [value[1] for value in fields]} if targets else None)

    def test_pb_new_collection_has_12_items_then_existing_bucket_has_8(self):
        self.write_pb([('std:b:10', 10, 1000), ('nf:b:10', 10, 1000)])
        events = read_events('pb')
        self.assertEqual(len(events), 2)
        for event in events:
            self.assertEqual(len(event['payload']['derived']), 12)
            mode = event['payload']['field'].split(':')[0]
            self.assertTrue(all(item['field'].startswith(f'{mode}:') for item in event['payload']['derived']))
            count = next(item for item in event['payload']['derived'] if item['field'] == f'{mode}:b:count')
            self.assertEqual(count['old'], {'value': 0, 'rank': None})
            self.assertEqual(count['new'], {'value': 1, 'rank': 1})
        flush()
        self.write_pb([('std:b:10', 11, 800)])
        event = read_events('pb')[0]
        self.assertEqual(len(event['payload']['derived']), 8)
        self.assertTrue(all(item['old']['rank'] == 1 and item['new']['rank'] == 1 for item in event['payload']['derived']))
        self.assertEqual(event['payload']['old']['timems'], 1000)
        self.assertEqual(event['payload']['new']['timems'], 800)
        self.assertNotIn('derived', read_events()[0]['payload'])

    def test_zero_time_is_an_existing_bucket_and_zero_weight_keeps_its_segment(self):
        previous = _read_records([1])
        previous[2][1]['std:b:1'] = {'timems': 0, 'video_id': 10, 'rank': 1}
        snapshots = prepare_news(previous, {}, {(1, 'std:b:1'): (11, 0)}, {}, {1: [11]})
        self.assertEqual(len(snapshots['pb'][1, 'std:b:1']), 8)
        self.assertIn(('skill', 'std:b:s1'), snapshots['pb'][1, 'std:b:1'])

    def test_missing_old_derived_cache_is_not_presented_as_zero(self):
        self.write_pb([('std:b:10', 10, 1000)], targets=False)
        PBDerivedCache().flush()
        self.write_pb([('std:b:10', 11, 800)])
        self.assertTrue(all(item['old'] is None for item in read_events('pb')[0]['payload']['derived']))

    @patch('speedranking.top.services.soft_refresh_requested.send')
    def test_lsf_contains_changed_means_and_first_scores_with_old_and_new_ranks(self, _send):
        old = {'std:bt': {'videos': [part(1000, value) for value in range(1, 6)]}}
        _write_records(_read_records([1]), {}, {}, {}, {1: old})
        previous = _read_records([1])
        top = TopRankingCache()
        cache.zadd(top.soft_key('lsf'), {'1': 100})
        new = {'std:bt': {'videos': [part(900, 9), *old['std:bt']['videos'][:4]]}}
        strict_records = deepcopy(previous[1])
        for record in strict_records.values():
            set_stat(record, 'et', {'id': 42, 'value': 1000, 'upload': 0})
        values = [{field: value for field in SOFT_FIELDS} for value in (100, 200)]
        with patch('speedranking.top.services.soft_values', side_effect=values):
            _write_records(previous, {}, strict_records, {}, {1: new}, news_targets={1: [9, 42]})
        payload = read_events('lsf')[0]['payload']
        self.assertEqual(payload['video_ids'], [9])
        self.assertEqual([(item['kind'], item['field']) for item in payload['changes']], [('top5', 'std:bt'), ('top1', 'std:bt')])
        mean, first = payload['changes']
        self.assertEqual(mean['old'], {'value': 1000, 'rank': 1})
        self.assertEqual(mean['new'], {'value': 980, 'rank': 1})
        self.assertEqual(first['new'], {'value': 900, 'video_id': 9, 'rank': 1})
        general = next(event for event in read_events() if event['category'] == 'lsf')
        self.assertNotIn('changes', general['payload'])

    def test_only_mean_changes_when_the_first_score_stays_the_same(self):
        old = {'std:bt': {'videos': [part(500, 1), *[part(1000, value) for value in range(2, 6)]]}}
        new = {'std:bt': {'videos': [part(500, 1), part(900, 9), *old['std:bt']['videos'][1:4]]}}
        previous = _read_records([1])
        previous[4][1] = old
        snapshots = prepare_news(previous, {}, {}, {1: new}, {1: [9]})
        self.assertEqual([item['kind'] for item in snapshots['top'][1]], ['top5'])

    def test_strict_ng_only_batch_changes_publish_to_general_for_both_modes(self):
        previous = _read_records([1])
        records = deepcopy(previous[1])
        for record in records.values():
            set_stat(record, 'bt', {'id': 42, 'value': 1000, 'upload': 0})
        targets = _news_targets(previous[4], {}, {}, previous[1], records)
        self.assertEqual(targets, {1: [42]})
        _write_records(previous, {}, records, {}, {}, news_targets=targets)
        events = read_events()
        self.assertEqual({event['payload']['ranking_name'] for event in events}, {'strict_ng', 'strict_ng_nf'})
        self.assertTrue(all(event['category'] == 'strict_ng' and event['payload']['new']['rank'] == 1 for event in events))
        self.assertEqual(read_events('pb'), [])

    def test_batch_targets_keep_each_players_trigger_including_pb_only_progress(self):
        old = {1: {'std:bt': {'videos': [part(1000, 10)]}}, 2: {}}
        new = {1: {'std:bt': {'videos': [part(900, 91), part(1000, 10)]}}}
        self.assertEqual(_news_targets(old, new, {(2, 'std:b:10'): (92, 0)}), {1: [91], 2: [92]})
        self.assertEqual(_news_targets(old, old, {}), {})
        changed = {1: {'std:bt': {'videos': [part(900, 10)]}}}
        self.assertEqual(_news_targets(old, changed, {}), {1: [10]})

    def test_silent_rebuild_and_news_snapshot_failure_do_not_prevent_record_writes(self):
        self.write_pb([('std:b:10', 10, 1000)], targets=False)
        self.assertEqual(read_events(), [])
        with patch('speedranking.services.prepare_news', side_effect=RuntimeError('snapshot')), self.assertLogs('speedranking.services', level='ERROR'):
            self.write_pb([('std:b:10', 11, 800)])
        raw = cache.hget(PBRankingCache().player_key(1), 'std:b:10')
        self.assertEqual(json.loads(raw)['timems'], 800)


class EfficiencyNewsTests(SimpleTestCase):
    def setUp(self):
        flush()
        self.addCleanup(flush)
        for ranking in (ThrpRankingCache(), NFIOERankingCache(), PathRankingCache(), TPERankingCache()):
            ranking.flush()
            self.addCleanup(ranking.flush)

    def test_perfect_nf_games_each_get_their_own_link_and_share_batch_snapshots(self):
        ranking = ThrpRankingCache()
        old = {**dict.fromkeys(ThrpRankingCache.record_fields), 'b': part(0.9, 10, upload_time='2026-01-01T00:00:00+00:00'), 'e_nf': {'value': 1, 'video_ids': [20]}}
        new = {**old, 'b': part(1.6, 11, upload_time='2026-01-02T00:00:00+00:00'), 'e_nf': {'value': 1, 'video_ids': [20, 21, 22]}}
        _write_with_news([(ranking, {1: old}, {1: new})])
        events = read_events('eff')
        nf = [event for event in events if event['payload']['field'] == 'thrp:e_nf']
        self.assertEqual({event['payload']['new']['video_id'] for event in nf}, {21, 22})
        self.assertTrue(all(event['payload']['old']['count'] == 1 and event['payload']['new']['count'] == 3 for event in nf))
        ordinary = next(event['payload'] for event in events if event['payload']['field'] == 'thrp:b')
        self.assertEqual(ordinary['sum']['new']['value'], 1.6)
        self.assertEqual(ordinary['sum']['new']['rank'], 1)
        self.assertEqual(len(events), 3)
        self.assertTrue(all(event['payload']['field'] != 'thrp:sum' for event in read_events()))
        flush()
        _write_with_news([(ranking, {1: new}, {1: new})])
        fewer = {**new, 'e_nf': {'value': 1, 'video_ids': [20]}}
        _write_with_news([(ranking, {1: new}, {1: fewer})])
        self.assertEqual(read_events(), [])

    def test_nf_ioe_perfect_time_improvement_has_no_sum_news(self):
        ranking = NFIOERankingCache()
        old = {**empty_ioe(), 'e': part(1, 10, timems=10000)}
        new = {**old, 'e': part(1, 11, timems=9000)}
        _write_with_news([(ranking, {1: old}, {1: new})])
        events = read_events('eff')
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]['payload']['new']['timems'], 9000)
        self.assertEqual(events[0]['payload']['field'], 'nf_ioe:e')

    def test_path_zero_and_missing_sum_then_first_complete_sum(self):
        ranking = PathRankingCache()
        old = empty_path()
        new = {**old, 'b_path': part(0, 10)}
        _write_with_news([(ranking, {1: old}, {1: new})])
        self.assertEqual(read_events('eff')[0]['payload']['new']['value'], 0)
        self.assertNotIn('sum', read_events('eff')[0]['payload'])
        flush()
        complete = {**new, 'i_path': part(16, 11), 'e_path': part(32, 12)}
        _write_with_news([(ranking, {1: new}, {1: complete})])
        events = read_events('eff')
        self.assertEqual(len(events), 2)
        self.assertTrue(all(event['payload']['sum']['old'] is None and event['payload']['sum']['new']['value'] == 48 for event in events))
        self.assertEqual(len(read_events()), 3)
        self.assertTrue(all('sum' not in event['payload'] for event in read_events()))

    def test_tpe_all_three_formulas_and_corresponding_sums(self):
        ranking = TPERankingCache()
        record = {stat: part(value, index + 10) for index, (stat, value) in enumerate(zip(ranking.record_fields, (10, 20, 30, 15, 25, 35)))}
        _write_with_news([(ranking, {1: empty_tpe()}, {1: record})])
        events = read_events('eff')
        self.assertEqual(len(events), 6)
        for event in events:
            suffix = event['payload']['field'].split(':')[1][1:]
            self.assertEqual(event['payload']['sum']['field'], f'tpe:sum{suffix}')
            self.assertEqual(event['payload']['sum']['new']['value'], {'': 25, '2': 45, '3': 65}[suffix])
        self.assertEqual(len(read_events()), 9)

    def test_remove_path_does_not_publish_news(self):
        _write_with_news([(PathRankingCache(), {1: empty_path()}, {1: {**empty_path(), 'e_path': part(16, 10)}})], publish=False)
        self.assertEqual(read_events(), [])
