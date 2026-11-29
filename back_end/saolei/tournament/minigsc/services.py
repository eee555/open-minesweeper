from collections import defaultdict
import logging

from django.db import transaction
from django.db.models import F, Window
from django.db.models.functions import RowNumber
from django.utils import timezone
from django_tasks_db.models import DBTaskResult

from config.text_choices import MS_TextChoices, Tournament_TextChoices
from config.tournaments import MiniGSC_Defaults
from identifier.models import Identifier
from identifier.services import bind_identifier
from identifier.utils import verify_identifier
from msuser.models import UserMS
from speedranking.pb.utils import encode_score
from tournament.cache import TournamentCache
from tournament.minigsc.utils import minigsc_encode_best
from tournament.models import MiniGSCParticipant, MiniGSCTournament, TournamentUser
from tournament.services import refresh_tournament_ranks, with_participant_video_status
from tournament.utils import MAX_TOURNAMENT_BEST, TOURNAMENT_FINISH_DELAY
from userprofile.models import UserProfile
from utils.exceptions import ExceptionToResponse
from utils.parser import MSVideoParser
from utils.ranking_lock import ranking_access
from videomanager.models import VideoModel
from videomanager.services import find_identical_video, set_import_upload_time
from videomanager.utils import calculate_original_hash

MINIGSC_SCORE_FIELDS = [
    'bt1st', 'bt10th', 'bt10sum', 'bt_videos',
    'it1st', 'it5th', 'it5sum', 'it_videos',
    'et1st', 'et3th', 'et3sum', 'et_videos',
]

logger = logging.getLogger('tournament')
tournament_cache = TournamentCache()
MINIGSC_FINISH_TASK_PATH = 'tournament.minigsc.tasks.task_minigsc_finish'

MINIGSC_LEVEL_RULES = {
    MS_TextChoices.Level.BEGINNER: {
        'first': 'bt1st',
        'edge': 'bt10th',
        'total': 'bt10sum',
        'videos': 'bt_videos',
        'default': MiniGSC_Defaults.BT,
        'bv_min': MiniGSC_Defaults.B_BV_MIN,
        'count': 10,
    },
    MS_TextChoices.Level.INTERMEDIATE: {
        'first': 'it1st',
        'edge': 'it5th',
        'total': 'it5sum',
        'videos': 'it_videos',
        'default': MiniGSC_Defaults.IT,
        'bv_min': MiniGSC_Defaults.I_BV_MIN,
        'count': 5,
    },
    MS_TextChoices.Level.EXPERT: {
        'first': 'et1st',
        'edge': 'et3th',
        'total': 'et3sum',
        'videos': 'et_videos',
        'default': MiniGSC_Defaults.ET,
        'bv_min': MiniGSC_Defaults.E_BV_MIN,
        'count': 3,
    },
}


def restart_minigsc_task(db_task: DBTaskResult, args: list, kwargs: dict):
    if db_task.task_path != MINIGSC_FINISH_TASK_PATH:
        return None

    minigsc_order = kwargs.get('minigsc_order', args[0] if args else None)
    if minigsc_order is None:
        raise ExceptionToResponse('task_restart', 'invalid_args', status_code=400)

    current_reference = (
        MiniGSCTournament.objects
        .select_for_update()
        .filter(order=minigsc_order, task_id=db_task.id)
        .first()
    )
    if current_reference is None:
        raise ExceptionToResponse('task_restart', 'stale_reference', status_code=409)

    run_after = max(db_task.run_after, current_reference.end_time + TOURNAMENT_FINISH_DELAY)
    new_db_task = db_task.task.using(run_after=run_after).enqueue(*args, **kwargs).db_result
    updated_count = (
        MiniGSCTournament.objects
        .filter(order=minigsc_order, task_id=db_task.id)
        .update(task_id=new_db_task.id)
    )
    if not updated_count:
        raise ExceptionToResponse('task_restart', 'stale_reference', status_code=409)
    return new_db_task


def _apply_minigsc_scores(participant: MiniGSCParticipant, records_by_level):
    for level, rule in MINIGSC_LEVEL_RULES.items():
        count = rule['count']
        default = rule['default']
        records = sorted(records_by_level.get(level, []), key=lambda item: item[1])[:count]
        records += [(0, default)] * (count - len(records))
        times = [record[1] for record in records]

        setattr(participant, rule['first'], times[0] if times else default)
        setattr(participant, rule['edge'], times[count - 1] if len(times) >= count else default)
        setattr(participant, rule['total'], sum(times) + (count - len(times)) * default)
        setattr(participant, rule['videos'], records)


