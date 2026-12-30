from datetime import timedelta
from functools import wraps
from typing import Annotated, Any, Literal

from django.db import transaction
from django.http import HttpRequest
from django.shortcuts import get_object_or_404
from django_ratelimit.decorators import ratelimit
from ninja import Field, Router, Schema
from ninja.decorators import decorate_view
from ninja.orm import create_schema
from pydantic import AwareDatetime, ConfigDict, StrictBool, StrictInt, StrictStr

from config.text_choices import Tournament_TextChoices
from tournament.locks import retain_tournament_admission, tournament_admission
from tournament.models import GeneralParticipant, GeneralTournament
from tournament.schema import ParticipantOutBase, TournamentOut, TournamentParticipantOut
from userprofile.decorators import admin_csrf_required, login_required_error
from userprofile.models import UserProfile
from userprofile.utils import has_identity_access
from utils.exceptions import ExceptionToResponse
from utils.resource_scope import resource_scope
from utils.response import identity_access_required_response
from utils.schema import DBTaskOut
from .services import configure_general, configure_general_columns, ensure_general_editable, general_data_available, register_general_identifier, register_general_participant, save_general_result, supplement_general_participant, validate_general_award, validate_general_config, verify_general_config_text
from .tasks import task_general_award
from .utils import participant_identity

router = Router()
PositiveId = Annotated[StrictInt, Field(gt=0)]


class GeneralInput(Schema):
    model_config = ConfigDict(extra='forbid')


class GeneralIdIn(GeneralInput):
    tournament_id: PositiveId


class GeneralConfigIn(GeneralInput):
    name: dict[str, StrictStr]
    description: dict[str, StrictStr]
    start_time: AwareDatetime
    end_time: AwareDatetime
    live_update: StrictBool = False
    allow_arbiter: StrictBool = False
    registration_mode: Literal['fixed', 'window']
    participant_duration: Annotated[StrictInt, Field(gt=0)] | None = None


class GeneralSetIn(GeneralConfigIn, GeneralIdIn):
    pass


class GeneralColumnsIn(GeneralIdIn):
    row_type: list[dict[str, StrictStr]]


class GeneralIdentityIn(GeneralIdIn):
    user_id: PositiveId | None
    display_name: StrictStr = ''


class GeneralSupplementIn(GeneralIdentityIn):
    start_time: AwareDatetime
    end_time: AwareDatetime
    token: StrictStr = Field(min_length=1, max_length=80)


class GeneralResultIn(GeneralIdentityIn):
    rank: Annotated[StrictInt, Field(ge=1, le=65535)]
    rank_score: Annotated[StrictInt, Field(ge=0, le=65535)]
    row_data: dict[str, Any]


class GeneralIdentifierIn(GeneralIdIn):
    identifier: StrictStr = Field(min_length=1, max_length=80)


GeneralResultOut = create_schema(
    GeneralParticipant,
    fields=['id', 'display_name', 'rank', 'rank_score', 'row_data'],
    custom_fields=[('user_id', int, 0), ('display_name', str, '')], base_class=ParticipantOutBase,
)


