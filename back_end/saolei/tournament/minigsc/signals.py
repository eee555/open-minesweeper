from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from tournament.cache import TournamentCache
from .services import calculate_minigsc_best_score, update_minigsc_best
from ..models import MiniGSCParticipant, TournamentUser

tournament_cache = TournamentCache()

MINIGSC_BEST_SCORE_FIELDS = {
    'bt10sum',
    'it5sum',
    'et3sum',
}


def minigsc_best_score_fields_changed(update_fields):
    return update_fields is None or bool(MINIGSC_BEST_SCORE_FIELDS.intersection(update_fields))


@receiver(post_save, sender=MiniGSCParticipant, dispatch_uid='tournament.update_best_score_on_minigsc_participant_save')
def update_best_score_on_minigsc_participant_save(sender, instance: MiniGSCParticipant, created: bool, update_fields=None, **kwargs):
    if instance.user_id is None or not minigsc_best_score_fields_changed(update_fields):
        return
    tournament_user, _ = TournamentUser.objects.get_or_create(user_id=instance.user_id)
    if update_minigsc_best(tournament_user, instance.tournament.minigsctournament, instance):
        tournament_user.save(update_fields=['minigsc_best'])
        tournament_cache.update_tournament_user(tournament_user, fields=['minigsc_best'])


@receiver(post_delete, sender=MiniGSCParticipant, dispatch_uid='tournament.update_best_score_on_minigsc_participant_delete')
def update_best_score_on_minigsc_participant_delete(sender, instance: MiniGSCParticipant, **kwargs):
    if instance.user_id is None:
        return
    tournament_user: TournamentUser = instance.user.tournamentuser
    tournament_user.minigsc_best = calculate_minigsc_best_score(instance.user_id)
    tournament_user.save(update_fields=['minigsc_best'])
    tournament_cache.update_tournament_user(tournament_user, fields=['minigsc_best'])
