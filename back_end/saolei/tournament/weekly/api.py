
from datetime import timedelta

from django.db import transaction
from django.http import HttpRequest, HttpResponse, HttpResponseBadRequest, HttpResponseForbidden
from django.shortcuts import get_object_or_404
from django.utils import timezone
from ninja import Form, Router, Schema
from ninja.decorators import decorate_view
from ninja.orm import create_schema

from config.text_choices import Tournament_TextChoices
from config.tournaments import TournamentWeights
from tournament.events import tournament_state_changed
from tournament.models import WeeklyParticipant, WeeklyTournament
from tournament.schema import ParticipantOutBase
from tournament.services import participant_registration_transaction, validate_tournament_cancellation
from tournament.tasks import enqueue_cancelled_tournament_reveal
from tournament.utils import get_next_week_window, TOURNAMENT_FINISH_DELAY
from userprofile.decorators import admin_csrf_required, login_required_error, staff_required
from userprofile.utils import has_identity_access
from utils.response import HttpResponseConflict, identity_access_required_response
from utils.schema import IdIn
from videomanager.models import VideoModel
from .tasks import task_weekly_finish

router = Router()


class NewWeeklyTournamentIn(Schema):
    tournament_format: Tournament_TextChoices.WeeklyFormat = Tournament_TextChoices.WeeklyFormat.CLASSIC


class WeeklySetIn(IdIn):
    state: str


WeeklyInfoOut = create_schema(
    WeeklyTournament,
    fields=['id', 'year', 'week', 'start_time', 'end_time', 'state', 'tournament_format'],
)


WeeklyScoreOut = create_schema(
    WeeklyParticipant,
    fields=['id', 'start_time', 'end_time', 'rank', 'rank_score', 'classic_et', 'classic_it', 'classic_score'],
    custom_fields=[('user_id', int, 0)],
    base_class=ParticipantOutBase,
)


class NewWeeklyTournamentOut(Schema):
    data: WeeklyInfoOut


@router.post('/new', response=NewWeeklyTournamentOut)
@decorate_view(staff_required)
def new_weekly_tournament(request: HttpRequest, data: NewWeeklyTournamentIn = Form(...)):  # noqa: B008
    """- staff_required"""
    year, week, start_time, end_time = get_next_week_window()
    if WeeklyTournament.objects.filter(year=year, week=week).exists():
        return HttpResponseConflict()

    tournament = WeeklyTournament.objects.create(
        year=year,
        week=week,
        start_time=start_time,
        end_time=end_time,
        state=Tournament_TextChoices.State.PENDING,
        subclass=Tournament_TextChoices.Subclass.WEEKLY,
        host=request.user,
        weight=TournamentWeights.WEEKLY,
        tournament_format=data.tournament_format,
    )
    update_fields = tournament.validate()
    if update_fields:
        tournament.save(update_fields=update_fields)
    task_weekly_finish.using(run_after=end_time + TOURNAMENT_FINISH_DELAY).enqueue(tournament.id)
    return {
        'data': tournament,
    }


@router.post('/set')
@decorate_view(login_required_error, admin_csrf_required)
def set_weekly_tournament(request: HttpRequest, data: WeeklySetIn = Form(...)):  # noqa: B008
    """
    - login_required_error
    - admin_csrf_required
    """
    tournament = get_object_or_404(WeeklyTournament, id=data.id)
    if not request.user.is_staff and tournament.host != request.user:
        return HttpResponseForbidden()
    if data.state not in Tournament_TextChoices.State.values:
        return HttpResponseBadRequest()
    if data.state == Tournament_TextChoices.State.CANCELLED:
        with transaction.atomic():
            tournament = get_object_or_404(WeeklyTournament.objects.select_for_update(), id=data.id)
            if not request.user.is_staff and tournament.host_id != request.user.id:
                return HttpResponseForbidden()
            validate_tournament_cancellation(tournament)
            tournament.state = Tournament_TextChoices.State.CANCELLED
            tournament.save(update_fields=['state'])
            tournament_state_changed.send_robust(sender=type(tournament), tournament_id=tournament.id, state=tournament.state)
            enqueue_cancelled_tournament_reveal(tournament.id)
        return HttpResponse()

    previous_state = tournament.state
    if data.state == Tournament_TextChoices.State.NORMAL:
        if not tournament.can_validate():
            return HttpResponseBadRequest()
        update_fields = tournament.validate()
    else:
        tournament.state = data.state
        update_fields = ['state']

    if update_fields:
        tournament.save(update_fields=update_fields)
        if tournament.state != previous_state:
            tournament_state_changed.send_robust(sender=type(tournament), tournament_id=tournament.id, state=tournament.state)
    return HttpResponse()


@router.get('/results', response=list[WeeklyScoreOut])
def get_results(request: HttpRequest, tournament_id: int):
    tournament = get_object_or_404(WeeklyTournament, tournament_ptr_id=tournament_id)
    if tournament.state != Tournament_TextChoices.State.AWARDED:
        return HttpResponseForbidden()
    return WeeklyParticipant.objects.filter(tournament=tournament)


WeeklyRegisterOut = create_schema(
    WeeklyParticipant,
    fields=['id', 'token', 'start_time', 'end_time', 'rank', 'rank_score'],
    custom_fields=[
        ('user_id', int, 0),
        ('tournament_id', int, 0),
        ('has_videos', bool, False),
    ],
    base_class=ParticipantOutBase,
)


@router.post('/participant', response=WeeklyRegisterOut)
@decorate_view(login_required_error)
def create_weekly_participant(request: HttpRequest, data: IdIn = Form(...)):  # noqa: B008
    user = request.user
    if not has_identity_access(user):
        return identity_access_required_response()
    tournament = get_object_or_404(WeeklyTournament, id=data.id)
    with participant_registration_transaction(tournament) as tournament:
        if not tournament.is_ongoing():
            return HttpResponseForbidden()
        now = timezone.now()
        participant, _ = WeeklyParticipant.objects.get_or_create(
            tournament=tournament, user=user,
            defaults={'start_time': now, 'end_time': min(now + timedelta(hours=2), tournament.end_time)},
        )
        participant.has_videos = VideoModel.objects.filter(tournaments=tournament, player=user).exists()
        return participant
