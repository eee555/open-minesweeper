from typing import Literal

from ninja import Schema


class AccountLinkTaskErrorOut(Schema):
    type: Literal['error']
    object: str
    category: str
