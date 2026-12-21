import logging
from typing import Annotated, Literal
from urllib.parse import quote, urlencode

from django.conf import settings
from django.core.files.storage import default_storage
from django.db.models import F, Q
from django.http import FileResponse, HttpRequest, HttpResponse
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404, render
from django.views.decorators.cache import cache_control
from django.views.decorators.csrf import ensure_csrf_cookie
from django_ratelimit.decorators import ratelimit
from ninja import Field, NinjaAPI, Query, Router, Schema
from ninja.decorators import decorate_view
from ninja.errors import HttpError
from ninja.orm import create_schema
from ninja.security import django_auth, django_auth_superuser
from pydantic import StrictInt, StringConstraints
from redis.exceptions import RedisError

from config.text_choices import MS_TextChoices
from userprofile.decorators import staff_required
from userprofile.models import UserProfile
from .cache import video_updates_cache
from .config import SHARE_PREVIEW_SITE_URL, SHARE_PREVIEW_VERSION
from .files import original_file
from .models import ExpandVideoModel, VideoModel
from .schema import ParsedVideoOut, PUBLIC_VIDEO_METADATA_FIELDS, PublicVideoMetadataOut, VIDEO_INFO_BATCH_LIMIT, VIDEO_METADATA_FIELDS, VideoBaseOut, VideoBoardOut, VideoBoardResolvers, VideoLatestUpdatesOut, VideoMetadataOut, VideoQueryOut, VideoUpdatesOut
from .services import approve_video_by_id, delete_video_by_id, freeze_video_by_id, query_videos, VideoApprovalError
from .share_preview import ensure_preview, preview_board
from .share_preview_text import parse_preview_stats, preview_text
from .tasks import enqueue_share_preview_cleanup
from .utils import encode_board_bitmap, replay_filename, unpack_compression_format, VIDEO_QUERY_ALLOWED_PARAMS, VideoQueryError

router = Router()
share_page_api = NinjaAPI(title='Video share previews', urls_namespace='video-share', openapi_url=None, docs_url=None)
logger = logging.getLogger('videomanager')
VIDEO_ACCEL_REDIRECT_PREFIX = '/internal-media/'
VideoDeleteIn = create_schema(VideoModel, name='VideoDeleteIn', fields=['id'], custom_fields=[('id', Annotated[StrictInt, Field(gt=0, le=2**63 - 1)], ...)])
VideoFreezeIn = create_schema(
    VideoModel, name='VideoFreezeIn', fields=['id'],
    custom_fields=[('id', Annotated[StrictInt, Field(gt=0, le=2**63 - 1)], ...), ('freeze_reason', Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, strict=True)], ...)],
)
VideoReviewIn = create_schema(VideoModel, name='VideoReviewIn', fields=['id'], custom_fields=[('id', Annotated[StrictInt, Field(gt=0, le=2**63 - 1)], ...)])
VideoReviewOut = create_schema(VideoModel, name='VideoReviewOut', fields=['id', 'state'], custom_fields=[('freeze_reason', str, ...)])


class VideoAdminAccessOut(Schema):
    csrf_token: str


class VideoReviewPageOut(Schema):
    items: list[VideoMetadataOut]
    total: int


class VideoDeleteOut(Schema):
    id: int
    deleted: bool
    affected_tournament_ids: list[int]


def _get_share_video(video_id: int, *, metadata=False, stats=()):
    if not 0 < video_id <= 2**63 - 1:
        raise HttpError(404, 'Video not found.')
    # Review state does not control public visibility; unrevealed tournaments do.
    videos = VideoModel.objects.filter(pk=video_id, ongoing_tournament=False)
    fields = ['id', 'level', 'board']
    if metadata:
        videos = videos.select_related('player')
        fields.extend(['mode', 'timems', 'bv', 'upload_time', 'player__username'])
        fields.extend('iqg' if stat == 'stnb' else stat for stat in stats)
    video = get_object_or_404(videos.only(*fields))
    try:
        board = preview_board(video.level, video.board)
    except ValueError:
        raise HttpError(404, 'Preview not available.') from None
    return video, board


