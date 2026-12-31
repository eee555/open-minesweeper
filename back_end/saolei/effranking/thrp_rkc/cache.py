from config.text_choices import MS_TextChoices
from ..thrp.cache import ThrpRankingCache
from ..thrp.utils import LEVELS, NORMAL_RANK_STATS


class ThrpRKCRankingCache(ThrpRankingCache):
    ranking_name = 'thrp_rkc'
    mode = MS_TextChoices.Mode.RKC
    stats = NORMAL_RANK_STATS
    record_fields = LEVELS
