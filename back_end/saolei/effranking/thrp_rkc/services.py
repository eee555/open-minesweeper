from .cache import ThrpRKCRankingCache
from ..thrp.services import rebuild_player_record as rebuild_thrp_record, rebuild_thrp_ranks
from ..thrp.utils import NormalRankStat


def rebuild_player_record(player_id: int, stat: NormalRankStat):
    return rebuild_thrp_record(player_id, stat, ranking=ThrpRKCRankingCache())


def rebuild_thrp_rkc_ranks(batch_size: int = 1000):
    return rebuild_thrp_ranks(batch_size, ranking_type=ThrpRKCRankingCache)
