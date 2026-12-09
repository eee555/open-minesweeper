from django.db import transaction
from django.db.models import F, Q, Subquery, Sum, Window
from django.db.models.functions import DenseRank
from django.utils import timezone

from config.text_choices import Tournament_TextChoices
from tournament.models import WeeklyParticipant, WeeklyTournament
from tournament.weekly.utils import WEEKLY_CLASSIC_DEFAULT_SCORE
from userprofile.models import UserProfile
from .definitions import get_definition
from .models import MedalGrant
from .services import write_stage
from .utils import WEEKLY_ANNUAL_BEST, WEEKLY_ANNUAL_CLOSE, WEEKLY_ANNUAL_CODES, WEEKLY_ANNUAL_TOTAL, WEEKLY_ANNUAL_YEAR


def annual_tournaments():
    return WeeklyTournament.objects.filter(
        year=WEEKLY_ANNUAL_YEAR, tournament_format=Tournament_TextChoices.WeeklyFormat.CLASSIC,
    )


@transaction.atomic
def refresh_weekly_annual_medals():
    if timezone.now() < WEEKLY_ANNUAL_CLOSE:
        return

    # 同一赛季的任务共用赛事行锁，重试或并行触发时按顺序对账。
    tournaments = list(annual_tournaments().select_for_update().order_by('pk').values_list('pk', 'state'))
    states = Tournament_TextChoices.State
    if any(state not in (states.AWARDED, states.CANCELLED) for _, state in tournaments):
        return
    awarded = [tournament_id for tournament_id, state in tournaments if state == states.AWARDED]
    participants = WeeklyParticipant.objects.filter(tournament_id__in=awarded, user_id__isnull=False)
    # 周赛先标记已颁奖，再异步发积分。round(weight / rank) 在 rank >= 2 * weight 时合法为零。
    if participants.filter(Q(rank__isnull=True) | Q(rank_score=0, rank__lt=2 * F('tournament__weight'))).exists():
        return

    valid = participants.filter(classic_score__lt=WEEKLY_CLASSIC_DEFAULT_SCORE)
    totals = (
        valid.order_by().values('user_id').annotate(total=Sum('rank_score'))
        .annotate(position=Window(expression=DenseRank(), order_by=F('total').desc())).filter(position=1)
    )
    desired = {
        (user_id, WEEKLY_ANNUAL_TOTAL): (None, {'year': WEEKLY_ANNUAL_YEAR, 'rank': 1, 'rank_score': total})
        for user_id, total in totals.values_list('user_id', 'total')
    }
    best_score = valid.order_by('classic_score').values('classic_score')[:1]
    best_entries = valid.filter(classic_score=Subquery(best_score)).order_by('tournament__weeklytournament__week', 'pk')
    for participant in best_entries.only('user_id', 'classic_score', 'tournament_id'):
        # 同分玩家并列第一。同一玩家多次取得该成绩时，保留最早一届作为证据。
        evidence = {'year': WEEKLY_ANNUAL_YEAR, 'rank': 1, 'classic_score': participant.classic_score}
        desired.setdefault((participant.user_id, WEEKLY_ANNUAL_BEST), (participant, evidence))

    active_grants = MedalGrant.objects.filter(definition_code__in=WEEKLY_ANNUAL_CODES, scope_key='', revoked_at__isnull=True)
    current = {
        (grant.user_id, grant.definition_code): grant
        for grant in active_grants.only('user_id', 'definition_code', 'stage', 'participant_id', 'evidence')
    }
    keys = desired.keys() | current.keys()
    users = UserProfile.objects.in_bulk({user_id for user_id, _ in keys})
    for user_id, code in sorted(keys):
        if user_id not in users:
            continue
        definition = get_definition(code)
        if definition is None or not definition.active:
            continue
        key = (user_id, code)
        if key not in desired:
            write_stage(users[user_id], definition, stage=0)
            continue
        participant, evidence = desired[key]
        grant = current.get(key)
        participant_id = participant.pk if participant is not None else None
        if grant is not None and grant.stage == 1 and grant.participant_id == participant_id and grant.evidence == evidence:
            continue
        write_stage(users[user_id], definition, stage=1, participant=participant, evidence=evidence, keep_evidence=False)
