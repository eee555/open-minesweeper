
from datetime import datetime, timezone
import os
from pathlib import Path
import socket
from uuid import UUID

from django.core.exceptions import SuspiciousOperation
from django.db import transaction
from django.http import FileResponse, HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404
from django.tasks import TaskResultStatus
from django.utils import timezone as django_timezone
from django.views.decorators.cache import cache_control
from django_ratelimit.decorators import ratelimit
from django_tasks_db.models import DBTaskResult
from ninja import File, Form, Query, Router, Schema, UploadedFile
from ninja.decorators import decorate_view
from ninja.errors import HttpError
from ninja.orm import create_schema
import psutil

from accountlink.services import restart_accountlink_task
from monitor.schema import TaskCountsOut
from monitor.services import get_task_summary
from speedranking.top.cache import TopRankingCache
from tournament.general.services import restart_general_task
from tournament.gsc.services import restart_gsc_task
from tournament.minigsc.services import restart_minigsc_task
from userprofile.decorators import banned_blocked, login_required_error, staff_required
from userprofile.utils import has_identity_access
from utils.response import identity_access_required_response
from videomanager.models import VideoModel
from videomanager.utils import replay_filename
from .forms import UploadVideoForm
from .memorial.api import router as memorial_router
from .schema import AnalyzerWebsiteInfoOut, AutoLoginOut, TaskQuery
from .services import cleanup_expired_tasks, get_video_rankings, new_video_by_file, query_tasks_page
from .utils import DEFAULT_TAIL_BYTES, LOG_DIR, MAX_TAIL_BYTES, RUNNING_TASK_STALE_AFTER_SECONDS, WORKER_STARTED_TOLERANCE_SECONDS, WORKER_STATE_ALIVE, WORKER_STATE_DEAD, WORKER_STATE_UNKNOWN

router = Router()
router.add_router('/admin/memorial', memorial_router)

TASK_RESTART_SERVICES = [
    restart_general_task,
    restart_accountlink_task,
    restart_gsc_task,
    restart_minigsc_task,
]


@router.get('/loginauto', response=AutoLoginOut)
@decorate_view(ratelimit(key='ip', rate='5/s'), cache_control(no_store=True, private=True))
def login_auto(request):
    """
    - ratelimit(key='ip', rate='5/s')
    - cache_control(no_store=True, private=True)

    首次访问时一次返回登录用户及完整实时 top 锚点，访客的 user 为 None。
    """
    return {'user': request.user if request.user.is_authenticated else None, 'top_anchors': TopRankingCache().get_anchors()}


@router.post('/uploadvideo')
@decorate_view(login_required_error, banned_blocked, ratelimit(key='ip', rate='5/s'))
def upload_video(request, file: UploadedFile = File(...)):  # noqa: B008
    """
    - login_required_error
    - banned_blocked
    - ratelimit(key='ip', rate='5/s')

    普通录像上传。满足实名或玩家认证准入后才解析文件；配额 402、封禁、文件校验、
    标识安全、录像状态与排名维护锁沿用原有规则，响应仍返回录像 ID 与 state。
    """
    user = request.user
    if user.userms.video_num_total >= user.userms.video_num_limit:
        return HttpResponse(status=402)
    if not has_identity_access(user):
        return identity_access_required_response()
    video_form = UploadVideoForm(data={}, files={'file': file})
    if not video_form.is_valid():
        return HttpResponseBadRequest(video_form.errors)
    video = new_video_by_file(user, video_form.cleaned_data['file'])
    return {'type': 'success', 'object': 'videomodel', 'category': 'upload', 'data': {'id': video.id, 'state': video.state}}


@router.get('/video/{video_id}/analyzer-info', response=AnalyzerWebsiteInfoOut)
@decorate_view(ratelimit(key='ip', rate='60/m'))
def video_analyzer_info(request, video_id: int):
    """
    - ratelimit(key='ip', rate='60/m')

    一次返回站内录像模型、比赛、原始文件名及该录像的现有排行榜名次。
    """
    video = get_object_or_404(VideoModel.objects.select_related('video'), id=video_id)
    if video.ongoing_tournament and (not request.user.is_authenticated or request.user.id != video.player_id):
        raise HttpError(403, 'Forbidden.')
    return {
        'video': video,
        'tournament_ids': list(video.tournaments.order_by('id').values_list('id', flat=True)),
        'filename': replay_filename(video.file.name, video.original_filename),
        'rankings': get_video_rankings(video),
    }


class LogFileOut(Schema):
    name: str
    size: int
    mtime: datetime


class LogTailOut(Schema):
    content: str
    offset: int
    size: int
    truncated: bool


class LogPollOut(Schema):
    content: str
    offset: int
    size: int
    status: str


def _get_log_path(filename: str) -> Path:
    if Path(filename).name != filename:
        raise HttpError(404, 'Log file not found.')

    log_dir = LOG_DIR.resolve()
    log_path = (log_dir / filename).resolve()
    if log_path.parent != log_dir or not log_path.is_file():
        raise HttpError(404, 'Log file not found.')
    return log_path


