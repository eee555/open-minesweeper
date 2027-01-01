from datetime import datetime, timezone
from typing import Annotated, Literal
from uuid import UUID

from django.db import transaction
from django.http import HttpRequest, HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404
from django_ratelimit.decorators import ratelimit
from django_tasks_db.models import DBTaskResult
from ninja import Field, Form, Query, Router, Schema
from ninja.decorators import decorate_view
from ninja.errors import HttpError
from ninja.orm import create_schema

from config.text_choices import Tournament_TextChoices
from tournament.cache import TOURNAMENT_USER_CACHE_KEYS, TournamentCache
from tournament.events import tournament_state_changed
from tournament.general.services import ensure_general_editable, general_data_available
from tournament.general.tasks import task_general_reweight
from tournament.models import GeneralTournament, GSCTournament, MiniGSCTournament, Tournament, TournamentParticipant, TournamentUser
from tournament.schema import TournamentOut, TournamentParticipantOut
from tournament.services import participant_removal_transaction, reset_participant_registration, validate_tournament_cancellation, with_participant_video_status
from tournament.tasks import enqueue_cancelled_tournament_reveal, task_disqualify_participant
from tournament.weekly.utils import WEEKLY_BEST_FIELDS, WEEKLY_TOTAL_FIELDS
from userprofile.decorators import admin_csrf_required, login_required_error, staff_required
from userprofile.models import UserProfile
from utils.response import HttpResponseConflict
from utils.schema import DBTaskOut, IdIn
from videomanager.models import VideoModel
from videomanager.schema import VideoBaseOut, VideoFullOut

router = Router()
cache = TournamentCache()


class TournamentValidationIn(IdIn):
    valid: bool


class TournamentStaffSetIn(Schema):
    tournament_id: int
    weight: Annotated[int, Field(ge=0, le=4294967295)] | None = None
    host_id: int | None = None


class TournamentSetIn(IdIn):
    start_time: datetime | None = None
    end_time: datetime | None = None
    order: int | None = None
    token: str | None = None


class ParticipantListIn(Schema):
    tournament_id: int
    user_id: int


TournamentUserOut = create_schema(
    TournamentUser,
    fields=[
        'score_current', 'last_updated', 'score_total', 'general_total',
        'gsc_total', 'gsc_best',
        'minigsc_total', 'minigsc_best',
        'weekly_total', *WEEKLY_TOTAL_FIELDS, *WEEKLY_BEST_FIELDS,
        'weekly_eff_total', 'weekly_eff_best', 'weekly_eff_best_year', 'weekly_eff_best_week',
    ],
    custom_fields=[('user_id', int, 0)],
)


class TournamentUserRankingOut(Schema):
    total: int
    data: list[TournamentUserOut]


class TournamentNewsItemOut(Schema):
    id: int
    start_time: datetime | None = None
    end_time: datetime | None = None


class TournamentNewsOut(Schema):
    preparing: list[TournamentNewsItemOut]
    ongoing: list[TournamentNewsItemOut]


@router.get('/get_list', response=list[TournamentOut])
@decorate_view(ratelimit(key='ip', rate='60/m', block=True))
def get_tournament_list(
    request: HttpRequest,
    category: Literal['normal', 'awarded', 'other', 'all'] = 'all',
    subclass: Annotated[list[str] | None, Query()] = None,
    state: Annotated[list[Tournament_TextChoices.State] | None, Query()] = None,
):
    """
    - `ratelimit(key='ip', rate='60/m', block=True)`

    按 category、赛种和状态取交集；subclass、state 均支持重复查询参数传入多个值。
    subclass 按字符串匹配，未知代码没有匹配记录时返回空列表，不触发枚举校验；state 非法值返回 422。
    """
    if category == 'normal':
        tournaments = cache.get_tournament_all()
        if subclass is not None:
            tournaments = [
                tournament
                for tournament in tournaments
                if tournament.subclass in subclass
            ]
        if state is not None:
            tournaments = [
                tournament
                for tournament in tournaments
                if tournament.state in state
            ]
        return tournaments

    queryset = Tournament.objects.all()
    if category == 'awarded':
        queryset = queryset.filter(state=Tournament_TextChoices.State.AWARDED)
    elif category == 'other':
        queryset = queryset.exclude(state__in=[
            Tournament_TextChoices.State.NORMAL,
            Tournament_TextChoices.State.AWARDED,
        ])
    if subclass is not None:
        queryset = queryset.filter(subclass__in=subclass)
    if state is not None:
        queryset = queryset.filter(state__in=state)

    return list(queryset.select_subclasses())