@share_page_api.api_operation(['GET', 'HEAD'], '/{int:video_id}', include_in_schema=False)
@decorate_view(ratelimit(group='video-share-page', key='ip', rate='30/m', block=True), cache_control(no_cache=True))
def video_share_page(request: HttpRequest, video_id: int, stat: str = ''):
    """
    - ratelimit(group='video-share-page', key='ip', rate='30/m', block=True)
    - cache_control(no_cache=True)

    Anonymous share landing page with language-independent text and optional stat fields.
    Owners and staff share the same public visibility rules. The first release has no website UI entry.
    """
    try:
        stats = parse_preview_stats(stat)
    except ValueError:
        raise HttpError(422, 'Invalid share preview stats.') from None
    video, board = _get_share_video(video_id, metadata=True, stats=stats)
    title, description = preview_text(video, board, stats)
    width, height = board.image_size
    share_url = f'{SHARE_PREVIEW_SITE_URL}/video/{video.pk}'
    if stats:
        share_url += '?' + urlencode({'stat': ','.join(stats)}, safe=',')
    response = render(request, 'videomanager/share_preview.html', {
        'title': title, 'description': description,
        'image_alt': 'Board preview unavailable' if board.bitmap is None else 'Completed Minesweeper board',
        'share_url': share_url,
        'image_url': f'{SHARE_PREVIEW_SITE_URL}/api/video/share/{SHARE_PREVIEW_VERSION}/{video.pk}.png',
        'image_width': width, 'image_height': height, 'video_url': f'/#/video/{video.pk}',
    })
    response['Content-Language'] = 'en'
    return response


@router.api_operation(['GET', 'HEAD'], f'/share/{SHARE_PREVIEW_VERSION}/{{int:video_id}}.png', include_in_schema=False)
@decorate_view(ratelimit(group='video-share-image', key='ip', rate='60/m', block=True), cache_control(no_cache=True))
def video_share_image(request: HttpRequest, video_id: int):
    """
    - ratelimit(group='video-share-image', key='ip', rate='60/m', block=True)
    - cache_control(no_cache=True)

    GET and HEAD return an empty X-Accel-Redirect response, including in DEBUG. File races may fail at Nginx.
    """
    video, board = _get_share_video(video_id)
    try:
        filename, created = ensure_preview(video.pk, board)
    except (OSError, ValueError):
        logger.exception('Failed to prepare video share preview: id=%s', video_id)
        raise HttpError(503, 'Preview is temporarily unavailable.') from None
    enqueue_share_preview_cleanup(created=created)
    return HttpResponse(content_type='image/png', headers={'X-Accel-Redirect': f'{VIDEO_ACCEL_REDIRECT_PREFIX}thumbnail/{filename}'})


def _parse_video_ids(ids: str):
    parts = ids.split(',')
    if len(parts) > VIDEO_INFO_BATCH_LIMIT or not parts or any(len(part) > 19 or not part.isascii() or not part.isdecimal() or int(part) < 1 or int(part) > 2**63 - 1 for part in parts):
        raise HttpError(400, f'Expected 1 to {VIDEO_INFO_BATCH_LIMIT} positive video IDs.')
    return list(dict.fromkeys(map(int, parts)))


def _visible_video_info(request, videos):
    if request.user.is_authenticated:
        return videos.filter(Q(ongoing_tournament=False) | Q(player_id=request.user.pk))
    return videos.filter(ongoing_tournament=False)


@router.get('/{video_id}/board', response=VideoBoardOut)
@decorate_view(ratelimit(group='video-board', key='ip', rate='5/s'), cache_control(no_store=True))
def get_video_board(request: HttpRequest, video_id: Annotated[int, Field(gt=0, le=2**63 - 1)]):
    """
    - ratelimit(group='video-board', key='ip', rate='5/s')
    - cache_control(no_store=True)

    Return only level and the Base64 mine bitmap, or board=null when it has not been parsed.
    The bitmap is row-major, least-significant bit first, with 1 marking a mine.
    Public replays are readable anonymously; unpublished replays are only readable by their owner.
    Missing replays return 404; permission failures return 403.
    Production Nginx enables anonymous cross-origin GET and its OPTIONS preflight for this route.
    """
    video = get_object_or_404(VideoModel.objects.only('level', 'board', 'ongoing_tournament', 'player_id'), pk=video_id)
    if not _can_request_video(request, video):
        raise HttpError(403, 'Forbidden.')
    return video