def _clamp_tail_bytes(tail_bytes: int) -> int:
    return min(max(tail_bytes, 1), MAX_TAIL_BYTES)


def _read_from_offset(log_path: Path, offset: int) -> tuple[str, int]:
    with log_path.open('rb') as f:
        f.seek(offset)
        content = f.read()
        next_offset = f.tell()
    return content.decode('utf-8', errors='replace'), next_offset


def _raise_task_not_found_or_locked(task_id: UUID):
    if DBTaskResult.objects.filter(id=task_id).exists():
        raise HttpError(409, 'Task is locked.')
    raise HttpError(404, 'Task not found.')


TaskDetailOut = create_schema(
    DBTaskResult,
    fields=[
        'id', 'status',
        'enqueued_at', 'started_at', 'finished_at',
        'args_kwargs', 'priority', 'task_path',
        'worker_ids', 'queue_name', 'backend_name', 'run_after',
        'return_value', 'exception_class_path', 'traceback',
    ],
)


class TaskPageOut(Schema):
    total: int
    start: int
    count: int
    items: list[TaskDetailOut]


class RunningTaskHealthOut(Schema):
    id: str
    task_path: str
    started_at: datetime | None
    age_seconds: int | None
    worker_id: str | None
    worker_state: str
    stale_by_age: bool
    probably_orphaned: bool


class TaskIdIn(Schema):
    task_id: UUID


def _local_hostname_aliases() -> set[str]:
    hostname = socket.gethostname()
    aliases = {hostname, hostname.split('.')[0]}
    fqdn = socket.getfqdn()
    aliases.add(fqdn)
    aliases.add(fqdn.split('.')[0])
    return {alias for alias in aliases if alias}


def _inspect_worker_id(worker_id: str | None) -> str:
    if not worker_id:
        return WORKER_STATE_UNKNOWN

    try:
        worker_host, worker_pid, worker_started = worker_id.rsplit('-', 2)
    except ValueError:
        return WORKER_STATE_UNKNOWN

    if not worker_pid.isdigit() or not worker_started.isdigit():
        return WORKER_STATE_UNKNOWN
    if worker_host not in _local_hostname_aliases():
        return WORKER_STATE_UNKNOWN

    pid = int(worker_pid)
    started_at = int(worker_started)
    try:
        process = psutil.Process(pid)
        process_started_at = int(process.create_time())
    except psutil.NoSuchProcess:
        return WORKER_STATE_DEAD
    except psutil.Error:
        return WORKER_STATE_UNKNOWN

    if abs(process_started_at - started_at) > WORKER_STARTED_TOLERANCE_SECONDS:
        return WORKER_STATE_DEAD

    try:
        cmdline = ' '.join(process.cmdline())
    except psutil.Error:
        return WORKER_STATE_ALIVE

    if 'db_worker' not in cmdline:
        return WORKER_STATE_DEAD
    return WORKER_STATE_ALIVE


@router.get('/tasks/summary', response=TaskCountsOut)
@decorate_view(staff_required, cache_control(no_cache=True))
def task_summary(request):
    """
    - staff_required
    - cache_control(no_cache=True)

    Return current task counts directly from the database.
    """
    return get_task_summary()


@router.get('/tasks/detail', response=TaskPageOut)
@decorate_view(staff_required)
def task_detail(request, filters: Query[TaskQuery]):
    """
    - staff_required

    Return up to count background tasks starting at the 1-based record index start, newest first
    by default. Filter by exact status or by a task path substring; task ID breaks sorting ties.
    total is the filtered record count; start and count echo the requested range, including when empty.
    """
    return query_tasks_page(filters)


@router.get('/tasks/running/health', response=list[RunningTaskHealthOut])
@decorate_view(staff_required)
def running_task_health(request, stale_after_seconds: int = RUNNING_TASK_STALE_AFTER_SECONDS):
    now = django_timezone.now()
    result = []

    for task in DBTaskResult.objects.filter(status=TaskResultStatus.RUNNING).order_by('started_at'):
        worker_id = (task.worker_ids or [None])[-1]
        worker_state = _inspect_worker_id(worker_id)
        age_seconds = int((now - task.started_at).total_seconds()) if task.started_at else None
        stale_by_age = age_seconds is not None and age_seconds >= stale_after_seconds
        result.append({
            'id': str(task.id),
            'task_path': task.task_path,
            'started_at': task.started_at,
            'age_seconds': age_seconds,
            'worker_id': worker_id,
            'worker_state': worker_state,
            'stale_by_age': stale_by_age,
            'probably_orphaned': worker_state == WORKER_STATE_DEAD or (
                worker_state == WORKER_STATE_UNKNOWN and stale_by_age
            ),
        })

    return result


