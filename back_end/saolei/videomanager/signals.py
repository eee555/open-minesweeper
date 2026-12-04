from functools import partial
import logging

from django.db import transaction
from django.db.models.signals import post_delete, post_save, pre_delete, pre_save
from django.dispatch import receiver

from .cache import decrement_share_preview_count, video_updates_cache
from .events import videos_bulk_changed
from .models import ExpandVideoModel, VideoModel
from .services import publish_video_updates
from .share_preview import delete_preview
from .utils import VIDEO_UPDATE_FIELDS

logger = logging.getLogger('videomanager')

CAPTURE_FIELDS = {
    'state',
    'file_size',
    'stored_file_size',
    'ongoing_tournament',
    'pluck',
    'timems',
    'upload_time',
    'software',
    'player_id',
    'level',
    'mode',
    'bv',
    'left_ce',
    'right_ce',
    'double_ce',
    'left',
    'right',
    'double',
    'path',
    'cpath',
    'epath',
} | VIDEO_UPDATE_FIELDS


def get_old_value(instance: VideoModel, field: str):
    return getattr(instance, '_old_values', {}).get(field)


def field_changed(instance: VideoModel, field: str) -> bool:
    old_values = getattr(instance, '_old_values', {})
    return field in old_values and old_values[field] != getattr(instance, field)


@receiver(pre_save, sender=VideoModel, dispatch_uid='videomanager.capture_previous_video_state')
def capture_video_update(sender, instance: VideoModel, update_fields=None, using=None, **kwargs):
    if instance.pk is None:
        instance._old_values = {}
        return
    if update_fields is None:
        fields = CAPTURE_FIELDS
    else:
        normalized_update_fields = {{'player': 'player_id', 'video': 'video_id'}.get(field, field) for field in update_fields}
        fields = normalized_update_fields & CAPTURE_FIELDS

    if not fields:
        instance._old_values = {}
        return

    if fields & {'file_size', 'stored_file_size', 'player_id'}:
        fields = fields | {'file_size', 'stored_file_size'}
    instance._old_values = VideoModel.objects.using(using).filter(pk=instance.pk).values(*fields).first() or {}


@receiver(post_save, sender=VideoModel, dispatch_uid='videomanager.publish_video_updates_on_save')
def publish_video_updates_on_save(sender, instance, created, using, raw=False, **kwargs):
    if not raw and (created or any(field_changed(instance, field) for field in VIDEO_UPDATE_FIELDS)):
        transaction.on_commit(partial(publish_video_updates, (instance.pk,), using=using), using=using, robust=True)


@receiver(pre_save, sender=ExpandVideoModel, dispatch_uid='videomanager.capture_expansion_update')
def capture_expansion_update(sender, instance, using, update_fields=None, raw=False, **kwargs):
    instance._public_fields_changed = False
    if raw or instance.pk is None:
        return
    fields = {'identifier', 'tournament_identifier'}
    if update_fields is not None:
        fields &= update_fields
    if not fields:
        return
    previous = sender.objects.using(using).filter(pk=instance.pk).values(*fields).first()
    instance._public_fields_changed = previous is not None and any(previous[field] != getattr(instance, field) for field in fields)


@receiver(post_save, sender=ExpandVideoModel, dispatch_uid='videomanager.publish_expansion_update')
def publish_expansion_update(sender, instance, using, raw=False, **kwargs):
    if raw or not getattr(instance, '_public_fields_changed', False):
        return
    video_ids = tuple(VideoModel.objects.using(using).filter(video_id=instance.pk).values_list('pk', flat=True))
    if video_ids:
        transaction.on_commit(partial(publish_video_updates, video_ids, using=using), using=using, robust=True)


@receiver(videos_bulk_changed, sender=VideoModel, dispatch_uid='videomanager.publish_bulk_video_updates')
def publish_bulk_video_updates(sender, video_ids=None, using=None, **kwargs):
    if video_ids:
        transaction.on_commit(partial(publish_video_updates, tuple(video_ids), using=using), using=using, robust=True)


@receiver(pre_delete, sender=VideoModel, dispatch_uid='videomanager.capture_deleted_video_visibility')
def capture_deleted_video_visibility(sender, instance, **kwargs):
    # Read deferred visibility before deletion, while the database row still exists.
    instance._deleted_video_was_public = not instance.ongoing_tournament


@receiver(post_delete, sender=VideoModel, dispatch_uid='videomanager.publish_deleted_video_update')
def publish_deleted_video_update(sender, instance, using, **kwargs):
    if instance._deleted_video_was_public:
        transaction.on_commit(partial(video_updates_cache.add_bulk, ({'id': instance.pk},)), using=using, robust=True)


@receiver(post_save, sender=VideoModel, dispatch_uid='videomanager.log_video_update')
def log_video_update(sender, instance: VideoModel, created, **kwargs):
    if created:
        logger.info(f'录像#{instance.id} 状态 初始化为 {instance.state}')
        return

    if field_changed(instance, 'state'):
        old_state = get_old_value(instance, 'state')
        logger.info(f'录像#{instance.id} 状态 从 {old_state} 到 {instance.state}')
        return

    if field_changed(instance, 'ongoing_tournament'):
        if instance.ongoing_tournament:
            logger.info(f'录像#{instance.id} 进入比赛')
        else:
            logger.info(f'录像#{instance.id} 离开比赛')


@receiver(post_delete, sender=VideoModel, dispatch_uid='videomanager.delete_video_expansion')
def delete_video_expansion(sender, instance: VideoModel, using, origin, **kwargs):
    # Deleting an expansion already cascades to its video in the same collector.
    if isinstance(origin, ExpandVideoModel) or getattr(origin, 'model', None) is ExpandVideoModel:
        return
    ExpandVideoModel.objects.using(using).filter(pk=instance.video_id).delete()


def _delete_share_preview(video_id, level, bitmap):
    if delete_preview(video_id, level, bitmap):
        decrement_share_preview_count()


@receiver(post_delete, sender=VideoModel, dispatch_uid='videomanager.delete_share_preview')
def delete_video_share_preview(sender, instance: VideoModel, using, **kwargs):
    if {'board', 'level'} & instance.get_deferred_fields() or instance.board is None:
        return
    transaction.on_commit(partial(_delete_share_preview, instance.pk, instance.level, bytes(instance.board)), using=using, robust=True)
