from datetime import datetime
from typing import Literal

from django_tasks_db.models import DBTaskResult
from ninja import Schema
from ninja.orm import create_schema

from ..models import AccountZhihu
from ..schema import AccountLinkTaskErrorOut

AccountZhihuOut = create_schema(AccountZhihu)


class ZhihuRefreshOut(Schema):
    status: Literal['UPDATED']
    update_time: datetime


ZhihuTaskOut = create_schema(
    DBTaskResult, fields=['id', 'status', 'return_value'],
    custom_fields=[('return_value', ZhihuRefreshOut | AccountLinkTaskErrorOut | None, None)],
)
