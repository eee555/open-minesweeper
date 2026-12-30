from datetime import timedelta
import json
import logging

from django.db import transaction
from django.tasks import TaskResultStatus
from django.utils import timezone

from config.text_choices import Tournament_TextChoices
from identifier.models import Identifier
from identifier.services import bind_identifier
from identifier.utils import verify_identifier
from msuser.models import UserMS
from tournament.cache import TournamentCache
from tournament.events import tournament_awarded
from tournament.locks import tournament_admission
from tournament.models import GeneralParticipant, GeneralTournament, TournamentUser
from tournament.services import ensure_tournament_users, reveal_videos_for_tournament
from utils.exceptions import ExceptionToResponse
from .utils import general_points, invalid, participant_identity, SCORE_FIELDS, validate_columns, validate_localized, validate_result, verify_general_text

logger = logging.getLogger('tournament')
AWARD_TASK_PATH = 'tournament.general.tasks.task_general_award'


def ensure_general_editable(tournament):
    if tournament.state not in {Tournament_TextChoices.State.PENDING, Tournament_TextChoices.State.NORMAL}:
        raise ExceptionToResponse('general', 'frozen', status_code=409)
    if tournament.task_id and tournament.task.status in {TaskResultStatus.READY, TaskResultStatus.RUNNING}:
        raise ExceptionToResponse('general', 'task_running', status_code=409)


def general_data_available(tournament):
    return tournament.state == Tournament_TextChoices.State.NORMAL and (tournament.live_update or timezone.now() >= tournament.end_time)


def validate_general_config(data):
    validate_localized(data['name'], 100)
    validate_localized(data['description'], 10000)
    if data['start_time'] >= data['end_time']:
        raise invalid('invalid_time')
    duration = data['participant_duration']
    if (data['registration_mode'] == 'fixed' and duration is not None) or (data['registration_mode'] == 'window' and (duration is None or duration <= 0)):
        raise invalid('invalid_duration')


def verify_general_config_text(data, previous=None):
    existing = set()
    if previous is not None:
        existing.update(previous.name.values())
        existing.update(previous.description.values())
        existing.update(column['label'] for column in previous.row_type)
    pending = {}
    for field in ('name', 'description'):
        translations = {language: text for language, text in data[field].items() if text.strip() and text not in existing}
        if translations:
            pending[field] = translations
    if pending:
        verify_general_text(json.dumps(pending, ensure_ascii=False, separators=(',', ':')))


def configure_general(tournament, data):
    validate_general_config(data)
    ensure_general_editable(tournament)
    values = {**data, 'participant_duration': timedelta(seconds=data['participant_duration']) if data['participant_duration'] is not None else None}
    if tournament.state != Tournament_TextChoices.State.PENDING:
        for fields, category in (
            (('name', 'description'), 'text_frozen'),
            (('start_time', 'end_time', 'registration_mode', 'participant_duration'), 'schedule_frozen'),
            (('live_update',), 'access_frozen'),
            (('allow_arbiter',), 'arbiter_frozen'),
        ):
            if any(getattr(tournament, field) != values[field] for field in fields):
                raise ExceptionToResponse('general', category, status_code=409)
    verify_general_config_text(data, previous=tournament)
    for field, value in values.items():
        setattr(tournament, field, value)
    tournament.save(update_fields=list(values))
    return tournament


def configure_general_columns(tournament, row_type):
    validate_columns(row_type)
    ensure_general_editable(tournament)
    existing = set(tournament.name.values()) | set(tournament.description.values()) | {column['label'] for column in tournament.row_type}
    labels = list(dict.fromkeys(column['label'] for column in row_type))
    if any(label not in existing for label in labels):
        verify_general_text(json.dumps({'labels': labels}, ensure_ascii=False, separators=(',', ':')))
    tournament.row_type = row_type
    tournament.save(update_fields=['row_type'])
    return tournament


def register_general_participant(tournament, user):
    ensure_general_editable(tournament)
    now = timezone.now()
    if tournament.state != Tournament_TextChoices.State.NORMAL or now >= tournament.end_time or (tournament.registration_mode == 'window' and now < tournament.start_time):
        raise ExceptionToResponse('general', 'registration_closed', status_code=403)
    defaults = {'start_time': tournament.start_time, 'end_time': tournament.end_time, 'token': tournament._token}
    if tournament.registration_mode == 'window':
        defaults = {'start_time': now, 'end_time': min(now + tournament.participant_duration, tournament.end_time)}
    return GeneralParticipant.objects.get_or_create(tournament=tournament, user=user, defaults=defaults)[0]


def supplement_general_participant(tournament, data):
    ensure_general_editable(tournament)
    if tournament.state != Tournament_TextChoices.State.NORMAL or timezone.now() < tournament.end_time:
        raise ExceptionToResponse('general', 'supplement_closed', status_code=403)
    if not tournament.start_time <= data['start_time'] < data['end_time'] <= tournament.end_time:
        raise invalid('invalid_time')
    identity = participant_identity(data['user_id'], data.get('display_name', ''))
    defaults = {field: data[field] for field in ('start_time', 'end_time', 'token')}
    if data['user_id'] is None:
        # callable defaults 仅在新建时审查，重复补建直接返回原记录。
        defaults['display_name'] = lambda: verify_general_text(identity['display_name'])
    return GeneralParticipant.objects.get_or_create(tournament=tournament, **identity, defaults=defaults)[0]


