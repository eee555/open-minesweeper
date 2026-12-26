import json
import time
import uuid

from django_redis import get_redis_connection


cache = get_redis_connection('saolei_website')

CATEGORIES = ('pb', 'lsf', 'eff')
KEEP_LATEST_EVENTS = 100


def queue_key(category=None):
    return f'news:queue:{category or "all"}:v2'


def publish(category: str, player_id: int, payloads: dict[str, dict]) -> None:
    """Store each channel's independent body with a shared event identity."""
    identity = {'id': uuid.uuid4().hex, 'category': category, 'occurred_at': int(time.time() * 1000), 'player_id': player_id}
    with cache.pipeline() as pipe:
        for channel, payload in payloads.items():
            raw = json.dumps({**identity, 'payload': payload}, ensure_ascii=False, allow_nan=False)
            key = queue_key(channel)
            pipe.lpush(key, raw)
            pipe.ltrim(key, 0, KEEP_LATEST_EVENTS - 1)
        pipe.execute()


def read_events(category=None, limit=50) -> list[dict]:
    events = []
    for raw in cache.lrange(queue_key(category), 0, max(1, min(limit, KEEP_LATEST_EVENTS)) - 1):
        try:
            events.append(json.loads(raw))
        except (TypeError, ValueError):
            continue
    return events


def flush():
    cache.delete(*[queue_key(category) for category in ('all', *CATEGORIES)])
