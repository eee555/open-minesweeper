from functools import partial
import logging

from django.db import transaction

from utils.querysets import player_batches
from videomanager.models import VideoModel
from .cache import pipeline
from .news import news_rank_tasks, prepare_news, publish_news, queue_news_ranks, read_news_ranks
from .nf_ioe import services as nf_ioe
from .nf_ioe.cache import NFIOERankingCache
from .nf_ioe.utils import is_eligible
from .path import services as path_ranking
from .path.cache import PathRankingCache
from .path.utils import is_eligible as is_path_eligible
from .thrp.cache import ThrpRankingCache
from .thrp.nf_services import refresh_expert_nf_records
from .thrp.services import prepare_add_videos, prepare_remove_videos, prepare_video_update, VIDEO_FIELDS, write_records
from .thrp.utils import is_eligible as is_thrp_eligible, is_expert_nf
from .thrp_rkc.cache import ThrpRKCRankingCache
from .tpe import services as tpe
from .tpe.cache import TPERankingCache
from .tpe.utils import is_eligible as is_tpe_eligible
from .utils import log_update_errors


logger = logging.getLogger(__name__)


def _read_records(rankings, players):
    players = list(players)
    with pipeline() as pipe:
        for ranking in rankings:
            pipe.hmget(ranking.detail_key, players)
        rows = pipe.execute()
    return {ranking.ranking_name: ranking.parse_records(players, raw) for ranking, raw in zip(rankings, rows)}


def _write_with_news(entries, publish=True):
    """共用一次写入 pipeline；写入前后各取一次名次，仅成绩变优时发布新闻。"""
    candidates = []
    tasks = {}
    old_ranks = {}
    if publish:
        try:
            candidates = prepare_news(entries)
            tasks = news_rank_tasks(candidates)
            old_ranks = read_news_ranks(tasks)
        except Exception:
            candidates, tasks = [], {}
            logger.exception('Failed to capture efficiency news snapshots')
    with pipeline() as pipe:
        for ranking, previous, records in entries:
            if ranking.ranking_name in ('thrp', 'thrp_rkc'):
                write_records(ranking, previous, records, pipe=pipe)
            elif ranking.ranking_name == 'tpe':
                tpe.write_records(ranking, previous, records, pipe=pipe)
            elif ranking.ranking_name == 'nf_ioe':
                nf_ioe.write_records(ranking, previous, records, pipe=pipe)
            elif ranking.ranking_name == 'path':
                path_ranking.write_records(ranking, previous, records, pipe=pipe)
        queue_news_ranks(pipe, tasks)
        results = pipe.execute()
    if candidates:
        try:
            publish_news(candidates, old_ranks, dict(zip(tasks, results[-len(tasks):])))
        except Exception:
            logger.exception('Failed to assemble efficiency news')


def _sync_video(video_id: int, previous_video: dict, ranking_names: set[str]):
    with log_update_errors('sync_video', video_id=video_id, previous_player_id=previous_video['player_id']):
        video = VideoModel.objects.filter(pk=video_id).values(*set(VIDEO_FIELDS + nf_ioe.VIDEO_FIELDS + tpe.VIDEO_FIELDS + path_ranking.VIDEO_FIELDS)).first()
        players = {previous_video['player_id']}
        if video:
            players.add(video['player_id'])
        rankings = []
        for ranking in (ThrpRankingCache(), ThrpRKCRankingCache()):
            if ranking.ranking_name in ranking_names and (is_thrp_eligible(previous_video, ranking.mode) or is_thrp_eligible(video, ranking.mode)):
                rankings.append(ranking)
        if 'nf_ioe' in ranking_names and (is_eligible(previous_video) or is_eligible(video)):
            rankings.append(NFIOERankingCache())
        if 'tpe' in ranking_names and (is_tpe_eligible(previous_video) or is_tpe_eligible(video)):
            rankings.append(TPERankingCache())
        if 'path' in ranking_names and (is_path_eligible(previous_video) or is_path_eligible(video)):
            rankings.append(PathRankingCache())
        if not rankings:
            return
        previous = _read_records(rankings, players)
        entries = []
        for ranking in rankings:
            if ranking.ranking_name in ('thrp', 'thrp_rkc'):
                old = previous[ranking.ranking_name]
                records = prepare_video_update(video, video_id, old, ranking.mode)
                if ranking.ranking_name == 'thrp':
                    nf_players = {item['player_id'] for item in (previous_video, video) if is_expert_nf(item)}
                    refresh_expert_nf_records(records, nf_players)
                entries.append((ranking, old, records))
        if 'nf_ioe' in previous:
            ioe_records = nf_ioe.prepare_video_update(video, video_id, previous['nf_ioe'])
            entries.append((NFIOERankingCache(), previous['nf_ioe'], ioe_records))
        if 'tpe' in previous:
            tpe_records = tpe.prepare_video_update(video, video_id, previous['tpe'])
            entries.append((TPERankingCache(), previous['tpe'], tpe_records))
        if 'path' in previous:
            path_records = path_ranking.prepare_video_update(video, video_id, previous['path'])
            entries.append((PathRankingCache(), previous['path'], path_records))
        _write_with_news(entries)


def sync_video(video_id: int, previous_video: dict, ranking_names: set[str]):
    """数据库提交后读取持久化的派生成绩，再刷新受影响玩家。"""
    transaction.on_commit(partial(_sync_video, video_id, previous_video, ranking_names))


def _update_videos(videos, remove: bool):
    with log_update_errors('remove_videos' if remove else 'add_videos'):
        thrp_rankings = [ThrpRankingCache(), ThrpRKCRankingCache()]
        ioe_ranking = NFIOERankingCache()
        tpe_ranking = TPERankingCache()
        path_cache = PathRankingCache()
        for players in player_batches(videos, 100):
            subset = videos.filter(player_id__in=players)
            previous = _read_records([*thrp_rankings, ioe_ranking, tpe_ranking, path_cache], players)
            entries = []
            for ranking in thrp_rankings:
                old = previous[ranking.ranking_name]
                records = prepare_remove_videos(subset, old, ranking.mode) if remove else prepare_add_videos(subset, old, ranking.mode)
                if ranking.ranking_name == 'thrp':
                    refresh_expert_nf_records(records, players)
                entries.append((ranking, old, records))
            ioe_records = nf_ioe.prepare_remove_videos(subset, previous['nf_ioe']) if remove else nf_ioe.prepare_add_videos(subset, previous['nf_ioe'])
            tpe_records = tpe.prepare_remove_videos(subset, previous['tpe']) if remove else tpe.prepare_add_videos(subset, previous['tpe'])
            path_records = path_ranking.prepare_remove_videos(subset, previous['path']) if remove else path_ranking.prepare_add_videos(subset, previous['path'])
            _write_with_news([*entries, (ioe_ranking, previous['nf_ioe'], ioe_records), (tpe_ranking, previous['tpe'], tpe_records), (path_cache, previous['path'], path_records)], publish=not remove)


def add_videos_to_eff_ranks(videos):
    """批量吸收获得排行资格的录像，不逐条触发保存信号。"""
    transaction.on_commit(partial(_update_videos, videos.all(), False))


def remove_videos_from_eff_ranks(videos):
    """批量失效后补位，调用方传入由固定录像 id 定位的 queryset。"""
    transaction.on_commit(partial(_update_videos, videos.all(), True))