def body_limit(maximum):
    def decorate(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            if len(request.body) > maximum:
                # decorate_view 位于 Ninja 的异常处理之外，提前返回统一错误响应。
                return ExceptionToResponse('general', 'body_too_large', status_code=413).response()
            return view(request, *args, **kwargs)
        return wrapped
    return decorate


def host_tournament(request, tournament_id, *, locked=False):
    queryset = GeneralTournament.objects.select_for_update() if locked else GeneralTournament.objects.all()
    tournament = get_object_or_404(queryset, pk=tournament_id)
    if tournament.host_id != request.user.id:
        raise ExceptionToResponse('general', 'permission', status_code=403)
    return tournament


def readable_tournament(request, tournament_id):
    tournament = get_object_or_404(GeneralTournament, pk=tournament_id)
    if tournament.state != Tournament_TextChoices.State.AWARDED and not (request.user.is_authenticated and request.user.id == tournament.host_id and general_data_available(tournament)):
        raise ExceptionToResponse('general', 'permission', status_code=403)
    return tournament


@router.post('/new', response=TournamentOut)
@decorate_view(login_required_error, admin_csrf_required, ratelimit(key='user', rate='5/h', block=True), body_limit(262144))
def new_general(request: HttpRequest, data: GeneralConfigIn):
    """
    - login_required_error
    - admin_csrf_required
    - ratelimit(key='user', rate='5/h', block=True)
    - body_limit(262144)
    """
    if not has_identity_access(request.user):
        return identity_access_required_response()
    values = data.model_dump()
    validate_general_config(values)
    with transaction.atomic():
        user = UserProfile.objects.select_for_update().get(pk=request.user.id)
        if GeneralTournament.objects.filter(host=user, state=Tournament_TextChoices.State.PENDING).exists():
            raise ExceptionToResponse('general', 'pending_exists', status_code=409)
        verify_general_config_text(values)
        seconds = values['participant_duration']
        values['participant_duration'] = timedelta(seconds=seconds) if seconds is not None else None
        return GeneralTournament.objects.create(host=user, weight=0, **values)


@router.post('/set', response=TournamentOut)
@decorate_view(login_required_error, admin_csrf_required, ratelimit(key='user', rate='30/m', block=True), body_limit(262144))
def set_general(request: HttpRequest, data: GeneralSetIn):
    """
    - login_required_error
    - admin_csrf_required
    - ratelimit(key='user', rate='30/m', block=True)
    - body_limit(262144)
    """
    with transaction.atomic():
        tournament = host_tournament(request, data.tournament_id, locked=True)
        return configure_general(tournament, data.model_dump(exclude={'tournament_id'}))


@router.post('/columns', response=TournamentOut)
@decorate_view(login_required_error, admin_csrf_required, ratelimit(key='user', rate='30/m', block=True), body_limit(16384))
def set_columns(request: HttpRequest, data: GeneralColumnsIn):
    """
    - login_required_error
    - admin_csrf_required
    - ratelimit(key='user', rate='30/m', block=True)
    - body_limit(16384)
    """
    with transaction.atomic():
        tournament = host_tournament(request, data.tournament_id, locked=True)
        return configure_general_columns(tournament, data.row_type)


@router.post('/participant', response=TournamentParticipantOut)
@decorate_view(login_required_error, ratelimit(key='user', rate='30/m', block=True))
@resource_scope()
def create_participant(request: HttpRequest, data: GeneralIdIn):
    """
    - login_required_error
    - ratelimit(key='user', rate='30/m', block=True)
    - resource_scope()
    """
    if not has_identity_access(request.user):
        return identity_access_required_response()
    retain_tournament_admission([data.tournament_id], user_id=request.user.id)
    with transaction.atomic():
        tournament = get_object_or_404(GeneralTournament.objects.select_for_update(), pk=data.tournament_id)
        return register_general_participant(tournament, request.user)


@router.post('/participant/identifier', response=TournamentParticipantOut)
@decorate_view(login_required_error, ratelimit(key='user', rate='30/m', block=True))
@resource_scope()
def register_identifier(request: HttpRequest, data: GeneralIdentifierIn):
    """
    - login_required_error
    - ratelimit(key='user', rate='30/m', block=True)
    - resource_scope()
    """
    retain_tournament_admission([data.tournament_id], user_id=request.user.id)
    with transaction.atomic():
        tournament = get_object_or_404(GeneralTournament.objects.select_for_update(), pk=data.tournament_id)
        participant = get_object_or_404(GeneralParticipant, tournament=tournament, user=request.user)
        return register_general_identifier(tournament, participant, data.identifier)


@router.post('/participant/supplement', response=TournamentParticipantOut)
@decorate_view(login_required_error, admin_csrf_required, ratelimit(key='user', rate='30/m', block=True))
@resource_scope()
def supplement_participant(request: HttpRequest, data: GeneralSupplementIn):
    """
    - login_required_error
    - admin_csrf_required
    - ratelimit(key='user', rate='30/m', block=True)
    - resource_scope()
    """
    host_tournament(request, data.tournament_id)
    if data.user_id is not None:
        get_object_or_404(UserProfile, pk=data.user_id)
    retain_tournament_admission([data.tournament_id], user_id=data.user_id)
    with transaction.atomic():
        tournament = host_tournament(request, data.tournament_id, locked=True)
        return supplement_general_participant(tournament, data.model_dump(exclude={'tournament_id'}))


@router.delete('/participant/{participant_id}', response={204: None})
@decorate_view(login_required_error, admin_csrf_required, ratelimit(key='user', rate='30/m', block=True))
def delete_participant(request: HttpRequest, participant_id: int):
    """
    - login_required_error
    - admin_csrf_required
    - ratelimit(key='user', rate='30/m', block=True)
    """
    participant = get_object_or_404(GeneralParticipant, pk=participant_id)
    host_tournament(request, participant.tournament_id)
    with tournament_admission(participant.tournament_id, user_id=participant.user_id, exclusive=True), transaction.atomic():
        tournament = host_tournament(request, participant.tournament_id, locked=True)
        ensure_general_editable(tournament)
        if tournament.state != Tournament_TextChoices.State.NORMAL:
            raise ExceptionToResponse('general', 'not_normal', status_code=403)
        participant = get_object_or_404(GeneralParticipant, pk=participant_id)
        if participant.user_id is not None and participant.videos.exists():
            raise ExceptionToResponse('participant', 'has_videos', status_code=403)
        participant.delete()
    return 204, None


@router.get('/results', response=list[GeneralResultOut])
@decorate_view(ratelimit(key='ip', rate='30/m', block=True))
def get_results(request: HttpRequest, tournament_id: int):
    """- ratelimit(key='ip', rate='30/m', block=True)"""
    tournament = readable_tournament(request, tournament_id)
    return GeneralParticipant.objects.filter(tournament=tournament)


@router.post('/results', response=GeneralResultOut)
@decorate_view(login_required_error, admin_csrf_required, ratelimit(key='user', rate='30/m', block=True), body_limit(16384))
def set_result(request: HttpRequest, data: GeneralResultIn):
    """
    - login_required_error
    - admin_csrf_required
    - ratelimit(key='user', rate='30/m', block=True)
    - body_limit(16384)
    """
    identity = participant_identity(data.user_id, data.display_name)
    with transaction.atomic():
        tournament = host_tournament(request, data.tournament_id, locked=True)
        participant = get_object_or_404(GeneralParticipant, tournament=tournament, **identity)
        return save_general_result(tournament, participant, data.model_dump())


@router.post('/award', response={202: DBTaskOut})
@decorate_view(login_required_error, admin_csrf_required, ratelimit(key='user', rate='30/m', block=True))
def award(request: HttpRequest, data: GeneralIdIn):
    """
    - login_required_error
    - admin_csrf_required
    - ratelimit(key='user', rate='30/m', block=True)
    """
    with transaction.atomic():
        tournament = host_tournament(request, data.tournament_id, locked=True)
        validate_general_award(tournament)
        tournament.task = task_general_award.enqueue(tournament.id).db_result
        tournament.save(update_fields=['task'])
        return 202, tournament.task


@router.get('/task', response=DBTaskOut | None)
@decorate_view(login_required_error, ratelimit(key='user', rate='60/m', block=True))
def get_task(request: HttpRequest, tournament_id: int):
    """
    - login_required_error
    - ratelimit(key='user', rate='60/m', block=True)
    """
    return host_tournament(request, tournament_id).task