# Explicit groups keep Ninja's shared Operation.run wrapper from sharing endpoint quotas.
@router.get('/staticdetailbatch', response=list[ParsedVideoOut])
@decorate_view(ratelimit(group='video-staticdetailbatch', key='ip', rate='5/s'))
def get_static_video_detail_batch(request, ids: str):
    """
    - ratelimit(group='video-staticdetailbatch', key='ip', rate='5/s')

    Stable file-derived fields. Unpublished videos are only returned to their owner, including for staff requests.
    """
    videos = VideoModel.objects.filter(id__in=_parse_video_ids(ids))
    return _visible_video_info(request, videos).select_related('video')


@router.get('/abstractbulk', response=list[PublicVideoMetadataOut])
@decorate_view(ratelimit(group='video-abstractbulk', key='ip', rate='1/2s'))
def get_video_abstract_bulk(request, first: int, count: int):
    """
    - ratelimit(group='video-abstractbulk', key='ip', rate='1/2s')

    Current website fields for public video IDs from `first` to `first + count - 1`. Count is capped at 10000.
    Unpublished videos are skipped for all callers, including their owner and staff.
    """
    first = max(1, first)
    count = max(1, min(10000, count))
    return VideoModel.objects.filter(id__gte=first, id__lt=first + count, ongoing_tournament=False).only(*PUBLIC_VIDEO_METADATA_FIELDS)


@router.get('/updates', response=VideoUpdatesOut, exclude_none=True, exclude_unset=True)
@decorate_view(ratelimit(group='video-updates', key='ip', rate='1/2s', block=True), cache_control(no_store=True))
def get_video_updates(request, since: Annotated[int, Query(ge=0, le=2**53 - 1)]):
    """
    - ratelimit(group='video-updates', key='ip', rate='1/2s', block=True)
    - cache_control(no_store=True)

    Retained public video changes, ordered by modification time ascending, with current dynamic metadata.
    since is an inclusive Unix timestamp in milliseconds. Each ID appears once, at its latest update.
    Returns {next_since, items}; reuse next_since as since, deduplicating items by ID.
    next_since is the largest timestamp read, or the supplied since when nothing was read.
    Missing public IDs remain as ID-only entries. Remove changed IDs locally, then rebuild available videos.
    Hourly cleanup retains the last 24 hours and at least the latest 1000 changes, including deletions.
    Unpublished videos are excluded for every caller, including owners and staff.
    This best-effort index starts empty and cannot recover changes lost during Redis failures.
    """
    try:
        updates = video_updates_cache.since(since)
    except RedisError:
        logger.exception('Failed to read recent video updates')
        raise HttpError(503, 'Video updates are temporarily unavailable.') from None
    return _public_video_updates(updates, since=since)


def _public_video_updates(updates, *, since=0, with_index=False):
    next_since = max(since, max((row['updated_at'] for row in updates), default=since))
    items = []
    since_index = 0
    if updates:
        visibility = dict(VideoModel.objects.filter(pk__in=[row['id'] for row in updates]).values_list('pk', 'ongoing_tournament'))
        for row in updates:
            if visibility.get(row['id'], False):
                continue
            if row['updated_at'] >= since:
                since_index += 1
            items.append(row if row['id'] in visibility else {'id': row['id']})
    payload = {'next_since': next_since, 'items': items}
    if with_index:
        payload['since_index'] = since_index
    return payload


