import re

from zhihu_api import UserIdentity


def normalize_zhihu_id(value: str) -> str:
    value = value.strip().lower()
    if not re.fullmatch(r'[0-9a-f]{32}', value):
        raise ValueError('Expected a 32-character hexadecimal Zhihu user ID.')
    return value


def profile_values(identity: UserIdentity, expected_id: str) -> dict:
    if normalize_zhihu_id(identity.id) != expected_id or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', identity.url_token):
        raise ValueError('Invalid Zhihu identity.')
    name = identity.name if identity.name is not None else ''
    if len(name) > 128:
        raise ValueError('Zhihu name is too long.')
    return {'name': name, 'url_token': identity.url_token}
