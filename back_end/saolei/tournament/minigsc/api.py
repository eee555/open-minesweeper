from datetime import datetime

from django.db import transaction
from django.http import HttpRequest, HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django_ratelimit.decorators import ratelimit
from ninja import Field, File, Form, Router, Schema
from ninja.decorators import decorate_view
from ninja.files import UploadedFile
from ninja.orm import create_schema
from pydantic import PositiveInt

from config.text_choices import Tournament_TextChoices
from config.tournaments import TournamentWeights
from identifier.models import Identifier
from identifier.services import bind_identifier
from identifier.utils import verify_identifier
from tournament.cache import TournamentCache
from tournament.models import MiniGSCParticipant, MiniGSCTournament
from tournament.schema import ParticipantOutBase
from userprofile.decorators import admin_csrf_required, login_required_error
from userprofile.models import UserProfile
from userprofile.utils import has_identity_access
from utils.exceptions import ExceptionToResponse
from utils.response import HttpResponseConflict, identity_access_required_response
from utils.schema import DBTaskOut, MySQLPositiveInteger
from videomanager.schema import VideoBaseOut
from .decorators import MiniGSC_admin_required
from .services import bind_minigsc_history_identifier, import_minigsc_history_scores, prepare_minigsc_history_videos, upload_minigsc_history_video
from .tasks import helper_minigsc_finish_tournament

router = Router()
tournament_cache = TournamentCache()


class NewMiniGSCTournamentIn(Schema):
    id: int
    start_time: datetime | None = None
    end_time: datetime | None = None


class RegisterMiniGSCParticipantIn(Schema):
    identifier: str
    order: int


class MiniGSCOrderIn(Schema):
    order: int


class PublicizeIn(Schema):
    tournament_id: int
    publicize_result: bool


class PublicizeOut(Schema):
    user_id: int
    publicize_result: bool


class MiniGSCVideoOut(VideoBaseOut):
    original_hash: str | None = None


MiniGSCInfoOut = create_schema(
    MiniGSCTournament,
    fields=['id', 'order', 'start_time', 'end_time', 'state'],
    custom_fields=[
        ('token', str, ''),
        ('host_id', int | None, None),
    ],
)


MiniGSCScoreOut = create_schema(
    MiniGSCParticipant,
    fields=[
        'id',
        'start_time', 'end_time',
        'rank', 'rank_score',
        'bt1st', 'bt10th', 'bt10sum',
        'it1st', 'it5th', 'it5sum',
        'et1st', 'et3th', 'et3sum',
        'manual_scores',
    ],
    custom_fields=[
        ('user_id', int, 0),
        ('has_videos', bool, False),
        ('arbiter_identifier', str | None, Field(None, alias='arbiter_identifier.identifier')),
    ],
    base_class=ParticipantOutBase,
)


class MiniGSCResultOut(Schema):
    user_id: int
    bt_videos: list[list[int]]
    it_videos: list[list[int]]
    et_videos: list[list[int]]


class HistoryPrepareIn(Schema):
    order: PositiveInt
    user_id: PositiveInt


class HistoryIdentifierIn(Schema):
    identifier: str = Field(max_length=80)


class IdentifierBindingOut(Schema):
    identifier: str
    bound: bool


class HistoryScoreIn(Schema):
    bt1st: MySQLPositiveInteger
    bt10th: MySQLPositiveInteger
    bt10sum: MySQLPositiveInteger
    it1st: MySQLPositiveInteger
    it5th: MySQLPositiveInteger
    it5sum: MySQLPositiveInteger
    et1st: MySQLPositiveInteger
    et3th: MySQLPositiveInteger
    et3sum: MySQLPositiveInteger
    bt_videos: list[tuple[int, MySQLPositiveInteger]] | None = Field(None, min_length=10, max_length=10)
    it_videos: list[tuple[int, MySQLPositiveInteger]] | None = Field(None, min_length=5, max_length=5)
    et_videos: list[tuple[int, MySQLPositiveInteger]] | None = Field(None, min_length=3, max_length=3)


class HistoryUserScoreIn(HistoryScoreIn):
    user_id: PositiveInt


class HistoryAnonymousScoreIn(HistoryScoreIn):
    arbiter_identifier: str = Field(min_length=1, max_length=80)


class HistoryUserBatchIn(Schema):
    order: PositiveInt
    rows: list[HistoryUserScoreIn] = Field(min_length=1, max_length=10)


class HistoryAnonymousBatchIn(Schema):
    order: PositiveInt
    rows: list[HistoryAnonymousScoreIn] = Field(min_length=1, max_length=10)


def _get_history_tournament(request: HttpRequest, order: int):
    tournament = get_object_or_404(MiniGSCTournament.objects.select_for_update(), order=order)
    if not request.user.is_staff and tournament.host_id != request.user.pk:
        raise ExceptionToResponse('tournament', 'permission', status_code=403)
    if tournament.state != Tournament_TextChoices.State.AWARDED or tournament.end_time is None:
        raise ExceptionToResponse('tournament', 'not_awarded', status_code=409)
    return tournament


