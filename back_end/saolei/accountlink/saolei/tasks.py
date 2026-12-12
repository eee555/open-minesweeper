from collections import Counter
import logging

from django.db.models import Q
from django.tasks import task, TaskResultStatus
from django_tasks_db.models import DBTaskResult
from saolei_api import RateLimitError, SaoleiError

from utils.exceptions import ExceptionToResponse
from videomanager.models import VideoModel
from .client import saolei_client
from .services import import_pending_saolei_videos, pending_saolei_videos, report_saolei_sync_failure, sync_saolei_catalogue
from ..models import AccountSaolei

logger = logging.getLogger('accountlink')


@task
def task_sync_saolei_catalogue(account_id: int, parent_id: int, full: bool):
    """手动刷新完整目录；文件下载仍由前端逐条调用导入接口。"""
    account = AccountSaolei.objects.filter(pk=account_id, parent_id=parent_id).first()
    if account is None:
        return ExceptionToResponse('accountlink', 'not_found').body
    try:
        with saolei_client() as client:
            sync_saolei_catalogue(account, client, upper_bound=client.stats().max_video_id, full=full)
        account.refresh_from_db(fields=['video_update_time'])
        return {'status': 'SYNCED', 'video_update_time': account.video_update_time.isoformat()}
    except ExceptionToResponse as exc:
        return exc.body
    except RateLimitError:
        return ExceptionToResponse('saolei', 'rate_limit').body
    except SaoleiError as exc:
        logger.warning('扫雷网手动目录同步失败 account_id=%s exception_type=%s', account_id, type(exc).__name__)
        return ExceptionToResponse('saolei', 'upstream').body
    except (FileNotFoundError, KeyError, ValueError):
        return ExceptionToResponse('saolei', 'configuration').body


@task(priority=-1)
def task_import_saolei_hourly():
    """每小时最多尝试 1000 条待导入录像，失败的来源不再自动重试；不再请求目录或 video_info。"""
    sources = pending_saolei_videos().filter(user__auto_sync=True)
    if not sources.exists():
        return {}
    if VideoModel.objects.filter(Q(original_hash__isnull=True) | Q(original_hash='')).exists():
        raise ExceptionToResponse('saolei', 'missing_original_hash', 409)
    counts = Counter()
    with saolei_client() as client:
        import_pending_saolei_videos(sources, client, counts=counts, report_failure=report_saolei_sync_failure, limit=1000, automatic=True)
    logger.info('扫雷网每小时录像导入完成：%s', dict(counts))
    if counts['failed']:
        raise ExceptionToResponse('saolei', 'partial_sync', 500)
    return dict(counts)


def enqueue_saolei_hourly_import():
    """调度器是唯一生产者，上一轮仍排队或运行时不再堆积每小时任务。"""
    if not DBTaskResult.objects.filter(
        task_path=task_import_saolei_hourly.module_path, status__in=[TaskResultStatus.READY, TaskResultStatus.RUNNING],
    ).exists():
        task_import_saolei_hourly.enqueue()
