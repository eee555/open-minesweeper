from django.tasks import task
from django.utils import timezone

from .models import Tournament
from .services import award_tournament_rank_scores, disqualify_participant, ensure_tournament_users, reveal_videos_for_tournament
from .utils import TOURNAMENT_FINISH_DELAY


def _task_award_tournament_impl(tournament_id: int):
    tournament = Tournament.objects.get(id=tournament_id)
    ensure_tournament_users(tournament)
    return award_tournament_rank_scores(tournament)


@task
def task_award_tournament(tournament_id: int):
    return _task_award_tournament_impl(tournament_id)


@task
def task_disqualify_participant(participant_id: int, tournament_id: int):
    return disqualify_participant(participant_id, tournament_id=tournament_id)


@task
def task_reveal_tournament(tournament_id: int):
    tournament = Tournament.objects.filter(pk=tournament_id).first()
    return reveal_videos_for_tournament(tournament) if tournament else 0


def enqueue_cancelled_tournament_reveal(tournament_id: int):
    # Cancellation does not drain uploads; include late associations in the delayed reveal.
    return task_reveal_tournament.using(run_after=timezone.now() + TOURNAMENT_FINISH_DELAY).enqueue(tournament_id).db_result
