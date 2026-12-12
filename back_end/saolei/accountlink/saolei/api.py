from contextlib import contextmanager
from datetime import datetime
import logging
from typing import Literal
from uuid import UUID

from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.tasks import TaskResultStatus
from django_ratelimit.decorators import ratelimit
from django_tasks_db.models import DBTaskResult
from ninja import Router, Schema
from ninja.decorators import decorate_view
from ninja.errors import HttpError
from ninja.orm import create_schema
from saolei_api import RateLimitError, SaoleiError

from userprofile.decorators import admin_csrf_required, login_required_error
from utils.exceptions import ExceptionToResponse
from videomanager.models import VideoModel
from .bind import router as bind_router
from .client import saolei_client
from .services import check_binding, import_saolei_video, pending_saolei_videos, update_saolei_account_info
from .tasks import task_sync_saolei_catalogue
from ..models import AccountSaolei, SaoleiApiVideo
from ..schema import AccountLinkTaskErrorOut
from ..services import is_memorial_admin

router = Router()
router.add_router('/bind', bind_router)
logger = logging.getLogger('accountlink')
SaoleiVideoOut = create_schema(SaoleiApiVideo, exclude=['user'])
SaoleiAccountOut = create_schema(AccountSaolei)
UNMAPPED_VIDEO_MAX_COUNT = 2000
ACCOUNT_MAPPING_MAX_IDS = 100


class SummaryOut(Schema):
    total: int
    imported: int
    rejected: int
    pending: int
    skipped: int
    auto_sync: bool
    video_sync_cursor: int
    video_update_time: datetime | None


class VideoPageOut(Schema):
    items: list[SaoleiVideoOut]
    next_after: int | None


class SyncStartIn(Schema):
    full: bool = False


class CatalogueSyncOut(Schema):
    status: Literal['SYNCED']
    video_update_time: datetime


CatalogueTaskOut = create_schema(
    DBTaskResult, fields=['id', 'status', 'return_value'],
    custom_fields=[('return_value', CatalogueSyncOut | AccountLinkTaskErrorOut | None, None)],
)


class SyncSettingsIn(Schema):
    auto_sync: bool


class ImportOut(Schema):
    status: Literal['imported', 'existing', 'skipped']
    import_video: int | None


class UnmappedVideoOut(Schema):
    saolei_id: int
    video_id: int
    upload_time: datetime


class AccountMappingOut(Schema):
    saolei_id: int
    user_id: int


def account_for_request(request, account_id, *, owner=False):
    account = AccountSaolei.objects.filter(pk=account_id).first()
    if account is None:
        raise HttpError(404, 'Saolei account not found.')
    if owner:
        if not request.user.is_authenticated:
            raise HttpError(403, 'Only the linked account owner can synchronize videos.')
        # 纪念账号无法登录，改由管理员（站长或具备管理员权限的账号）代为同步、导入与刷新资料。
        if request.user.pk != account.parent_id and not is_memorial_admin(request.user, account.parent):
            raise HttpError(403, 'Only the linked account owner can synchronize videos.')
    check_binding(account, account.parent_id)
    return account


@contextmanager
def upstream_client():
    try:
        with saolei_client() as client:
            yield client
    except RateLimitError as exc:
        raise ExceptionToResponse('saolei', 'rate_limit', 429) from exc
    except SaoleiError as exc:
        logger.warning('扫雷网 API 请求失败：%s: %s', type(exc).__name__, exc)
        raise ExceptionToResponse('saolei', 'upstream', 502) from exc
    except (FileNotFoundError, KeyError) as exc:
        logger.error('扫雷网 API 配置错误：%s', type(exc).__name__)
        raise ExceptionToResponse('saolei', 'configuration', 503) from exc


