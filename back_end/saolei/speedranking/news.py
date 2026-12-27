"""Build news from the existing batch snapshots without querying videos."""
import json

from news.services import emit
from news.utils import target_channels
from .cache import pipeline
from .pb.utils import parse_field, record_from_score
from .pb_derived.cache import PBDerivedCache
from .pb_derived.utils import defaults, segment_field, SEGMENTS
from .strict_ng.cache import SpeedRankingCache
from .strict_ng.utils import RULES
from .top.cache import TopRankingCache
from .top.utils import parse_field as parse_top_field, RANK_FIELDS, record_mean


def _read_ranks(tasks):
    if not tasks:
        return {}
    with pipeline() as pipe:
        for (key, player_id), reverse in tasks.values():
            if reverse:
                pipe.zrevrank(key, player_id)
            else:
                pipe.zrank(key, player_id)
        rows = pipe.execute()
    return {task: rank + 1 if rank is not None else None for task, rank in zip(tasks, rows)}


def _derived_fields(field, collected):
    nf, level, bv = parse_field(field)
    mode = 'nf' if nf else 'std'
    index = next(index for index, (start, end) in enumerate(SEGMENTS[level]) if start <= bv <= end)
    fields = []
    for ranking in ('skill', 'typical_time'):
        for name in (segment_field(mode, level, index), f'{mode}:{level}:total', f'{mode}:sum:total'):
            fields.append((ranking, name))
    for metric in (('asb', 'count', 'probability') if collected else ('asb',)):
        for part in (level, 'sum'):
            fields.append(('collection', f'{mode}:{part}:{metric}'))
    return fields


def _ranked(value, rank):
    return {**value, 'rank': rank} if value is not None else None


def prepare_news(previous, strict_records, pb_changes, top_records, targets):
    old_pb, old_top = previous[2], previous[4]
    derived = PBDerivedCache()
    top = TopRankingCache()
    tasks = {}
    pb_fields = {}
    top_changes = {}
    strict_changes = []
    lsf_videos = {player_id: set() for player_id in targets}
    for (player_id, field), candidate in pb_changes.items():
        if candidate is None or player_id not in targets:
            continue
        old = old_pb[player_id].get(field)
        new = record_from_score(*candidate)
        if old and (new['timems'] > old['timems'] or (new['video_id'], new['timems']) == (old['video_id'], old['timems'])):
            continue
        fields = _derived_fields(field, old is None)
        pb_fields[player_id, field] = fields
        lsf_videos[player_id].add(candidate[0])
        for ranking, name in fields:
            tasks['derived', player_id, ranking, name] = ((derived.rank_key(ranking, name), player_id), False)
    for player_id, record in top_records.items():
        if player_id not in targets:
            continue
        old = old_top[player_id]
        lsf_videos[player_id].update(item['video_id'] for value in record.values() for item in value['videos'])
        changes = []
        for field in RANK_FIELDS:
            _, _, stat = parse_top_field(field)
            before, after = old.get(field), record.get(field)
            old_mean, new_mean = record_mean(stat, before), record_mean(stat, after)
            if old_mean != new_mean:
                changes.append({'kind': 'top5', 'field': field, 'old': {'value': old_mean} if before else None, 'new': {'value': new_mean} if after else None})
                tasks['top5', player_id, field] = ((top.rank_key(field), player_id), True)
            first = before['videos'][0] if before and before['videos'] else None
            last = after['videos'][0] if after and after['videos'] else None
            if first != last:
                changes.append({'kind': 'top1', 'field': field, 'old': first, 'new': last})
                tasks['top1', player_id, field] = ((top.top1_key(field), player_id), True)
        top_changes[player_id] = changes
    for (ranking_name, player_id), record in strict_records.items():
        if player_id not in targets:
            continue
        old = previous[1][ranking_name, player_id]
        ranking = SpeedRankingCache(ranking_name)
        for stat in RULES:
            value, old_value = record[stat], old[stat]
            if value is None or value == old_value:
                continue
            if old_value is not None and (value > old_value if stat.endswith('t') else value < old_value):
                continue
            if record[f'{stat}_id'] not in (targets[player_id] or []):
                continue
            before = {'value': old_value, 'video_id': old[f'{stat}_id']} if old_value is not None else None
            after = {'value': value, 'video_id': record[f'{stat}_id']}
            strict_changes.append((player_id, {'ranking_name': ranking_name, 'field': stat, 'old': before, 'new': after}))
            tasks['strict', player_id, ranking_name, stat] = ((ranking.rank_key(stat), player_id), False)
    return {'pb': pb_fields, 'top': top_changes, 'strict': strict_changes, 'lsf_videos': lsf_videos, 'tasks': tasks, 'old_ranks': _read_ranks(tasks)}