@router.post('/tasks/delete')
@decorate_view(staff_required)
def delete_task(request, data: TaskIdIn = Form(...)):  # noqa: B008
    """
    - staff_required
    """
    with transaction.atomic():
        db_task = (
            DBTaskResult.objects
            .select_for_update(skip_locked=True)
            .filter(id=data.task_id)
            .first()
        )
        if not db_task:
            _raise_task_not_found_or_locked(data.task_id)
        if db_task.status == TaskResultStatus.RUNNING:
            raise HttpError(409, 'Running task cannot be deleted.')
        db_task.delete()

    return


@router.post('/tasks/restart', response=TaskDetailOut)
@decorate_view(staff_required)
def restart_task(request, data: TaskIdIn = Form(...)):  # noqa: B008
    """
    - staff_required
    """
    try:
        with transaction.atomic():
            db_task = (
                DBTaskResult.objects
                .select_for_update(skip_locked=True)
                .filter(id=data.task_id)
                .first()
            )
            if not db_task:
                _raise_task_not_found_or_locked(data.task_id)
            if db_task.status != TaskResultStatus.FAILED:
                raise HttpError(409, 'Only failed task can be restarted.')

            args_kwargs = db_task.args_kwargs
            if not isinstance(args_kwargs, dict):
                raise HttpError(400, 'Invalid task arguments.')
            args = args_kwargs.get('args', [])
            kwargs = args_kwargs.get('kwargs', {})
            if not isinstance(args, list) or not isinstance(kwargs, dict):
                raise HttpError(400, 'Invalid task arguments.')

            new_db_task = None
            for restart_service in TASK_RESTART_SERVICES:
                new_db_task = restart_service(db_task, args, kwargs)
                if new_db_task is not None:
                    break
            if new_db_task is None:
                new_db_task = db_task.task.enqueue(*args, **kwargs).db_result
    except (ImportError, SuspiciousOperation, TypeError, ValueError):
        raise HttpError(400, 'Invalid task restart request.')

    return new_db_task


@router.post('/tasks/cleanup', response=int)
@decorate_view(staff_required)
def cleanup_tasks(request):
    """
    - staff_required
    """
    return cleanup_expired_tasks()


@router.get('/staff/logs', response=list[LogFileOut])
@decorate_view(staff_required)
def list_logs(request):
    """
    - staff_required
    """
    file_stats = []
    for file in os.listdir(LOG_DIR):
        file_path = os.path.join(LOG_DIR, file)
        file_stat = os.stat(file_path)
        file_stats.append({
            'name': file,
            'size': file_stat.st_size,
            'mtime': datetime.fromtimestamp(file_stat.st_mtime, tz=timezone.utc),
        })
    return file_stats


@router.get('/staff/logview')
@decorate_view(staff_required)
def download_log(request, filename: str):
    """
    - staff_required

    Download the full log file.
    """
    return FileResponse(_get_log_path(filename).open('rb'), content_type='text/plain')


@router.get('/staff/logtail', response=LogTailOut)
@decorate_view(staff_required)
def get_log_tail(request, filename: str, tail_bytes: int = DEFAULT_TAIL_BYTES):
    """
    - staff_required

    Return only the tail of the log file instead of loading the full file.
    """
    log_path = _get_log_path(filename)
    clamped_tail_bytes = _clamp_tail_bytes(tail_bytes)
    file_size = log_path.stat().st_size
    offset = max(file_size - clamped_tail_bytes, 0)
    content, next_offset = _read_from_offset(log_path, offset)
    return {
        'content': content,
        'offset': next_offset,
        'size': file_size,
        'truncated': offset > 0,
    }


@router.get('/staff/logpoll', response=LogPollOut)
@decorate_view(staff_required)
def poll_log_tail(request, filename: str, offset: int = 0, tail_bytes: int = DEFAULT_TAIL_BYTES):
    """
    - staff_required

    Return appended log content from the given byte offset without holding a long-lived connection.
    """
    if Path(filename).name != filename:
        raise HttpError(404, 'Log file not found.')

    log_dir = LOG_DIR.resolve()
    log_path = (log_dir / filename).resolve()
    if log_path.parent != log_dir:
        raise HttpError(404, 'Log file not found.')

    clamped_tail_bytes = _clamp_tail_bytes(tail_bytes)
    current_offset = max(offset, 0)
    try:
        file_size = log_path.stat().st_size
        if file_size < current_offset:
            current_offset = max(file_size - clamped_tail_bytes, 0)
            content, current_offset = _read_from_offset(log_path, current_offset)
            return {
                'content': content,
                'offset': current_offset,
                'size': file_size,
                'status': 'reset',
            }
        if file_size > current_offset:
            content, current_offset = _read_from_offset(log_path, current_offset)
            return {
                'content': content,
                'offset': current_offset,
                'size': file_size,
                'status': 'ok',
            }
        return {
            'content': '',
            'offset': current_offset,
            'size': file_size,
            'status': 'ok',
        }
    except FileNotFoundError:
        return {
            'content': '',
            'offset': 0,
            'size': 0,
            'status': 'deleted',
        }