def register_general_identifier(tournament, participant, identifier_text):
    ensure_general_editable(tournament)
    if not tournament.allow_arbiter:
        raise ExceptionToResponse('general', 'arbiter_disabled', status_code=403)
    now = timezone.now()
    if tournament.state != Tournament_TextChoices.State.NORMAL or not participant.start_time <= now < participant.end_time:
        raise ExceptionToResponse('general', 'registration_closed', status_code=403)
    if participant.arbiter_identifier_id:
        raise ExceptionToResponse('participant', 'registered', status_code=409)
    if not identifier_text.endswith(participant.token):
        raise ExceptionToResponse('identifier', 'suffix', status_code=422)
    if not verify_identifier(identifier_text):
        raise ExceptionToResponse('identifier', 'invalid', status_code=422)
    identifier = Identifier.objects.select_for_update().get(identifier=identifier_text)
    user = participant.user
    if identifier.userms_id and identifier.userms_id != user.userms_id:
        raise ExceptionToResponse('identifier', 'collision', status_code=409)
    if not identifier.safe:
        raise ExceptionToResponse('identifier', 'invalid', status_code=422)
    if user.userms_id is None:
        user.userms = UserMS.objects.create()
        user.save(update_fields=['userms'])
    participant.arbiter_identifier = identifier
    participant.save(update_fields=['arbiter_identifier'])
    if not identifier.userms_id:
        bind_identifier(identifier, user.userms)
    return participant


def save_general_result(tournament, participant, data):
    ensure_general_editable(tournament)
    if tournament.state != Tournament_TextChoices.State.NORMAL:
        raise ExceptionToResponse('general', 'not_normal', status_code=409)
    validate_result(tournament.row_type, data['rank'], data['rank_score'], data['row_data'])
    for field in ('rank', 'rank_score', 'row_data'):
        setattr(participant, field, data[field])
    participant.save(update_fields=['rank', 'rank_score', 'row_data'])
    return participant


def validate_general_award(tournament):
    ensure_general_editable(tournament)
    if tournament.state != Tournament_TextChoices.State.NORMAL or timezone.now() < tournament.end_time:
        raise ExceptionToResponse('general', 'not_finished', status_code=409)
    for participant in GeneralParticipant.objects.filter(tournament=tournament):
        if participant.rank is not None:
            validate_result(tournament.row_type, participant.rank, participant.rank_score, participant.row_data)
        elif participant.rank_score:
            raise invalid('invalid_score')


def apply_general_points(tournament, *, old_weight, new_weight):
    participants = list(GeneralParticipant.objects.filter(tournament=tournament))
    total = sum(participant.rank_score for participant in participants)
    ensure_tournament_users(tournament)
    users = TournamentUser.objects.select_for_update().in_bulk([participant.user_id for participant in participants if participant.user_id is not None])
    for participant in participants:
        if participant.user_id is None:
            continue
        delta = general_points(new_weight, participant.rank_score, total) - general_points(old_weight, participant.rank_score, total)
        users[participant.user_id].add_score(delta, tournament.end_time, category='general')
    TournamentUser.objects.bulk_update(list(users.values()), SCORE_FIELDS)
    logger.info('General#%s 积分更新 old_weight=%s new_weight=%s participants=%s', tournament.id, old_weight, new_weight, len(participants))


def refresh_general_point_cache(tournament):
    users = list(TournamentUser.objects.filter(user_id__in=tournament.participants.values('user_id')))
    TournamentCache().update_tournament_users(users, fields=SCORE_FIELDS)


def finish_general(tournament_id, task_id):
    with tournament_admission(tournament_id, exclusive=True), transaction.atomic():
        tournament = GeneralTournament.objects.select_for_update().get(pk=tournament_id)
        if str(tournament.task_id) != str(task_id):
            raise ExceptionToResponse('general', 'task_replaced', status_code=409)
        if tournament.state != Tournament_TextChoices.State.AWARDED:
            # 当前任务处于 RUNNING；只在 API 申请时检查任务冲突，执行时检查业务状态。
            if tournament.state != Tournament_TextChoices.State.NORMAL or timezone.now() < tournament.end_time:
                raise ExceptionToResponse('general', 'not_finished', status_code=409)
            apply_general_points(tournament, old_weight=0, new_weight=tournament.weight)
            tournament.state = Tournament_TextChoices.State.AWARDED
            tournament.save(update_fields=['state'])
            tournament_awarded.send_robust(sender=GeneralTournament, tournament_id=tournament.id)
    # 核心事务已提交。失败可仅重跑幂等收尾，不会再次全量发分。
    TournamentCache().update_tournament(tournament)
    refresh_general_point_cache(tournament)
    return {'revealed_videos': reveal_videos_for_tournament(tournament)}


def reweight_general(tournament_id, weight):
    if type(weight) is not int or not 0 <= weight <= 4294967295:
        raise invalid('invalid_weight')
    with transaction.atomic():
        tournament = GeneralTournament.objects.select_for_update().get(pk=tournament_id)
        if tournament.state != Tournament_TextChoices.State.AWARDED:
            raise ExceptionToResponse('general', 'not_awarded', status_code=409)
        old_weight = tournament.weight
        apply_general_points(tournament, old_weight=old_weight, new_weight=weight)
        tournament.weight = weight
        tournament.save(update_fields=['weight'])
    refresh_general_point_cache(tournament)
    return {'weight': weight}


def restart_general_task(db_task, args, kwargs):
    if db_task.task_path != AWARD_TASK_PATH:
        return None
    tournament = GeneralTournament.objects.select_for_update().filter(task_id=db_task.id).first()
    if tournament is None or tournament.state != Tournament_TextChoices.State.AWARDED:
        raise ExceptionToResponse('general', 'award_confirmation_required', status_code=409)
    replacement = db_task.task.enqueue(*args, **kwargs).db_result
    tournament.task = replacement
    tournament.save(update_fields=['task'])
    return replacement