def _get_history_video_participant(request: HttpRequest, participant_id: int):
    participant = get_object_or_404(MiniGSCParticipant.objects.select_related('user', 'tournament__minigsctournament'), pk=participant_id)
    _get_history_tournament(request, participant.tournament.minigsctournament.order)
    if participant.manual_scores or participant.user_id is None:
        raise ExceptionToResponse('participant', 'not_video_source', status_code=409)
    return participant


@router.post('/history/prepare', response=MiniGSCScoreOut)
@decorate_view(login_required_error, admin_csrf_required)
def create_history_participant(request: HttpRequest, data: HistoryPrepareIn):
    """
    - `login_required_error`
    - `admin_csrf_required`

    获取或创建录像来源参赛者，规则与 GSC 补录一致。
    """
    with transaction.atomic():
        tournament = _get_history_tournament(request, data.order)
        user = get_object_or_404(UserProfile.objects.select_for_update(), pk=data.user_id)
        return prepare_minigsc_history_videos(tournament, user)


@router.post('/history/participants/{participant_id}/identifier', response=IdentifierBindingOut)
@decorate_view(login_required_error, admin_csrf_required)
def bind_history_identifier(request: HttpRequest, participant_id: int, data: HistoryIdentifierIn):
    """
    - `login_required_error`
    - `admin_csrf_required`
    """
    with transaction.atomic():
        participant = _get_history_video_participant(request, participant_id)
        return bind_minigsc_history_identifier(participant, data.identifier)


@router.post('/history/participants/{participant_id}/videos', response=VideoBaseOut)
@decorate_view(login_required_error, admin_csrf_required)
def upload_history_video(request: HttpRequest, participant_id: int, upload_time: datetime = Form(...), file: UploadedFile = File(...)):  # noqa: B008
    """
    - `login_required_error`
    - `admin_csrf_required`
    """
    try:
        with transaction.atomic():
            participant = _get_history_video_participant(request, participant_id)
            return upload_minigsc_history_video(participant, file, upload_time)
    except ExceptionToResponse as exc:
        status = exc.status_code if exc.status_code >= 400 else 400
        raise ExceptionToResponse(exc.obj, exc.category, status_code=status) from exc


@router.post('/history/scores/users', response=int)
@decorate_view(login_required_error, admin_csrf_required)
def import_history_user_scores(request: HttpRequest, data: HistoryUserBatchIn):
    """
    - `login_required_error`
    - `admin_csrf_required`
    """
    with transaction.atomic():
        tournament = _get_history_tournament(request, data.order)
        return import_minigsc_history_scores(tournament, data.rows)


@router.post('/history/scores/anonymous', response=int)
@decorate_view(login_required_error, admin_csrf_required)
def import_history_anonymous_scores(request: HttpRequest, data: HistoryAnonymousBatchIn):
    """
    - `login_required_error`
    - `admin_csrf_required`
    """
    with transaction.atomic():
        tournament = _get_history_tournament(request, data.order)
        return import_minigsc_history_scores(tournament, data.rows, anonymous=True)


def task_response(task):
    return {
        'type': 'success',
        'data': {
            'task_id': str(task.id),
        },
    }


@router.post('/new')
@decorate_view(MiniGSC_admin_required)
def new_minigsc_tournament(request: HttpRequest, data: NewMiniGSCTournamentIn = Form(...)):  # noqa: B008
    """
    - `MiniGSC_admin_required`

    小金羊杯主办方或管理员可创建比赛。
    """
    if MiniGSCTournament.objects.filter(order=data.id).exists():
        return HttpResponseConflict()

    MiniGSCTournament.objects.create(
        subclass=Tournament_TextChoices.Subclass.MINIGSC,
        start_time=data.start_time,
        end_time=data.end_time,
        state=Tournament_TextChoices.State.PENDING,
        host=request.user,
        weight=TournamentWeights.MINIGSC,
        order=data.id,
    )

    return HttpResponse()


@router.get('/admin-info', response=MiniGSCInfoOut)
def get_minigsc_tournament(request: HttpRequest, order: int):
    return get_object_or_404(MiniGSCTournament, order=order)


@router.get('/results', response=list[MiniGSCResultOut])
def get_results(request: HttpRequest, tournament_id: int):
    tournament = get_object_or_404(MiniGSCTournament, tournament_ptr_id=tournament_id)
    if tournament.state != Tournament_TextChoices.State.AWARDED:
        return HttpResponseForbidden()
    return [
        MiniGSCResultOut(
            user_id=participant.user_id or 0,
            bt_videos=participant.bt_videos,
            it_videos=participant.it_videos,
            et_videos=participant.et_videos,
        )
        for participant in MiniGSCParticipant.objects.filter(tournament=tournament).order_by('rank', 'id')
    ]