def refresh_minigsc_scores(tournament: MiniGSCTournament, *, batch_size=1000):
    """批量刷新小金羊杯参赛者成绩，按 10B+5I+3E 取有效录像。"""
    logger.info(f'MiniGSC#{tournament.order} 成绩刷新开始，比赛#{tournament.id}')
    participants = list(MiniGSCParticipant.objects.filter(tournament=tournament, manual_scores=False))
    if not participants:
        logger.info(f'MiniGSC#{tournament.order} 成绩刷新跳过，没有参赛者')
        return 0
    logger.info(f'MiniGSC#{tournament.order} 成绩刷新参赛者读取完成，数量 {len(participants)}')

    participants_by_user_id = {
        participant.user_id: participant
        for participant in participants
        if participant.user_id is not None
    }
    records_by_user_id = defaultdict(lambda: defaultdict(list))

    for level, rule in MINIGSC_LEVEL_RULES.items():
        matched_video_count = 0
        ranked_videos = (
            tournament.videos
            .filter(state=MS_TextChoices.State.OFFICIAL, level=level, mode=MS_TextChoices.Mode.STD, bv__gte=rule['bv_min'], timems__lt=rule['default'])
            .annotate(
                minigsc_row_number=Window(
                    expression=RowNumber(),
                    partition_by=[F('player_id')],
                    order_by=[F('timems').asc()],
                ),
            )
            .filter(minigsc_row_number__lte=rule['count'])
            .values_list('player_id', 'id', 'timems')
        )

        for player_id, video_id, timems in ranked_videos.iterator(chunk_size=batch_size):
            if player_id not in participants_by_user_id:
                continue
            records_by_user_id[player_id][level].append((video_id, timems))
            matched_video_count += 1
        logger.info(
            f'MiniGSC#{tournament.order} {level} 成绩录像读取完成，'
            f'匹配录像 {matched_video_count} 条',
        )

    for participant in participants:
        _apply_minigsc_scores(participant, records_by_user_id.get(participant.user_id, {}))

    MiniGSCParticipant.objects.bulk_update(participants, MINIGSC_SCORE_FIELDS, batch_size=batch_size)

    logger.info(f'MiniGSC#{tournament.order} 成绩刷新完成，更新参赛者 {len(participants)} 个')
    return len(participants)


def refresh_minigsc_scores_and_ranks(tournament: MiniGSCTournament):
    logger.info(f'MiniGSC#{tournament.order} 成绩与排名刷新开始，比赛#{tournament.id}')
    score_changed = refresh_minigsc_scores(tournament)
    rank_changed = refresh_tournament_ranks(tournament)
    result = {
        'score_changed': score_changed,
        'rank_changed': rank_changed,
    }
    logger.info(f'MiniGSC#{tournament.order} 成绩与排名刷新完成，结果 {result}')
    return result


def update_minigsc_best(tournament_user: TournamentUser, tournament: MiniGSCTournament, participant: MiniGSCParticipant):
    if participant.user_id is None or tournament.state != Tournament_TextChoices.State.AWARDED:
        return False

    new_best = minigsc_encode_best(participant.t18, tournament.order)
    if tournament_user.minigsc_best <= new_best:
        return False

    tournament_user.minigsc_best = new_best
    return True


def get_minigsc_scores(tournament: MiniGSCTournament):
    return with_participant_video_status(MiniGSCParticipant.objects.filter(tournament=tournament).select_related('arbiter_identifier'))


def _new_history_participant(tournament, **kwargs):
    participant = MiniGSCParticipant(tournament=tournament, token=tournament._token, start_time=tournament.start_time or tournament.end_time, end_time=tournament.end_time, **kwargs)
    participant.save()  # noqa: DJM100
    return participant


@ranking_access(operation='tournament.minigsc.history.prepare')
@transaction.atomic
def prepare_minigsc_history_videos(tournament: MiniGSCTournament, user: UserProfile):
    participant = get_minigsc_scores(tournament).filter(user=user).first()
    if participant is not None:
        if participant.manual_scores:
            raise ExceptionToResponse('participant', 'not_video_source', status_code=409)
        return participant
    if not user.userms_id:
        user.userms = UserMS.objects.create()
        user.save(update_fields=['userms'])
    return _new_history_participant(tournament, user=user)


@ranking_access(operation='tournament.minigsc.history.bind')
@transaction.atomic
def bind_minigsc_history_identifier(participant: MiniGSCParticipant, identifier_text: str):
    user = participant.user
    if not user.userms_id:
        user.userms = UserMS.objects.create()
        user.save(update_fields=['userms'])
    identifier, _ = Identifier.objects.select_for_update().get_or_create(identifier=identifier_text, defaults={'safe': True})
    if identifier.userms_id is not None and identifier.userms_id != user.userms_id:
        return {'identifier': identifier.identifier, 'bound': False}
    if not identifier.safe:
        raise ExceptionToResponse('identifier', 'invalid', status_code=400)
    bind_identifier(identifier, user.userms)
    return {'identifier': identifier.identifier, 'bound': True}