@router.get('/get', response=TournamentOut)
def get_tournament(request: HttpRequest, tournament_id: int):
    return get_object_or_404(Tournament, id=tournament_id).select_subclass()


@router.post('/set')
@decorate_view(login_required_error, admin_csrf_required)
def set_tournament(request: HttpRequest, data: TournamentSetIn = Form(...)):  # noqa: B008
    """
    - `login_required_error`
    - `admin_csrf_required`

    主办方可修改比赛；GSC 和小金羊杯比赛也允许管理员修改。
    """
    tournament = get_object_or_404(Tournament, id=data.id).select_subclass()
    if isinstance(tournament, GeneralTournament):
        raise HttpError(403, 'Use the General configuration endpoint.')
    gsc_like = isinstance(tournament, (GSCTournament, MiniGSCTournament))
    if tournament.host != request.user and not (gsc_like and request.user.is_staff):
        return HttpResponseForbidden()

    update_fields = []
    if data.start_time is not None:
        tournament.start_time = data.start_time
        update_fields.append('start_time')
    if data.end_time is not None:
        tournament.end_time = data.end_time
        update_fields.append('end_time')

    if gsc_like:
        model = type(tournament)
        if data.order is not None:
            if model.objects.exclude(order=tournament.order).filter(order=data.order).exists():
                return HttpResponseConflict()
            tournament.order = data.order
            update_fields.append('order')
        if data.token is not None:
            if model.objects.exclude(order=tournament.order).filter(_token=data.token).exists():
                return HttpResponseConflict()
            if TournamentParticipant.objects.filter(token=data.token).exists():
                return HttpResponseConflict()
            tournament._token = data.token
            update_fields.append('_token')

    if update_fields:
        tournament.save(update_fields=update_fields)
    return HttpResponse()


@router.post('/validate')
@decorate_view(staff_required)
def validate_tournament(request: HttpRequest, data: TournamentValidationIn = Form(...)):  # noqa: B008
    """- staff_required"""
    if not data.valid:
        cancel_tournament(request, IdIn(id=data.id))
        return HttpResponse()
    with transaction.atomic():
        tournament = get_object_or_404(Tournament.objects.select_for_update(), id=data.id).select_subclass()
        if isinstance(tournament, GeneralTournament):
            ensure_general_editable(tournament)
        if not tournament.can_validate():
            return {'type': 'error', 'object': 'tournament', 'category': 'invalid_time'}
        update_fields = tournament.validate()
        if update_fields:
            tournament.save(update_fields=update_fields)
            tournament_state_changed.send_robust(sender=type(tournament), tournament_id=tournament.id, state=tournament.state)
    return HttpResponse()


@router.post('/allow')
@decorate_view(staff_required)
def allow_tournament(request: HttpRequest, data: IdIn = Form(...)):  # noqa: B008
    return validate_tournament(request, TournamentValidationIn(id=data.id, valid=True))


@router.post('/cancel', response={202: DBTaskOut})
@decorate_view(staff_required)
def cancel_tournament(request: HttpRequest, data: IdIn = Form(...)):  # noqa: B008
    """
    - staff_required
    """
    with transaction.atomic():
        tournament = get_object_or_404(Tournament.objects.select_for_update(), id=data.id).select_subclass()
        if isinstance(tournament, GeneralTournament):
            ensure_general_editable(tournament)
        validate_tournament_cancellation(tournament)
        tournament.state = Tournament_TextChoices.State.CANCELLED
        tournament.save(update_fields=['state'])
        tournament_state_changed.send_robust(sender=type(tournament), tournament_id=tournament.id, state=tournament.state)
        return 202, enqueue_cancelled_tournament_reveal(tournament.id)