@router.get('/updates/latest', response=VideoLatestUpdatesOut, exclude_none=True, exclude_unset=True)
@decorate_view(ratelimit(group='video-updates-latest', key='ip', rate='5/s', block=True), cache_control(no_store=True))
def get_latest_video_updates(request, since: Annotated[int, Query(ge=0, le=2**53 - 1)] = 0):
    """
    - ratelimit(group='video-updates-latest', key='ip', rate='5/s', block=True)
    - cache_control(no_store=True)

    Always the latest 1000 retained changes, newest first. Deletions occupy places and are not
    backfilled. since is an inclusive Unix timestamp in milliseconds and defaults to 0.
    Returns {next_since, items, since_index}; the first since_index items were changed at or after
    since, and the remaining items are older. Reuse next_since as since on the next load.
    next_since is the largest timestamp read, or the supplied since when it is larger.
    Individual items omit modification timestamps. Missing videos are ID-only entries.
    Remove changed IDs locally, then rebuild available videos.
    Unpublished videos are filtered for all callers, including owners and staff.
    """
    try:
        return _public_video_updates(video_updates_cache.latest(), since=since, with_index=True)
    except RedisError:
        logger.exception('Failed to read latest video updates')
        raise HttpError(503, 'Video updates are temporarily unavailable.') from None


@router.get('/query', response=VideoQueryOut)
@decorate_view(ratelimit(group='video-query', key='ip', rate='1/5s', block=True))
def video_query(request, filters: str = '[]', sorts: str = '[]'):
    """
    - ratelimit(group='video-query', key='ip', rate='1/5s', block=True)

    Filter and sort videos by whitelisted fields; returns at most 1000 website metadata rows.
    """
    if set(request.GET) - VIDEO_QUERY_ALLOWED_PARAMS:
        raise HttpError(400, 'Unknown query parameters.')
    base_qs = VideoModel.objects.filter(ongoing_tournament=False)
    try:
        rows = query_videos(base_qs, filters, sorts)
    except VideoQueryError as exc:
        raise HttpError(400, str(exc)) from exc
    players = UserProfile.objects.in_bulk({row['player_id'] for row in rows})
    for row in rows:
        row['player__realname'] = players[row['player_id']].realname
    return {'videos': rows}


@router.get('/admin/review', response=VideoReviewPageOut)
@decorate_view(staff_required, cache_control(no_store=True))
def get_video_review_page(request, state: Literal['a', 'b'] = 'a', start: Annotated[int, Query(ge=1)] = 1, count: Annotated[int, Query(ge=1, le=100)] = 25):
    """
    - staff_required
    - cache_control(no_store=True)

    Public pending videos, oldest upload first, or frozen videos, newest upload first.
    start is 1-based. Pages can cover the entire queue; unpublished tournament videos are excluded.
    """
    videos = VideoModel.objects.filter(state=state, ongoing_tournament=False)
    order = ('upload_time', 'id') if state == MS_TextChoices.State.PLAIN else ('-upload_time', '-id')
    return {'total': videos.count(), 'items': videos.order_by(*order).only(*VIDEO_METADATA_FIELDS)[start - 1:start - 1 + count]}


@router.post('/admin/approve', response=VideoReviewOut)
@decorate_view(staff_required)
def approve_video_admin(request: HttpRequest, data: VideoReviewIn):
    """
    - staff_required (Django session, CSRF required)

    Approve one PLAIN or FROZEN video. Derive OFFICIAL or IDENTIFIER from the player's identifiers,
    preserve the freeze reason and refresh rankings through the existing state-change signals.
    """
    try:
        return approve_video_by_id(data.id, actor_id=request.user.pk)
    except VideoModel.DoesNotExist:
        raise HttpError(404, 'Video not found.') from None
    except VideoApprovalError as exc:
        raise HttpError(409, str(exc)) from exc


@router.get('/admin/detail/{video_id}')
@decorate_view(staff_required)
def get_video_admin(request, video_id: int):
    """
    - staff_required
    """
    fields = ['id', 'player', 'upload_time', 'state', 'software', 'level', 'mode', 'right_ce', 'flag', 'timems', 'bv', 'bvs', 'ongoing_tournament']
    fields.extend('video__' + field.name for field in ExpandVideoModel._meta.get_fields())
    row = VideoModel.objects.filter(pk=video_id).values(*fields, player__realname=F('player___realname')).first()
    if row is None:
        raise HttpError(404, 'Video not found.')
    return row