@router.get('/{account_id}/summary', response=SummaryOut)
@decorate_view(ratelimit(key='ip', rate='5/s', block=True))
def summary(request, account_id: int):
    """- ratelimit(key='ip', rate='5/s', block=True)"""
    account = account_for_request(request, account_id)
    counts = account.videos.aggregate(
        total=Count('id'), imported=Count('id', filter=Q(import_video__isnull=False)),
        rejected=Count('id', filter=Q(import_video__isnull=True, import_rejected=True)),
    )
    pending = pending_saolei_videos(account).count()
    return {
        **counts, 'pending': pending, 'skipped': counts['total'] - counts['imported'] - counts['rejected'] - pending,
        'auto_sync': account.auto_sync, 'video_sync_cursor': account.video_sync_cursor, 'video_update_time': account.video_update_time,
    }


@router.get('/{account_id}/videos', response=VideoPageOut)
@decorate_view(ratelimit(key='ip', rate='5/s', block=True))
def videos(request, account_id: int, after: int = 0, pending: bool = False):
    """- ratelimit(key='ip', rate='5/s', block=True)

    Read at most 200 local source rows; never fetch the upstream catalogue here.
    """
    account = account_for_request(request, account_id)
    rows = pending_saolei_videos(account) if pending else account.videos.all()
    items = list(rows.filter(pk__gt=max(0, after)).order_by('pk')[:201])
    return {'items': items[:200], 'next_after': items[199].pk if len(items) > 200 else None}


@router.post('/{account_id}/settings', response=SaoleiAccountOut)
@decorate_view(login_required_error, admin_csrf_required, ratelimit(key='user', rate='30/m', block=True))
def settings(request, account_id: int, data: SyncSettingsIn):
    """- login_required_error
    - admin_csrf_required
    - ratelimit(key='user', rate='30/m', block=True)
    """
    account = account_for_request(request, account_id, owner=True)
    account.auto_sync = data.auto_sync
    account.save(update_fields=['auto_sync'])
    return account


@router.post('/{account_id}/profile', response=SaoleiAccountOut)
@decorate_view(login_required_error, admin_csrf_required, ratelimit(key='user', rate='6/h', block=True))
def profile(request, account_id: int):
    """- login_required_error
    - admin_csrf_required
    - ratelimit(key='user', rate='6/h', block=True)
    """
    account = account_for_request(request, account_id, owner=True)
    with upstream_client() as client:
        update_saolei_account_info(account, client)
    account.refresh_from_db()
    return account


@router.post('/{account_id}/sync/start', response={202: CatalogueTaskOut})
@decorate_view(login_required_error, admin_csrf_required, ratelimit(key='user', rate='6/h', block=True))
def start_sync(request, account_id: int, data: SyncStartIn):
    """- login_required_error
    - admin_csrf_required
    - ratelimit(key='user', rate='6/h', block=True)
    """
    account = account_for_request(request, account_id, owner=True)
    with transaction.atomic():
        account = get_object_or_404(AccountSaolei.objects.select_for_update(), pk=account.pk, parent_id=account.parent_id)
        check_binding(account, account.parent_id)
        args = [account.pk, account.parent_id, data.full]
        existing = DBTaskResult.objects.filter(
            task_path=task_sync_saolei_catalogue.module_path, args_kwargs={'args': args, 'kwargs': {}},
            status__in=[TaskResultStatus.READY, TaskResultStatus.RUNNING],
        ).first()
        result = existing if existing is not None else task_sync_saolei_catalogue.enqueue(*args).db_result
    return 202, result


@router.get('/tasks/{task_id}', response=CatalogueTaskOut)
@decorate_view(login_required_error, ratelimit(key='user', rate='60/m', block=True))
def catalogue_task(request, task_id: UUID):
    """- login_required_error
    - ratelimit(key='user', rate='60/m', block=True)
    """
    result = get_object_or_404(DBTaskResult, pk=task_id, task_path=task_sync_saolei_catalogue.module_path)
    account_id, parent_id, _ = result.args_kwargs['args']
    account = account_for_request(request, account_id, owner=True)
    if account.parent_id != parent_id:
        raise HttpError(404, 'Saolei task not found.')
    return result


