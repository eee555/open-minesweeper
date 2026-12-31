from config.text_choices import MS_TextChoices
from .utils import LEVELS, NF_STAT, RANK_STATS
from ..cache import EfficiencyRankingCache


class ThrpRankingCache(EfficiencyRankingCache):
    ranking_name = 'thrp'
    mode = MS_TextChoices.Mode.STD
    stats = RANK_STATS
    record_fields = (*LEVELS, NF_STAT)