@router.post('/participant')
@decorate_view(login_required_error)
def create_minigsc_participant(request: HttpRequest, data: MiniGSCOrderIn = Form(...)):  # noqa: B008
    """
    - `login_required_error`
    """
    user = request.user
    if not has_identity_access(user):
        return identity_access_required_response()
    tournament = get_object_or_404(MiniGSCTournament, order=data.order)
    if tournament.state != Tournament_TextChoices.State.NORMAL or tournament.end_time is None or timezone.now() >= tournament.end_time:
        return HttpResponseForbidden()
    if not tournament._token:
        return HttpResponseForbidden()

    MiniGSCParticipant.objects.get_or_create(
        tournament=tournament,
        user=user,
        defaults={
            'token': tournament._token,
            'start_time': tournament.start_time,
            'end_time': tournament.end_time,
        },
    )
    return {'type': 'success'}


@router.post('/participant/identifier')
@decorate_view(login_required_error)
def register_minigsc_participant_identifier(request: HttpRequest, data: RegisterMiniGSCParticipantIn = Form(...)):  # noqa: B008
    """
    - `login_required_error`
    """
    user: UserProfile = request.user
    tournament = get_object_or_404(MiniGSCTournament, order=data.order)
    if not tournament.is_ongoing():
        return HttpResponseForbidden()
    if not tournament.token:
        return HttpResponseForbidden()
    participant = get_object_or_404(MiniGSCParticipant, tournament=tournament, user=user)
    if not data.identifier.endswith(tournament.token):
        raise ExceptionToResponse('identifier', 'suffix')

    if not verify_identifier(data.identifier):
        raise ExceptionToResponse('identifier', 'invalid')
    identifier = Identifier.objects.get(identifier=data.identifier)
    if identifier.userms_id and identifier.userms_id != user.userms_id:
        raise ExceptionToResponse('identifier', 'collision')
    if participant.arbiter_identifier:
        raise ExceptionToResponse('participant', 'registered')
    participant.arbiter_identifier = identifier
    participant.save(update_fields=['arbiter_identifier'])
    if not identifier.userms:
        bind_identifier(identifier, user.userms)
    return {'type': 'success'}


@router.post('/participant/publicize')
@decorate_view(login_required_error, ratelimit(key='user', rate='30/m', block=True))
def set_participant_publicize(request: HttpRequest, data: PublicizeIn = Form(...)):  # noqa: B008
    """
    - `login_required_error`
    - `ratelimit(key='user', rate='30/m', block=True)`

    参赛者在比赛期间选择是否在主办方网站公开成绩，仅写入 Redis 缓存。
    """
    tournament = get_object_or_404(MiniGSCTournament, tournament_ptr_id=data.tournament_id)
    if not tournament.is_ongoing():
        return HttpResponseForbidden()
    if not tournament_cache.has_participant(request.user.id, tournament.id):
        return HttpResponseForbidden()
    tournament_cache.set_minigsc_publicize(tournament.id, request.user.id, data.publicize_result)
    return {'type': 'success'}


@router.get('/publicize', response=list[PublicizeOut])
@decorate_view(ratelimit(key='ip', rate='2/s'))
def get_participant_publicize(request: HttpRequest, tournament_id: int):
    """
    - `ratelimit(key='ip', rate='2/s')`

    公开返回该届小金羊杯所有参赛者的成绩公开选择。
    """
    tournament = get_object_or_404(MiniGSCTournament, tournament_ptr_id=tournament_id)
    publicize_by_user = tournament_cache.get_minigsc_publicize(tournament.id)
    user_ids = MiniGSCParticipant.objects.filter(tournament=tournament, user_id__isnull=False).values_list('user_id', flat=True)
    return [PublicizeOut(user_id=user_id, publicize_result=publicize_by_user.get(user_id, False)) for user_id in user_ids]


@router.get('/videos', response=list[MiniGSCVideoOut])
@decorate_view(MiniGSC_admin_required, ratelimit(key='user', rate='60/m', block=True))
def get_minigsc_videos(request: HttpRequest, tournament_id: int, since: datetime):
    """
    - `MiniGSC_admin_required`
    - `ratelimit(key='user', rate='60/m', block=True)`

    主办方按时间游标取得该届比赛在该时间之后上传的所有录像。
    """
    tournament = get_object_or_404(MiniGSCTournament, tournament_ptr_id=tournament_id)
    if timezone.is_naive(since):
        since = timezone.make_aware(since)
    return tournament.videos.filter(upload_time__gt=since).order_by('upload_time')


@router.get('/task', response=DBTaskOut | None)
@decorate_view(MiniGSC_admin_required)
def get_minigsc_task(request: HttpRequest, order: int):
    """
    - `MiniGSC_admin_required`

    小金羊杯主办方或管理员可查看结算任务。
    """
    return get_object_or_404(MiniGSCTournament, order=order).task


@router.post('/task/finish')
@decorate_view(MiniGSC_admin_required)
def finish_minigsc_task(request: HttpRequest, data: MiniGSCOrderIn = Form(...)):  # noqa: B008
    """
    - `MiniGSC_admin_required`

    小金羊杯主办方或管理员可启动已结束比赛的结算任务。
    """
    tournament = get_object_or_404(MiniGSCTournament, order=data.order)
    if not tournament.is_ended():
        return HttpResponseForbidden()

    return task_response(helper_minigsc_finish_tournament(tournament))