@router.get('/admin/freeze', auth=django_auth, response=VideoAdminAccessOut)
@decorate_view(staff_required, ensure_csrf_cookie, cache_control(no_store=True))
def get_video_freeze_access(request: HttpRequest):
    """
    - auth=django_auth (Django session)
    - staff_required
    - ensure_csrf_cookie
    - cache_control(no_store=True)

    Check staff access and initialize the CSRF cookie and request token for freezing a video.
    """
    return {'csrf_token': get_token(request)}


@router.post('/admin/freeze', auth=django_auth, response=VideoReviewOut)
@decorate_view(staff_required)
def freeze_video_admin(request: HttpRequest, data: VideoFreezeIn):
    """
    - auth=django_auth (Django session, CSRF required)
    - staff_required

    Freeze one video and save a nonblank reason. Repeating the request updates the reason.
    State-change signals update queues and rankings; the file and upload time are preserved.
    """
    try:
        return freeze_video_by_id(data.id, data.freeze_reason, actor_id=request.user.pk)
    except VideoModel.DoesNotExist:
        raise HttpError(404, 'Video not found.')


@router.post('/admin/delete', auth=django_auth_superuser, response=VideoDeleteOut)
def delete_video_admin(request: HttpRequest, data: VideoDeleteIn):
    """
    - auth=django_auth_superuser (Django session, superuser only, CSRF required)

    Delete one video using a JSON object, e.g. {"id": 123}. The ID must be a positive integer.
    A missing video returns deleted=false, allowing a caller to reconcile a previous uncertain response.
    Database deletion is atomic. Clients may send multiple requests sequentially and stop on any error.
    Existing deletion signals clean up expansions, files and rankings, and publish the changed video ID.

    Warning: tournament videos become unavailable, but saved tournament results are not recalculated.
    Later explicit recalculation follows each tournament type and score source. Affected tournament IDs
    are returned and logged as a warning; private notifications are not implemented yet.
    """
    return delete_video_by_id(data.id, actor_id=request.auth.pk)


@router.get('/admin/delete', auth=django_auth_superuser, response=VideoAdminAccessOut)
@decorate_view(ensure_csrf_cookie, cache_control(no_store=True))
def get_video_delete_access(request: HttpRequest):
    """
    - auth=django_auth_superuser (Django session, superuser only)
    - ensure_csrf_cookie
    - cache_control(no_store=True)

    Check access to the hidden video deletion page and initialize its CSRF cookie and request token.
    """
    return {'csrf_token': get_token(request)}


@router.get('/query_by_id')
@decorate_view(ratelimit(key='ip', rate='60/m'))
def video_query_by_id(request, user_id: int = Query(..., alias='id')):  # noqa: B008
    """
    - ratelimit(key='ip', rate='60/m')
    """
    user = get_object_or_404(UserProfile, id=user_id)
    videos = VideoModel.objects.filter(player=user)
    if request.user != user:
        videos = videos.filter(ongoing_tournament=False)
    # Self-contained export endpoint, also used outside the website.
    rows = list(videos.values(
        'id', 'upload_time', 'end_time', 'level', 'mode', 'timems', 'bv', 'bvs', 'state', 'video__identifier',
        'software', 'version', 'right_ce', 'flag', 'cell0', 'cell1', 'cell2', 'cell3', 'cell4', 'cell5', 'cell6', 'cell7', 'cell8', 'left', 'right', 'double', 'op', 'isl', 'path', 'cpath', 'epath', 'pluck', 'ebspw', 'etpw', 'board',
    ))
    for row in rows:
        row['board'] = encode_board_bitmap(row['board'])
    return rows


def _can_request_video(request: HttpRequest, video: VideoModel):
    if not video.ongoing_tournament:
        return True
    if not request.user.is_authenticated:
        return False
    return request.user.id == video.player_id


