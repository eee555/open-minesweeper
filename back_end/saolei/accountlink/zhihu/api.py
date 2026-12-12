from uuid import UUID

from django.shortcuts import get_object_or_404
from django_ratelimit.decorators import ratelimit
from django_tasks_db.models import DBTaskResult
from ninja import Router
from ninja.decorators import decorate_view
from ninja.errors import HttpError

from userprofile.decorators import admin_csrf_required, login_required_error
from utils.exceptions import ExceptionToResponse
from .schema import ZhihuTaskOut
from .services import require_binding
from .tasks import enqueue_profile_refresh, task_refresh_zhihu_profile
from .utils import normalize_zhihu_id
from ..models import AccountZhihu
from ..services import is_memorial_admin

router = Router()


def account_for_request(request, zhihu_id: str):
    try:
        zhihu_id = normalize_zhihu_id(zhihu_id)
    except ValueError:
        raise ExceptionToResponse('zhihu', 'invalid_id', 400) from None
    account = get_object_or_404(AccountZhihu.objects.select_related('parent'), pk=zhihu_id)
    if request.user.pk != account.parent_id and not is_memorial_admin(request.user, account.parent):
        raise HttpError(403, 'Only the linked account owner can refresh this profile.')
    return account


@router.post('/{zhihu_id}/refresh', response={202: ZhihuTaskOut})
@decorate_view(login_required_error, admin_csrf_required, ratelimit(key='user', rate='6/h', block=True))
def refresh(request, zhihu_id: str):
    """- login_required_error
    - admin_csrf_required
    - ratelimit(key='user', rate='6/h', block=True)
    """
    account = account_for_request(request, zhihu_id)
    return 202, enqueue_profile_refresh(account.pk, account.parent_id)


@router.get('/tasks/{task_id}', response=ZhihuTaskOut)
@decorate_view(login_required_error, ratelimit(key='user', rate='60/m', block=True))
def get_task(request, task_id: UUID):
    """- login_required_error
    - ratelimit(key='user', rate='60/m', block=True)
    """
    result = get_object_or_404(DBTaskResult, pk=task_id, task_path=task_refresh_zhihu_profile.module_path)
    zhihu_id, parent_id, link_id = result.args_kwargs['args']
    account = account_for_request(request, zhihu_id)
    if account.parent_id != parent_id:
        raise HttpError(404, 'Zhihu task not found.')
    require_binding(account, link_id)
    return result