@ranking_access(operation='tournament.minigsc.history.upload')
@transaction.atomic
def upload_minigsc_history_video(participant: MiniGSCParticipant, file, upload_time):
    if timezone.is_naive(upload_time):
        raise ExceptionToResponse('upload_time', 'timezone_required', status_code=422)
    try:
        encode_score(0, upload_time)
    except (ValueError, OverflowError) as error:
        raise ExceptionToResponse('upload_time', 'invalid', status_code=422) from error

    user = participant.user
    original_hash = calculate_original_hash(file)
    video = find_identical_video(original_hash)
    if video is not None:
        if video.player_id != user.pk:
            raise ExceptionToResponse('file', 'collision', status_code=409)
        set_import_upload_time(video, upload_time)
    else:
        parser = MSVideoParser(file)
        if not user.userms_id:
            user.userms = UserMS.objects.create()
            user.save(update_fields=['userms'])
        if not verify_identifier(parser.identifier):
            raise ExceptionToResponse('identifier', 'verify', status_code=400)
        if not Identifier.verify(parser.identifier, user.userms) and parser.state == MS_TextChoices.State.OFFICIAL:
            parser.state = MS_TextChoices.State.IDENTIFIER
        video = VideoModel.create_from_parser(parser, user, original_hash=original_hash, upload_time=upload_time)
        set_import_upload_time(video, upload_time, created=True)
        video.save(update_fields=['ongoing_tournament'])
        video.update_redis()
    participant.tournament.videos.add(video)
    return video


@transaction.atomic
def import_minigsc_history_scores(tournament: MiniGSCTournament, rows, *, anonymous=False):
    identity_field = 'arbiter_identifier' if anonymous else 'user_id'
    identities = [getattr(row, identity_field) for row in rows]
    if len(set(identities)) != len(identities):
        raise ExceptionToResponse('participant', 'duplicate', status_code=409)
    if anonymous:
        if MiniGSCParticipant.objects.filter(tournament=tournament, user_id__isnull=True, arbiter_identifier__identifier__in=identities).exists():
            raise ExceptionToResponse('participant', 'registered', status_code=409)
        identifiers = Identifier.objects.in_bulk(identities, field_name='identifier')
        for text in identities:
            if text not in identifiers:
                identifiers[text] = Identifier.objects.create(identifier=text, safe=True)
    else:
        users = UserProfile.objects.in_bulk(identities)
        if len(users) != len(identities):
            raise ExceptionToResponse('user', 'not_found', status_code=404)
        if MiniGSCParticipant.objects.filter(tournament=tournament, user_id__in=identities).exists():
            raise ExceptionToResponse('participant', 'registered', status_code=409)
    for row in rows:
        fields = row.model_dump(include=set(MINIGSC_SCORE_FIELDS), exclude_none=True)
        for rule in MINIGSC_LEVEL_RULES.values():
            video_field = rule['videos']
            if video_field in fields:
                records = sorted(fields[video_field], key=lambda item: item[1])
                times = [record[1] for record in records]
                fields[rule['first']] = times[0]
                fields[rule['edge']] = times[-1]
                fields[rule['total']] = sum(times)
            else:
                count = rule['count']
                default = rule['default']
                fields[video_field] = [
                    (0, fields.get(rule['first'], default)),
                    *[(0, default)] * (count - 2),
                    (0, fields.get(rule['edge'], default)),
                ]
        if anonymous:
            fields['arbiter_identifier'] = identifiers[row.arbiter_identifier]
        else:
            fields['user'] = users[row.user_id]
        _new_history_participant(tournament, manual_scores=True, **fields)
    return len(rows)


def calculate_minigsc_best_score(user_id: int):
    best_participant = (
        MiniGSCParticipant.objects
        .filter(user_id=user_id, tournament__state=Tournament_TextChoices.State.AWARDED)
        .select_related('tournament__minigsctournament')
        .order_by('t18', 'tournament__minigsctournament__order')
        .first()
    )
    if best_participant is None:
        return MAX_TOURNAMENT_BEST
    return minigsc_encode_best(best_participant.t18, best_participant.tournament.minigsctournament.order)


def refresh_minigsc_best_scores(tournament: MiniGSCTournament, *, batch_size=1000, rebuild=False):
    """默认只更新更好的纪录；rebuild=True 时重新查询历史最佳，允许纪录回退。"""
    logger.info(f'MiniGSC#{tournament.order} 个人纪录刷新 开始 类型{tournament.subclass}')
    logger.info(f'MiniGSC#{tournament.order} 个人纪录刷新 获取选手列表')
    participants = list(
        MiniGSCParticipant.objects
        .filter(tournament_id=tournament.id, user_id__isnull=False)
        .select_related('user__tournamentuser'),
    )
    logger.info(f'MiniGSC#{tournament.order} 个人纪录刷新 人数 {len(participants)}')
    if not participants:
        logger.info(f'MiniGSC#{tournament.order} 个人纪录刷新 结束')
        return 0

    tournament_users = []
    updated_count = 0
    for participant in participants:
        tournament_user = participant.user.tournamentuser
        if rebuild:
            best = calculate_minigsc_best_score(participant.user_id)
            updated_count += tournament_user.minigsc_best != best
            tournament_user.minigsc_best = best
        else:
            updated_count += update_minigsc_best(tournament_user, tournament, participant)
        tournament_users.append(tournament_user)

    TournamentUser.objects.bulk_update(tournament_users, ['minigsc_best'], batch_size=batch_size)
    tournament_cache.update_tournament_users(tournament_users, fields=['minigsc_best'])
    logger.info(f'MiniGSC#{tournament.order} 个人纪录刷新 完成 人数{updated_count}')
    return updated_count