@router.post('/set_staff', response=TournamentOut | DBTaskOut)
@decorate_view(staff_required)
def set_tournament_staff(request: HttpRequest, data: TournamentStaffSetIn = Form(...)):  # noqa: B008
    with transaction.atomic():
        tournament = get_object_or_404(Tournament.objects.select_for_update(), id=data.tournament_id).select_subclass()
        if isinstance(tournament, GeneralTournament):
            if data.host_id is not None:
                raise HttpError(403, 'General host cannot be reassigned.')
            if tournament.state == Tournament_TextChoices.State.AWARDED and data.weight is not None:
                return task_general_reweight.enqueue(tournament.id, data.weight).db_result
            ensure_general_editable(tournament)
        update_fields = []
        if data.weight is not None:
            tournament.weight = data.weight
            update_fields.append('weight')
        if data.host_id is not None:
            tournament.host = get_object_or_404(UserProfile, id=data.host_id)
            update_fields.append('host')
        if update_fields:
            tournament.save(update_fields=update_fields)
        return tournament


@router.get('/participants', response=list[TournamentParticipantOut])
def get_participant_list(request: HttpRequest, tournament_id: int):
    get_object_or_404(Tournament, id=tournament_id)
    return with_participant_video_status(TournamentParticipant.objects.filter(tournament_id=tournament_id).select_related('arbiter_identifier'))


@router.post('/participant/{participant_id}/reset', response={204: None})
@decorate_view(login_required_error, admin_csrf_required, ratelimit(key='user', rate='30/m', block=True))
def reset_participant(request: HttpRequest, participant_id: int):
    """
    - `login_required_error`
    - `admin_csrf_required`
    - `ratelimit(key='user', rate='30/m', block=True)`

    主办方或管理员重置个人窗口结束满五分钟且没有录像的报名，整场比赛必须仍在进行。
    """
    participant = get_object_or_404(TournamentParticipant.objects.select_related('tournament'), id=participant_id)
    if not request.user.is_staff and participant.tournament.host_id != request.user.id:
        raise HttpError(403, 'Only the tournament host or staff may delete a participant.')
    with participant_removal_transaction(participant) as tournament:
        if not request.user.is_staff and tournament.host_id != request.user.id:
            raise HttpError(403, 'Only the tournament host or staff may delete a participant.')
        participant = get_object_or_404(TournamentParticipant, id=participant_id)
        participant.tournament = tournament
        reset_participant_registration(participant)
    return 204, None


@router.post('/participant/{participant_id}/disqualify', response={202: DBTaskOut})
@decorate_view(login_required_error, admin_csrf_required, ratelimit(key='user', rate='30/m', block=True))
def disqualify_tournament_participant(request: HttpRequest, participant_id: int):
    """
    - login_required_error
    - admin_csrf_required
    - ratelimit(key='user', rate='30/m', block=True)

    已颁奖比赛仅主办方可取消资格；实际删除与积分撤回由同一个 worker 执行。
    """
    participant = get_object_or_404(TournamentParticipant.objects.select_related('tournament'), id=participant_id)
    if participant.tournament.host_id != request.user.id:
        raise HttpError(403, 'Only the tournament host may disqualify a participant.')
    if participant.tournament.state != Tournament_TextChoices.State.AWARDED:
        raise HttpError(403, 'Only awarded tournament participants can be disqualified.')
    if participant.tournament.subclass == Tournament_TextChoices.Subclass.GENERAL:
        raise HttpError(403, 'General participants cannot be disqualified after award.')
    task = task_disqualify_participant.enqueue(participant.id, participant.tournament_id)
    return 202, task.db_result


@router.get('/disqualification-task/{task_id}', response=DBTaskOut)
@decorate_view(login_required_error, ratelimit(key='user', rate='60/m', block=True))
def get_disqualification_task(request: HttpRequest, task_id: UUID):
    """
    - login_required_error
    - ratelimit(key='user', rate='60/m', block=True)
    """
    task = get_object_or_404(DBTaskResult, id=task_id, task_path='tournament.tasks.task_disqualify_participant')
    tournament = get_object_or_404(Tournament, id=task.task_result.args[1])
    if tournament.host_id != request.user.id:
        raise HttpError(403, 'Only the tournament host may inspect this task.')
    return task


