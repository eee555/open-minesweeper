from functools import partial
import logging

from django.db import transaction

from config.text_choices import MS_TextChoices
from utils.querysets import player_batches
from utils.ranking_lock import ranking_access
from videomanager.models import VideoModel
from .cache import pipeline
from .news import prepare_news, publish_news
from .pb import services as pb
from .pb.cache import PBRankingCache
from .pb_derived import services as pb_derived
from .pb_derived.cache import PBDerivedCache
from .saolei import services as saolei
from .saolei.utils import RANKING_NAMES as SAOLEI_RANKING_NAMES
from .strict_ng import services as strict_ng
from .strict_ng.utils import RANKING_NAMES as STRICT_NG_RANKING_NAMES, RULES
from .top import services as top
from .top.cache import TopRankingCache
from .utils import log_update_errors


logger = logging.getLogger(__name__)


def _read_records(players):
    players = list(players)
    derived = PBDerivedCache()
    with pipeline() as pipe:
        saolei.read_records(pipe, players)
        strict_ng.read_records(pipe, players)
        PBRankingCache().read_records(pipe, players)
        derived_width = derived.read_records(pipe, players)
        TopRankingCache().read_records(pipe, players)
        results = pipe.execute()
    split = len(SAOLEI_RANKING_NAMES)
    strict_split = split + len(STRICT_NG_RANKING_NAMES)
    pb_split = strict_split + len(players)
    derived_split = pb_split + derived_width
    return (
        saolei.unpack_records(results[:split], players),
        strict_ng.unpack_records(results[split:strict_split], players),
        PBRankingCache().unpack_records(results[strict_split:pb_split], players),
        derived.unpack_records(results[pb_split:derived_split], players),
        TopRankingCache.unpack_records(results[-1], players),
    )


def _news_targets(old_top, top_records, pb_changes, old_strict=None, strict_records=None):
    """合并 PB、Top、强无猜变动玩家，保留真实触发录像（含同 id 成绩变化）。"""
    pb_videos = {}
    for (player_id, _), candidate in pb_changes.items():
        if candidate is not None:
            pb_videos.setdefault(player_id, set()).add(candidate[0])
    targets = {}
    for player_id, record in top_records.items():
        old = old_top[player_id]
        if record == old and player_id not in pb_videos:
            continue
        old_values = {(field, item['video_id']): item['value'] for field, value in old.items() for item in value['videos']}
        triggers = {
            item['video_id']
            for field, value in record.items()
            for item in value['videos']
            if old_values.get((field, item['video_id'])) != item['value']
        } | pb_videos.get(player_id, set())
        targets[player_id] = sorted(triggers) if triggers else None
    for player_id, videos in pb_videos.items():
        if player_id not in targets:
            targets[player_id] = sorted(videos)
    for key, record in (strict_records or {}).items():
        player_id = key[1]
        old = old_strict[key]
        changed_ids = {record[f'{stat}_id'] for stat in RULES if record[stat] is not None and (record[stat], record[f'{stat}_id']) != (old[stat], old[f'{stat}_id'])}
        if changed_ids:
            targets[player_id] = sorted(set(targets.get(player_id) or []) | changed_ids)
    return targets


