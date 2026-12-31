from datetime import datetime
import math
import re

from utils.exceptions import ExceptionToResponse

CELL_TYPES = {'video', 'boolean', 'date', 'string', 'number'}
RESERVED_KEYS = {'tournament_id', 'results', 'user_id', 'display_name', 'start_time', 'end_time', 'token', 'rank', 'rank_score', 'row_data'}
SCORE_FIELDS = ['score_current', 'last_updated', 'score_total', 'general_total']


def general_points(weight: int, raw_score: int, total: int):
    return (weight * raw_score + total - 1) // total if total else 0


def invalid(category='invalid_data'):
    return ExceptionToResponse('general', category, status_code=422)


def validate_columns(columns):
    if not isinstance(columns, list) or len(columns) > 20:
        raise invalid('invalid_columns')
    keys = set()
    for column in columns:
        if not isinstance(column, dict) or set(column) != {'key', 'label', 'type'}:
            raise invalid('invalid_columns')
        key, label, cell_type = column['key'], column['label'], column['type']
        if not isinstance(key, str) or not re.fullmatch(r'[A-Za-z0-9_]{1,32}', key) or key in keys or key in RESERVED_KEYS:
            raise invalid('invalid_columns')
        if not isinstance(label, str) or not 1 <= len(label) <= 20 or not isinstance(cell_type, str) or cell_type not in CELL_TYPES:
            raise invalid('invalid_columns')
        keys.add(key)


def validate_localized(value, maximum):
    if not isinstance(value, dict) or not value or any(not isinstance(key, str) or not isinstance(text, str) or len(text) > maximum for key, text in value.items()):
        raise invalid()
    if not any(text.strip() for text in value.values()):
        raise invalid()


def validate_display_name(value):
    if not isinstance(value, str) or not value or value != value.strip() or len(value) > 100:
        raise invalid('invalid_display_name')


def participant_identity(user_id, display_name=''):
    if user_id is None:
        validate_display_name(display_name)
        return {'user_id': None, 'display_name': display_name}
    if display_name:
        raise invalid('invalid_display_name')
    return {'user_id': user_id}


def validate_cell(value, cell_type):
    if value is None:
        return
    valid = False
    if cell_type == 'boolean':
        valid = isinstance(value, bool)
    elif cell_type == 'string':
        valid = isinstance(value, str) and len(value) <= 40
    elif cell_type == 'date' and isinstance(value, str):
        try:
            valid = datetime.fromisoformat(value).utcoffset() is not None
        except ValueError:
            pass
    elif cell_type in {'video', 'number'} and isinstance(value, dict):
        field = 'id' if cell_type == 'video' else 'value'
        number = value.get(field)
        valid = (
            set(value) == {field, 'text'}
            and isinstance(value.get('text'), str) and len(value['text']) <= 40
            and type(number) in (int, float) and math.isfinite(number)
            and (cell_type != 'video' or (type(number) is int and number > 0))
        )
    if not valid:
        raise invalid('invalid_cell')


def validate_result(row_type, rank, rank_score, row_data):
    if type(rank) is not int or not 1 <= rank <= 65535 or type(rank_score) is not int or not 0 <= rank_score <= 65535:
        raise invalid('invalid_score')
    if not isinstance(row_data, dict) or set(row_data) - {column['key'] for column in row_type}:
        raise invalid('invalid_cell')
    for column in row_type:
        validate_cell(row_data.get(column['key']), column['type'])