@router.get('/user-ranking', response=TournamentUserRankingOut)
def get_tournament_user_ranking(
    request: HttpRequest,
    sort_by: str = 'score_current',
    start: int = 0, end: int = 20,
):
    if sort_by not in TOURNAMENT_USER_CACHE_KEYS:
        raise HttpError(400, 'Invalid tournament user ranking field.')
    start = max(start, 0)
    end = min(max(end, start), start + 100)
    data, total = cache.get_tournament_user_ranking(sort_by, start=start, end=end)
    return {'total': total, 'data': data}


@router.post('/video/{video_id}/reveal', response={204: None})
@decorate_view(login_required_error, ratelimit(key='user', rate='30/m', block=True))
def reveal_video(request: HttpRequest, video_id: int):
    """
    - `login_required_error`
    - `ratelimit(key='user', rate='30/m', block=True)`

    Permanently reveal an owned video without removing any tournament associations.
    """
    with transaction.atomic():
        video = get_object_or_404(VideoModel.objects.select_for_update(), id=video_id)
        if video.player_id != request.user.id:
            raise HttpError(403, 'Only the video owner may reveal it.')
        if video.ongoing_tournament:
            video.ongoing_tournament = False
            # speedranking 的保存信号在事务提交后尝试加入竞速纪录。
            video.save(update_fields=['ongoing_tournament'])
    return 204, None


@router.get('/get_videos/participant', response=list[VideoBaseOut])
def get_participant_videos(request: HttpRequest, tournament_id: int, user_id: int):
    tournament = get_object_or_404(Tournament, id=tournament_id)
    if tournament.state != Tournament_TextChoices.State.AWARDED and request.user.id != user_id:
        return HttpResponseForbidden()
    participant = TournamentParticipant.objects.filter(user_id=user_id, tournament=tournament).first()
    return participant.videos if participant else []


class TournamentVideosOut(Schema):
    videos: list[VideoFullOut]
    next_cursor: int | None
    total: int


@router.get('/get_videos/tournament', response=TournamentVideosOut)
@decorate_view(ratelimit(key='ip', rate='1/s', block=True))
def get_tournament_videos(request: HttpRequest, tournament_id: int, after_id: int = 0, limit: int = 100):
    """
    - `ratelimit(key='ip', rate='1/s', block=True)`
    """
    tournament = get_object_or_404(Tournament, id=tournament_id).select_subclass()
    if tournament.state != Tournament_TextChoices.State.AWARDED and not (isinstance(tournament, GeneralTournament) and request.user.is_authenticated and request.user.id == tournament.host_id and general_data_available(tournament)):
        raise HttpError(403, 'Tournament data is not accessible.')
    if after_id < 0 or not 1 <= limit <= 100:
        raise HttpError(422, 'Invalid cursor or limit.')
    queryset = tournament.videos.select_related('video').order_by('id')
    videos = list(queryset.filter(id__gt=after_id)[:limit + 1])
    has_more = len(videos) > limit
    videos = videos[:limit]
    return {'videos': videos, 'next_cursor': videos[-1].id if has_more else None, 'total': queryset.count()}


@router.get('/get_news', response=TournamentNewsOut)
def get_tournament_news(request: HttpRequest):
    now = datetime.now(tz=timezone.utc)
    normal_tournaments = cache.get_tournament_all()
    return {
        'preparing': [
            {'id': tournament.id, 'start_time': tournament.start_time}
            for tournament in normal_tournaments
            if tournament.start_time is not None and tournament.start_time > now
        ],
        'ongoing': [
            {'id': tournament.id, 'end_time': tournament.end_time}
            for tournament in normal_tournaments
            if tournament.start_time is not None
            and tournament.end_time is not None
            and tournament.start_time <= now < tournament.end_time
        ],
    }
