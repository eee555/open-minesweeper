from django.db import transaction
from django.tasks import task, TaskResultStatus
from django_tasks_db.models import DBTaskResult

from utils.exceptions import ExceptionToResponse
from .services import refresh_profile, require_binding
from ..models import AccountZhihu


@task
def task_refresh_zhihu_profile(zhihu_id: str, parent_id: int, link_id: int):
    """仅在后台取得公开资料，失败不撤销已验证的关联。"""
    try:
        account = refresh_profile(zhihu_id, parent_id, link_id)
        return {'status': 'UPDATED', 'update_time': account.update_time.isoformat()}
    except ExceptionToResponse as exc:
        return exc.body


def enqueue_profile_refresh(zhihu_id: str, parent_id: int):
    with transaction.atomic():
        account = AccountZhihu.objects.select_for_update().filter(pk=zhihu_id, parent_id=parent_id).first()
        link = require_binding(account)
        args = [zhihu_id, parent_id, link.pk]
        existing = DBTaskResult.objects.filter(
            task_path=task_refresh_zhihu_profile.module_path, args_kwargs={'args': args, 'kwargs': {}},
            status__in=[TaskResultStatus.READY, TaskResultStatus.RUNNING],
        ).first()
        return existing if existing is not None else task_refresh_zhihu_profile.enqueue(*args).db_result