@router.post('/videos/{source_id}/import', response=ImportOut)
@decorate_view(login_required_error, admin_csrf_required, ratelimit(key='user', rate='30/m', block=True))
def import_video(request, source_id: int):
    """- login_required_error
    - admin_csrf_required
    - ratelimit(key='user', rate='30/m', block=True)
    """
    source = SaoleiApiVideo.objects.filter(pk=source_id).first()
    if source is None:
        raise HttpError(404, 'Saolei video not found.')
    source.user = account_for_request(request, source.user_id, owner=True)
    try:
        with upstream_client() as client:
            result = import_saolei_video(source, client)
    except ExceptionToResponse as exc:
        raise ExceptionToResponse(exc.obj, exc.category, exc.status_code if exc.status_code >= 400 else 400) from exc
    source.refresh_from_db()
    return {'status': result, 'import_video': source.import_video_id}


def _parse_account_ids(raw: str):
    parts = raw.split(',')
    if len(parts) > ACCOUNT_MAPPING_MAX_IDS or any(len(part) > 19 or not part.isascii() or not part.isdecimal() or int(part) < 1 or int(part) > 2**63 - 1 for part in parts):
        raise HttpError(400, f'Expected 1 to {ACCOUNT_MAPPING_MAX_IDS} comma-separated positive IDs.')
    return list(dict.fromkeys(map(int, parts)))


@router.get('/unmapped_videos', response=list[UnmappedVideoOut])
@decorate_view(ratelimit(group='saolei-unmapped-videos', key='ip', rate='1/2s', block=True))
def unmapped_videos(request, cursor: int = 1, count: int = 1000, user_id: int | None = None):
    """- ratelimit(group='saolei-unmapped-videos', key='ip', rate='1/2s', block=True)

    Local videos of Saolei-linked users that no SaoleiApiVideo maps to, in ascending local video ID order.
    `cursor` is an inclusive lower bound on the video ID; continue with the last returned `video_id` plus one.
    `count` defaults to 1000 and is capped at 2000; fewer rows are returned when the cursor reaches the end.
    `user_id` is the local UserProfile ID; omit it to cover every linked user.
    Videos from users without an AccountSaolei are excluded, as they have no Saolei user ID.
    """
    count = max(1, min(UNMAPPED_VIDEO_MAX_COUNT, count))
    videos = VideoModel.objects.filter(
        id__gte=max(1, cursor), player__account_saolei__isnull=False, saoleiapivideo__isnull=True,
    )
    if user_id is not None:
        videos = videos.filter(player_id=user_id)
    rows = videos.order_by('id').values('id', 'upload_time', 'player__account_saolei__id')[:count]
    return [
        {'saolei_id': row['player__account_saolei__id'], 'video_id': row['id'], 'upload_time': row['upload_time']}
        for row in rows
    ]


@router.get('/account_mapping', response=list[AccountMappingOut])
@decorate_view(ratelimit(group='saolei-account-mapping', key='ip', rate='1/s', block=True))
def account_mapping(request, saolei_ids: str | None = None, user_ids: str | None = None):
    """- ratelimit(group='saolei-account-mapping', key='ip', rate='1/s', block=True)

    AccountSaolei pairs for up to 100 comma-separated IDs. Supply exactly one of `saolei_ids` or `user_ids`.
    Unknown IDs are omitted; results are ordered by Saolei user ID.
    """
    if (saolei_ids is None) == (user_ids is None):
        raise HttpError(400, 'Provide exactly one of saolei_ids or user_ids.')
    ids = _parse_account_ids(saolei_ids if saolei_ids is not None else user_ids)
    lookup = 'id__in' if saolei_ids is not None else 'parent_id__in'
    rows = AccountSaolei.objects.filter(**{lookup: ids}).order_by('id').values('id', 'parent_id')
    return [{'saolei_id': row['id'], 'user_id': row['parent_id']} for row in rows]