def _video_file_response(request: HttpRequest, video_id: int, *, decompress=False):
    video = get_object_or_404(VideoModel, id=video_id)
    if not _can_request_video(request, video):
        raise HttpError(403, 'Forbidden.')
    file_name = video.file.name
    try:
        if decompress and video.compression_format:
            with original_file(file_name, video.compression_format, video.original_filename) as source:
                response = HttpResponse(source.read(), headers={'Content-Length': str(source.size)})
        elif settings.DEBUG:
            response = FileResponse(default_storage.open(file_name, 'rb'))
        else:
            response = HttpResponse()
            response['X-Accel-Redirect'] = f'{VIDEO_ACCEL_REDIRECT_PREFIX}{quote(file_name, safe="/")}'
    except FileNotFoundError:
        raise HttpError(404, 'Video file not found.')
    response['Content-Type'] = 'application/octet-stream'
    filename = replay_filename(file_name, video.original_filename)
    if video.compression_format and not decompress:
        filename += '.msrc'
    file_name_uri = quote(filename)
    response['Content-Disposition'] = f'attachment; filename="{file_name_uri}"'
    response['X-Replay-Container-Version'] = '0' if decompress else str(unpack_compression_format(video.compression_format)[0])
    return response


VideoFullOut = create_schema(
    VideoModel,
    fields=[
        'id', 'player',
        'software', 'level', 'mode', 'state',
        'timems', 'bv', 'path', 'flag', 'op', 'isl',
        'board', 'version', 'cpath', 'epath', 'ebspw', 'etpw',
        'upload_time', 'end_time', 'file_size',
        'left', 'right', 'double', 'cl',
        'left_ce', 'right_ce', 'double_ce', 'ce',
        'cell0', 'cell1', 'cell2', 'cell3', 'cell4', 'cell5', 'cell6', 'cell7', 'cell8',
    ],
    custom_fields=[
        ('board', str | None, None),
        ('video__identifier', str, ''),
        ('cl', int | None, None),
        ('ce', int | None, None),
    ],
    base_class=VideoBoardResolvers,
)


@router.get('/preview')
@decorate_view(ratelimit(key='ip', rate='20/m'))
def video_preview(request: HttpRequest, video_id: int = Query(..., alias='id')):  # noqa: B008
    """
    - ratelimit(key='ip', rate='20/m')

    按录像 ID 返回当前存储的文件，已压缩录像返回 MSRC 容器，未压缩录像返回原始字节。
    """
    return _video_file_response(request, video_id)


@router.get('/download/{video_id}')
@decorate_view(ratelimit(key='ip', rate='5/m'))
def video_download(request: HttpRequest, video_id: int):
    """
    - ratelimit(key='ip', rate='5/m')

    按录像 ID 返回原始录像文件，MSRC 容器在后端解压，文件名保留原软件后缀。
    """
    return _video_file_response(request, video_id, decompress=True)


@router.get('/review_queue', response=list[VideoMetadataOut])
@decorate_view(ratelimit(key='ip', rate='1/s'))
def get_review_queue(request):
    """
    - ratelimit(key='ip', rate='1/s')
    """
    videos = VideoModel.objects.filter(state=MS_TextChoices.State.PLAIN)
    if not request.user.is_staff:
        videos = videos.filter(ongoing_tournament=False)

    return videos.only(*VIDEO_METADATA_FIELDS)


@router.get('/infobulk', response=list[VideoBaseOut])
@decorate_view(ratelimit(group='video-infobulk', key='ip', rate='1/s'))
def get_video_info_bulk(request, first: int, count: int):
    """
    - ratelimit(group='video-infobulk', key='ip', rate='1/s')

    Video id from `first` to `first + count - 1`. Hidden videos are skipped. Count is capped at 2000.
    """
    first = max(1, first)
    count = max(1, min(2000, count))

    return VideoModel.objects.filter(id__gte=first, id__lt=first + count, ongoing_tournament=False)


@router.get('/detailbulk', response=list[VideoFullOut])
@decorate_view(ratelimit(group='video-detailbulk', key='ip', rate='1/s'))
def get_video_detail_bulk(request, first: int, count: int):
    """
    - ratelimit(group='video-detailbulk', key='ip', rate='1/s')

    Video id from `first` to `first + count - 1`. Hidden videos are skipped. Count is capped at 500.
    """
    first = max(1, first)
    count = max(1, min(500, count))

    return VideoModel.objects.filter(id__gte=first, id__lt=first + count, ongoing_tournament=False)
