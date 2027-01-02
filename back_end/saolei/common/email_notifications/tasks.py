from functools import partial
import logging

from django.conf import settings
from django.db import transaction
from django.tasks import task

from accountlink.models import AccountLinkQueue
from config.text_choices import MS_TextChoices, Tournament_TextChoices
from identifier.models import Identifier
from media.models import Media
from media.utils import MediaStatus
from tournament.models import Tournament, TournamentParticipant
from userprofile.mail import send_budgeted_email
from userprofile.models import UserProfile, UserVerifyEdge
from userprofile.utils import EMAIL_NOTIFICATION_FLAGS, EmailNotificationType, STAFF_NOTIFICATION_TYPES
from videomanager.models import VideoModel
from .mail import NotificationEmail
from .services import DISPLAY_LIMIT, notification_objects, TOURNAMENT_HOST_NOTIFICATION_TYPES, USER_FIELDS

logger = logging.getLogger(__name__)

SOURCES = {
    EmailNotificationType.STAFF_MEDIA_REVIEW: (Media, {'status': MediaStatus.PENDING}, '/staff/media'),
    EmailNotificationType.STAFF_VIDEO_FROZEN: (VideoModel, {'state': MS_TextChoices.State.FROZEN}, '/staff/video-review?state=b'),
    EmailNotificationType.STAFF_VIDEO_PLAIN: (VideoModel, {'state': MS_TextChoices.State.PLAIN}, '/staff/video-review'),
    EmailNotificationType.STAFF_ACCOUNT_LINK_REVIEW: (AccountLinkQueue, {'verified': False}, '/staff/accountlink'),
    EmailNotificationType.STAFF_IDENTIFIER_UNSAFE: (Identifier, {'safe': False}, '/staff/identifier'),
    EmailNotificationType.STAFF_TOURNAMENT_REVIEW: (Tournament, {'state': Tournament_TextChoices.State.PENDING}, '/staff/tournament'),
    EmailNotificationType.STAFF_TOURNAMENT_CANCELLED: (Tournament, {'state': Tournament_TextChoices.State.CANCELLED}, '/staff/tournament'),
}

USER_SOURCES = {
    EmailNotificationType.USER_MEDIA_VERIFIED: (Media, {'status': MediaStatus.VERIFIED}, 'user_id'),
    EmailNotificationType.USER_MEDIA_REJECTED: (Media, {'status': MediaStatus.REJECTED}, 'user_id'),
    EmailNotificationType.USER_VIDEO_FROZEN: (VideoModel, {'state': MS_TextChoices.State.FROZEN}, 'player_id'),
    EmailNotificationType.USER_VIDEO_UNFROZEN: (VideoModel, {'state__in': [value for value in MS_TextChoices.State.values if value != MS_TextChoices.State.FROZEN]}, 'player_id'),
    EmailNotificationType.USER_ACCOUNT_LINKED: (AccountLinkQueue, {'verified': True}, 'userprofile_id'),
    EmailNotificationType.USER_TOURNAMENT_APPROVED: (Tournament, {'state': Tournament_TextChoices.State.NORMAL}, 'host_id'),
    EmailNotificationType.USER_TOURNAMENT_CANCELLED: (Tournament, {'state': Tournament_TextChoices.State.CANCELLED}, 'host_id'),
}


def notifications_enabled() -> bool:
    return not settings.EMAIL_SKIP and not settings.E2E_TEST


def enqueue_notification(notification_type: EmailNotificationType, object_id: int | list[int], *, using: str = 'default', verifier_id: int | None = None):
    """The request only registers one guarded enqueue, never executes the task."""
    try:
        if notifications_enabled():
            notification_task = task_send_staff_notification if notification_type in STAFF_NOTIFICATION_TYPES else task_send_user_notification
            object_ids = list(object_id) if isinstance(object_id, list) else [object_id]
            context = {'verifier_id': verifier_id} if verifier_id is not None else {}
            transaction.on_commit(
                partial(notification_task.enqueue, notification_type.value, object_ids, **context),
                using=using, robust=True,
            )
    except Exception:
        logger.exception('Notification enqueue registration failed: type=%s object_id=%s', notification_type, object_id)


def _recipients():
    return UserProfile.objects.filter(is_active=True, is_memorial=False).exclude(email='').exclude(
        email__iendswith='@accounts.invalid',
    ).only('pk', 'email', 'email_notification_mask', 'language').order_by('pk')


