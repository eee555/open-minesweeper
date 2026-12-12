from django.db import transaction
from django.utils import timezone

from utils.exceptions import ExceptionToResponse
from .client import fetch_profile
from ..models import AccountLinkQueue, AccountZhihu
from ..utils import Platform


def require_binding(account: AccountZhihu | None, link_id: int | None = None):
    """校验业务关联仍有效，不处理操作者权限。"""
    if account is None:
        raise ExceptionToResponse('accountlink', 'not_found', 404)
    links = AccountLinkQueue.objects.filter(platform=Platform.ZHIHU, identifier=account.pk, userprofile_id=account.parent_id, verified=True)
    if link_id is not None:
        links = links.filter(pk=link_id)
    link = links.first()
    if link is None:
        raise ExceptionToResponse('accountlink', 'not_found', 404)
    return link


def refresh_profile(zhihu_id: str, parent_id: int, link_id: int) -> AccountZhihu:
    account = AccountZhihu.objects.filter(pk=zhihu_id, parent_id=parent_id).first()
    require_binding(account, link_id)
    values = fetch_profile(zhihu_id)
    with transaction.atomic():
        account = AccountZhihu.objects.select_for_update().filter(pk=zhihu_id, parent_id=parent_id).first()
        require_binding(account, link_id)
        for field, value in values.items():
            setattr(account, field, value)
        account.update_time = timezone.now()
        account.save(update_fields=[*values, 'update_time'])
    return account
