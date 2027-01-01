from django.db.models.signals import post_save
from django.dispatch import receiver

from accountlink.events import account_linked
from accountlink.models import AccountLinkQueue
from config.text_choices import MS_TextChoices, Tournament_TextChoices
from identifier.models import Identifier
from media.events import media_reviewed
from media.models import Media
from media.utils import MediaStatus
from tournament.events import tournament_awarded, tournament_state_changed
from tournament.models import GeneralTournament, GSCTournament, MiniGSCTournament
from userprofile.events import players_verified
from userprofile.utils import EmailNotificationType
from videomanager.models import VideoModel
from videomanager.signals import field_changed, get_old_value
from .tasks import enqueue_notification


@receiver(post_save, sender=Media, dispatch_uid='common.email_media_review')
def notify_media_review(sender, instance, created, raw=False, using='default', **kwargs):
    if not raw and created and instance.status == MediaStatus.PENDING:
        enqueue_notification(EmailNotificationType.STAFF_MEDIA_REVIEW, instance.pk, using=using)


@receiver(post_save, sender=VideoModel, dispatch_uid='common.email_video_state')
def notify_video_state(sender, instance, created, raw=False, using='default', **kwargs):
    if raw or not (created or field_changed(instance, 'state')):
        return
    notification_type = {
        MS_TextChoices.State.FROZEN: EmailNotificationType.STAFF_VIDEO_FROZEN,
        MS_TextChoices.State.PLAIN: EmailNotificationType.STAFF_VIDEO_PLAIN,
    }.get(instance.state)
    if notification_type is not None:
        enqueue_notification(notification_type, instance.pk, using=using)
    if instance.state == MS_TextChoices.State.FROZEN:
        enqueue_notification(EmailNotificationType.USER_VIDEO_FROZEN, instance.pk, using=using)
    elif not created and get_old_value(instance, 'state') == MS_TextChoices.State.FROZEN:
        enqueue_notification(EmailNotificationType.USER_VIDEO_UNFROZEN, instance.pk, using=using)


@receiver(post_save, sender=AccountLinkQueue, dispatch_uid='common.email_account_link_review')
def notify_account_link_review(sender, instance, created, raw=False, using='default', **kwargs):
    if not raw and created and not instance.verified:
        enqueue_notification(EmailNotificationType.STAFF_ACCOUNT_LINK_REVIEW, instance.pk, using=using)


@receiver(post_save, sender=Identifier, dispatch_uid='common.email_identifier_unsafe')
def notify_identifier_unsafe(sender, instance, created, raw=False, using='default', **kwargs):
    if not raw and created and not instance.safe:
        enqueue_notification(EmailNotificationType.STAFF_IDENTIFIER_UNSAFE, instance.pk, using=using)


@receiver(media_reviewed, dispatch_uid='common.email_media_result')
def notify_media_result(sender, instance, **kwargs):
    kind = {
        MediaStatus.VERIFIED: EmailNotificationType.USER_MEDIA_VERIFIED,
        MediaStatus.REJECTED: EmailNotificationType.USER_MEDIA_REJECTED,
    }.get(instance.status)
    if kind is not None:
        enqueue_notification(kind, instance.pk, using=instance._state.db or 'default')


@receiver(account_linked, dispatch_uid='common.email_account_linked')
def notify_account_linked(sender, instance, **kwargs):
    enqueue_notification(EmailNotificationType.USER_ACCOUNT_LINKED, instance.pk, using=instance._state.db or 'default')


@receiver(players_verified, dispatch_uid='common.email_player_verified')
def notify_players_verified(sender, user_ids, verifier_id, **kwargs):
    enqueue_notification(EmailNotificationType.USER_PLAYER_VERIFIED, user_ids, verifier_id=verifier_id)


@receiver(tournament_awarded, dispatch_uid='common.email_tournament_awarded')
def notify_tournament_awarded(sender, tournament_id, **kwargs):
    enqueue_notification(EmailNotificationType.USER_TOURNAMENT_AWARDED, tournament_id)


@receiver(post_save, sender=GeneralTournament, dispatch_uid='common.email_general_application')
@receiver(post_save, sender=MiniGSCTournament, dispatch_uid='common.email_minigsc_application')
@receiver(post_save, sender=GSCTournament, dispatch_uid='common.email_gsc_application')
def notify_tournament_application(sender, instance, created, raw=False, using='default', **kwargs):
    if not raw and created and instance.state == Tournament_TextChoices.State.PENDING:
        enqueue_notification(EmailNotificationType.STAFF_TOURNAMENT_REVIEW, instance.id, using=using)


@receiver(tournament_state_changed, dispatch_uid='common.email_tournament_state')
def notify_tournament_state(sender, tournament_id, state, using='default', **kwargs):
    if state == Tournament_TextChoices.State.NORMAL:
        enqueue_notification(EmailNotificationType.USER_TOURNAMENT_APPROVED, tournament_id, using=using)
    elif state == Tournament_TextChoices.State.CANCELLED:
        enqueue_notification(EmailNotificationType.STAFF_TOURNAMENT_CANCELLED, tournament_id, using=using)
        enqueue_notification(EmailNotificationType.USER_TOURNAMENT_CANCELLED, tournament_id, using=using)