def _send_notification(kind, objects, total, action_path, recipient):
    if not recipient.email_notification_mask & EMAIL_NOTIFICATION_FLAGS[kind]:
        return 0
    try:
        # No retry: a timeout can mean the provider already accepted it.
        message = NotificationEmail(kind, objects, action_path, recipient, total=total)
        accepted = send_budgeted_email(message)
        logger.info('Notification send result: type=%s recipient_id=%s accepted=%s', kind, recipient.pk, accepted)
        return accepted
    except Exception:
        logger.exception('Notification send failed: type=%s recipient_id=%s', kind, recipient.pk)
        return 0


@task(priority=-1)
def task_send_staff_notification(notification_type: str, object_ids: list[int]) -> int:
    if not notifications_enabled():
        return 0
    try:
        kind = EmailNotificationType(notification_type)
        model, filters, review_path = SOURCES[kind]
        pending = model.objects.filter(pk__in=object_ids, **filters).order_by('pk')
        total = pending.count()
        if not total:
            return 0
        objects = notification_objects(pending, kind)
        if not objects:
            return 0
        recipients = list(_recipients().filter(is_staff=True))
    except Exception:
        logger.exception('Notification preparation failed: type=%s object_ids=%s', notification_type, object_ids)
        return 0
    sent = 0
    for recipient in recipients:
        sent += _send_notification(kind, objects, total, review_path, recipient)
    return sent


@task(priority=-1)
def task_send_user_notification(notification_type: str, object_ids: list[int], verifier_id: int | None = None) -> int:
    if not notifications_enabled():
        return 0
    try:
        kind = EmailNotificationType(notification_type)
        if kind in STAFF_NOTIFICATION_TYPES:
            return 0
        if kind == EmailNotificationType.USER_TOURNAMENT_AWARDED:
            tournaments = {item.id: item for item in Tournament.objects.filter(pk__in=object_ids, state=Tournament_TextChoices.State.AWARDED).select_subclasses()}
            objects = list(TournamentParticipant.objects.filter(tournament_id__in=tournaments, user_id__isnull=False).select_related('user').only(
                'id', 'user_id', 'tournament_id', 'rank', *(f'user__{field}' for field in USER_FIELDS),
            ))
            for participant in objects:
                participant.tournament = tournaments[participant.tournament_id]
            owner_field = 'user_id'
        elif kind == EmailNotificationType.USER_PLAYER_VERIFIED:
            if verifier_id is None:
                return 0
            objects = notification_objects(UserVerifyEdge.objects.filter(from_user_id=verifier_id, to_user_id__in=object_ids), kind, limit=None)
            owner_field = 'to_user_id'
        else:
            model, filters, owner_field = USER_SOURCES[kind]
            objects = notification_objects(model.objects.filter(pk__in=object_ids, **filters).order_by('pk'), kind, limit=None)
        by_user = {}
        for obj in objects:
            by_user.setdefault(getattr(obj, owner_field), []).append(obj)
        recipients = list(_recipients().filter(pk__in=by_user))
    except Exception:
        logger.exception('User notification preparation failed: type=%s object_ids=%s', notification_type, object_ids)
        return 0
    sent = 0
    for recipient in recipients:
        relevant = by_user[recipient.pk]
        if kind == EmailNotificationType.USER_TOURNAMENT_AWARDED:
            action_path = f'/tournament/{relevant[0].tournament_id}'
        elif kind in TOURNAMENT_HOST_NOTIFICATION_TYPES:
            action_path = f'/tournament/{relevant[0].id}'
        elif kind in (EmailNotificationType.USER_MEDIA_VERIFIED, EmailNotificationType.USER_MEDIA_REJECTED):
            action_path = f'/player/{recipient.pk}/works'
        elif kind == EmailNotificationType.USER_ACCOUNT_LINKED:
            action_path = f'/player/{recipient.pk}/accountlink'
        elif kind == EmailNotificationType.USER_PLAYER_VERIFIED:
            action_path = f'/player/{recipient.pk}/settings'
        else:
            action_path = f'/video/{relevant[0].pk}'
        sent += _send_notification(kind, relevant[:DISPLAY_LIMIT], len(relevant), action_path, recipient)
    return sent
