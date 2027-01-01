"""Efficiency news and its sum snapshots share the existing write pipeline."""
from dataclasses import dataclass

from news.services import emit
from news.utils import target_channels, THRP_SECTION_MINIMUM
from .cache import EfficiencyRankingCache, pipeline
from .nf_ioe.utils import record_scores as ioe_record_scores
from .path.utils import record_scores as path_record_scores
from .thrp.utils import NF_STAT, record_scores as thrp_record_scores
from .tpe.utils import record_scores as tpe_record_scores

CATEGORY = 'eff'


@dataclass
class NewsCandidate:
    ranking: EfficiencyRankingCache
    player_id: int
    stat: str
    old: dict | None
    new: dict
    total: dict | None = None


def _scores(ranking, record):
    if ranking.ranking_name in ('thrp', 'thrp_rkc'):
        return thrp_record_scores(record)
    if ranking.ranking_name == 'nf_ioe':
        return ioe_record_scores(record)
    if ranking.ranking_name == 'path':
        return path_record_scores(record)
    if ranking.ranking_name == 'tpe':
        return tpe_record_scores(record)
    raise ValueError('Unsupported efficiency news ranking')


def _news_value(ranking, record, stat, scores):
    """保留原始成绩、NF 满分局数或 NF IOE 单项用时；缺项返回 None。"""
    if ranking.ranking_name in ('path', 'tpe'):
        value = scores[stat]
        if value is None:
            return None
        return {'value': value, 'video_id': None if stat.startswith('sum') else record[stat]['video_id'], 'count': None, 'timems': None}
    if stat == 'sum':
        level_fields = (field for field in ranking.record_fields if field != NF_STAT)
        parts = [record[field] for field in level_fields if record.get(field) is not None]
        if not parts:
            return None
        return {'value': sum(part['value'] for part in parts), 'video_id': None, 'count': None, 'timems': None}
    if stat == NF_STAT:
        nf = record.get(NF_STAT)
        if nf is None:
            return None
        return {'value': nf['value'], 'video_id': nf['video_ids'][0] if nf['video_ids'] else None, 'count': len(nf['video_ids']), 'timems': None}
    part = record.get(stat)
    if part is None:
        return None
    return {'value': part['value'], 'video_id': part['video_id'], 'count': None, 'timems': part.get('timems')}


def prepare_news(entries):
    """Keep improvement candidates, and one event per newly perfect NF game."""
    candidates = []
    for ranking, previous, records in entries:
        for player_id, record in records.items():
            old = previous[player_id]
            old_scores = _scores(ranking, old)
            new_scores = _scores(ranking, record)
            for stat in ranking.stats:
                if stat == NF_STAT:
                    nf = record.get(stat)
                    if nf and nf['value'] == 1:
                        previous_nf = old.get(stat)
                        ids = set(previous_nf['video_ids']) if previous_nf and previous_nf['value'] == 1 else set()
                        old_value = _news_value(ranking, old, stat, old_scores)
                        new_value = _news_value(ranking, record, stat, new_scores)
                        for video_id in nf['video_ids']:
                            if video_id not in ids:
                                candidates.append(NewsCandidate(ranking, player_id, stat, old_value, {**new_value, 'video_id': video_id}))
                    continue
                if stat == 'sum' and ranking.ranking_name in ('thrp', 'thrp_rkc', 'nf_ioe'):
                    continue
                new_score = new_scores[stat]
                if new_score is None:
                    continue
                old_score = old_scores[stat]
                if old_score is not None and new_score >= old_score:
                    continue
                old_value = _news_value(ranking, old, stat, old_scores)
                new_value = _news_value(ranking, record, stat, new_scores)
                if new_value is None:
                    continue
                total = None
                total_stat = None
                if ranking.ranking_name in ('thrp', 'thrp_rkc') and new_value['value'] >= THRP_SECTION_MINIMUM[stat]:
                    total_stat = 'sum'
                elif not stat.startswith('sum'):
                    if ranking.ranking_name == 'path':
                        total_stat = f'sum_{stat.split("_", 1)[1]}'
                    elif ranking.ranking_name == 'tpe':
                        total_stat = f'sum{stat[1:]}'
                if total_stat and (total_value := _news_value(ranking, record, total_stat, new_scores)) is not None:
                    total = {'field': f'{ranking.ranking_name}:{total_stat}', 'old': _news_value(ranking, old, total_stat, old_scores), 'new': total_value}
                candidates.append(NewsCandidate(ranking, player_id, stat, old_value, new_value, total))
    return candidates


def news_rank_tasks(candidates):
    tasks = {}
    for candidate in candidates:
        ranking, player_id = candidate.ranking, candidate.player_id
        tasks[ranking.ranking_name, player_id, candidate.stat] = ranking
        if candidate.total:
            stat = candidate.total['field'].split(':')[1]
            tasks[ranking.ranking_name, player_id, stat] = ranking
    return tasks


def queue_news_ranks(pipe, tasks):
    for (_, player_id, stat), ranking in tasks.items():
        pipe.zrank(ranking.rank_key(stat), str(player_id))


def read_news_ranks(tasks):
    """写入前读取旧名次；与写入后的查询分开，避免混入写命令的返回值。"""
    if not tasks:
        return {}
    with pipeline() as pipe:
        queue_news_ranks(pipe, tasks)
        return dict(zip(tasks, pipe.execute()))


def _ranked(value, rank):
    return {**value, 'rank': rank + 1 if rank is not None else None} if value is not None else None


def publish_news(candidates, old_ranks, new_ranks):
    """按 PB 新闻的格式逐条发布：field、旧/新成绩与各自名次。"""
    for candidate in candidates:
        ranking, player_id, stat = candidate.ranking, candidate.player_id, candidate.stat
        task = (ranking.ranking_name, player_id, stat)
        old_rank, new_rank = old_ranks[task], new_ranks[task]
        if new_rank is None:
            continue
        payload = {
            'field': f'{ranking.ranking_name}:{stat}',
            'old': _ranked(candidate.old, old_rank),
            'new': _ranked(candidate.new, new_rank),
        }
        if candidate.total and 'eff' in target_channels(CATEGORY, payload):
            total = candidate.total
            total_task = (ranking.ranking_name, player_id, total['field'].split(':')[1])
            payload['sum'] = {'field': total['field'], 'old': _ranked(total['old'], old_ranks[total_task]), 'new': _ranked(total['new'], new_ranks[total_task])}
        emit(CATEGORY, player_id, payload)