def publish_news(snapshots, previous, derived_changes, ranking, targets, before, after):
    tasks = snapshots['tasks']
    old_ranks = snapshots['old_ranks']
    wanted = {}
    events = []
    fields = list(snapshots['pb'])
    if fields:
        with pipeline() as pipe:
            for player_id, field in fields:
                pipe.hget(ranking.player_key(player_id), field)
            rows = pipe.execute()
        for (player_id, field), raw in zip(fields, rows):
            if raw is None:
                continue
            payload = {'field': field, 'old': previous[2][player_id].get(field), 'new': json.loads(raw)}
            channels = target_channels('pb', payload)
            if not channels:
                continue
            if 'pb' in channels:
                for name, part in snapshots['pb'][player_id, field]:
                    task = ('derived', player_id, name, part)
                    wanted[task] = tasks[task]
            events.append(('pb', player_id, payload, 'pb' in channels))
    for player_id, video_ids in targets.items():
        old_lsf, old_rank = before.get(player_id, (None, None))
        new_lsf, new_rank = after.get(player_id, (None, None))
        if new_rank is None or old_lsf == new_lsf:
            continue
        # A mixed batch can also contain strict-NG-only changes; those videos
        # must not be attributed to an LSF improvement.
        related = snapshots['lsf_videos'][player_id]
        ids = [video_id for video_id in (video_ids or []) if video_id in related]
        if not ids:
            continue
        payload = {
            'video_id': ids[0], 'video_ids': ids,
            'old': {'lsf': old_lsf, 'rank': old_rank + 1 if old_rank is not None else None} if old_lsf is not None else None,
            'new': {'lsf': new_lsf, 'rank': new_rank + 1},
        }
        channels = target_channels('lsf', payload)
        if not channels:
            continue
        if 'lsf' in channels:
            for change in snapshots['top'].get(player_id, []):
                task = (change['kind'], player_id, change['field'])
                wanted[task] = tasks[task]
        events.append(('lsf', player_id, payload, 'lsf' in channels))
    for player_id, payload in snapshots['strict']:
        task = ('strict', player_id, payload['ranking_name'], payload['field'])
        wanted[task] = tasks[task]
    new_ranks = _read_ranks(wanted)
    fallback = None
    for category, player_id, payload, section in events:
        if category == 'pb' and section:
            mode = payload['field'].split(':')[0]
            first_mode = not any(field.startswith(f'{mode}:') for field in previous[2][player_id])
            extra = []
            for name, field in snapshots['pb'][player_id, payload['field']]:
                old = previous[3].get(player_id, {}).get(name, {}).get(field)
                if old is None and first_mode:
                    if fallback is None:
                        fallback = defaults()
                    old = fallback[name][field]
                new = derived_changes[player_id][name].get(field)
                task = ('derived', player_id, name, field)
                extra.append({'ranking': name, 'field': field, 'old': {'value': old, 'rank': old_ranks[task]} if old is not None else None, 'new': {'value': new, 'rank': new_ranks[task]}})
            payload['derived'] = extra
        elif category == 'lsf' and section:
            payload['changes'] = []
            for change in snapshots['top'].get(player_id, []):
                task = (change['kind'], player_id, change['field'])
                payload['changes'].append({**change, 'old': _ranked(change['old'], old_ranks[task]), 'new': _ranked(change['new'], new_ranks[task])})
        emit(category, player_id, payload)
    for player_id, payload in snapshots['strict']:
        task = ('strict', player_id, payload['ranking_name'], payload['field'])
        emit('strict_ng', player_id, {**payload, 'old': _ranked(payload['old'], old_ranks[task]), 'new': _ranked(payload['new'], new_ranks[task])})
