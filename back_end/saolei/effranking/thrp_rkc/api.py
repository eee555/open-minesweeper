from django_ratelimit.decorators import ratelimit
from ninja import Form, Router, Schema
from ninja.decorators import decorate_view
from ninja.errors import HttpError

from userprofile.decorators import staff_required
from userprofile.models import UserProfile
from .cache import ThrpRKCRankingCache
from .services import rebuild_player_record
from ..schema import ThrpRecordOut
from ..thrp.utils import NormalRankStat

router = Router()


class PlayerRecordOut(ThrpRecordOut):
    ranks: dict[NormalRankStat, int | None]


class RankingOut(Schema):
    count: int
    players: list[ThrpRecordOut]


@router.get('/rank', response=RankingOut)
@decorate_view(ratelimit(key='ip', rate='5/s'))
def get_ranking(request, stat: NormalRankStat = 'sum', start: int = 0, end: int = 20):
    """
    - ratelimit(key='ip', rate='5/s')
    """
    start = max(0, start)
    end = min(max(start, end), start + 100)
    return ThrpRKCRankingCache().get_range(stat, start, end)


@router.get('/player/{player_id}', response=PlayerRecordOut)
@decorate_view(ratelimit(key='ip', rate='5/s'))
def get_player_record(request, player_id: int):
    """
    - ratelimit(key='ip', rate='5/s')
    """
    return ThrpRKCRankingCache().get_player(player_id)


@router.post('/admin/rebuild_record', response=ThrpRecordOut)
@decorate_view(staff_required)
def rebuild_record(request, player_id: Form[int], stat: Form[NormalRankStat]):
    """
    - staff_required
    """
    if not UserProfile.objects.filter(pk=player_id).exists():
        raise HttpError(404, 'User not found')
    return rebuild_player_record(player_id, stat)