def _write_records(previous, saolei_records, strict_ng_records, pb_changes, top_records, news_targets=None):
    """写入前备好待修改玩家的旧快照，写入后再取一次，新闻由调用路径决定是否发布。"""
    old_saolei, old_strict_ng, old_pb, old_derived, old_top = previous
    ranking = PBRankingCache()
    derived = PBDerivedCache()
    top_ranking = TopRankingCache()
    derived_changes = pb_derived.prepare_changes(old_pb, pb_changes, old_derived) if pb_changes else {}
    previous_ranks = ranking.read_previous_ranks(old_pb, pb_changes) if pb_changes else {}
    snapshots = None
    lsf_before = {}
    if news_targets:
        try:
            snapshots = prepare_news(previous, strict_ng_records, pb_changes, top_records, news_targets)
            lsf_before = top_ranking.lsf_snapshot(news_targets)
        except Exception:
            snapshots = None
            logger.exception('Failed to capture speed ranking news snapshots')
    with pipeline() as pipe:
        saolei.write_records(pipe, old_saolei, saolei_records)
        strict_ng.write_records(pipe, old_strict_ng, strict_ng_records)
        ranking.write_changes(pipe, old_pb, pb_changes)
        derived.write_changes(pipe, old_derived, derived_changes)
        affected = top.write_records(pipe, old_top, top_records)
        pipe.execute()
    lsf_after = top.complete_update(old_top, top_records, affected, ranking=top_ranking, snapshot_players=news_targets)
    if pb_changes:
        ranking.refresh_changed_ranks(previous_ranks, pb_changes)
    if snapshots is not None:
        try:
            publish_news(snapshots, previous, derived_changes, ranking, news_targets, lsf_before, lsf_after)
        except Exception:
            logger.exception('Failed to assemble speed ranking news')


@ranking_access(operation='speedranking.sync_video')
def _sync_video(video_id: int, previous_player_id: int):
    with log_update_errors('sync_video', video_id=video_id, previous_player_id=previous_player_id):
        video = VideoModel.objects.filter(pk=video_id).values(*saolei.VIDEO_FIELDS, 'iqg').first()
        players = {previous_player_id}
        if video:
            players.add(video['player_id'])
        previous = _read_records(players)
        saolei_records = saolei.prepare_video_update(video, video_id, previous[0])
        strict_ng_records = strict_ng.prepare_video_update(video, video_id, previous[1])
        pb_changes = pb.prepare_video_update(video, video_id, previous[2])
        top_records = top.prepare_video_update(video, video_id, previous[4])
        news_eligible = video and video['state'] == MS_TextChoices.State.OFFICIAL and not video['ongoing_tournament']
        news_targets = {video['player_id']: [video_id]} if news_eligible else None
        _write_records(previous, saolei_records, strict_ng_records, pb_changes, top_records, news_targets=news_targets)


def sync_video(video_id: int, previous_player_id: int):
    """提交后共同读取、分别判断并共同写入各大榜，PB 随后刷新 rank。"""
    transaction.on_commit(partial(_sync_video, video_id, previous_player_id))


@ranking_access(operation='speedranking.update_videos')
def _update_videos(videos, remove: bool):
    with log_update_errors('remove_videos' if remove else 'add_videos'):
        for players in player_batches(videos, 100):
            subset = videos.filter(player_id__in=players)
            previous = _read_records(players)
            if remove:
                video_ids = {}
                for player_id, video_id in subset.values_list('player_id', 'id'):
                    video_ids.setdefault(player_id, []).append(video_id)
                ids_by_player = {player_id: set(ids) for player_id, ids in video_ids.items()}
                saolei_records = saolei.prepare_remove_videos(ids_by_player, previous[0])
                strict_ng_records = strict_ng.prepare_remove_videos(ids_by_player, previous[1])
                pb_changes = pb.prepare_remove_videos(ids_by_player, previous[2])
                top_records = top.prepare_remove_videos(ids_by_player, previous[4])
                news_targets = None
            else:
                saolei_records = saolei.prepare_add_videos(subset, previous[0])
                strict_ng_records = strict_ng.prepare_add_videos(subset, previous[1])
                pb_changes = pb.prepare_add_videos(subset, previous[2])
                top_records = top.prepare_add_videos(subset, previous[4])
                news_targets = _news_targets(previous[4], top_records, pb_changes, previous[1], strict_ng_records)
            _write_records(previous, saolei_records, strict_ng_records, pb_changes, top_records, news_targets=news_targets)


def add_videos_to_speed_ranks(videos):
    """批量吸收已公开或已审核的录像，数据库事务提交后更新各大榜。"""
    transaction.on_commit(partial(_update_videos, videos.all(), False))


def remove_videos_from_speed_ranks(videos):
    """批量失效后仅补位保持的纪录；传入按录像 id 固定的 queryset。"""
    transaction.on_commit(partial(_update_videos, videos.all(), True))
