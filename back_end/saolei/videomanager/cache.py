import json
import logging
from time import time_ns
from uuid import uuid4

from django_redis import get_redis_connection
from redis.exceptions import RedisError

from .config import SHARE_PREVIEW_CACHE_LIMIT, SHARE_PREVIEW_CLEANUP_TTL

cache = get_redis_connection('saolei_website')
logger = logging.getLogger('videomanager')
SHARE_PREVIEW_COUNT_KEY = 'video:share-preview:count'
SHARE_PREVIEW_PENDING_KEY = 'video:share-preview:cleanup-pending'
VIDEO_UPDATES_RETENTION_MS = 24 * 60 * 60 * 1000
VIDEO_UPDATES_MIN_KEEP = 1000


def video_update_timestamp():
    return time_ns() // 1_000_000


class VideoUpdatesCache:
    def __init__(self, key='video:recent-updates'):
        self.key = key

    @property
    def metadata_key(self):
        return self.key + ':metadata'

    def add_bulk(self, videos):
        mapping = {str(video['id']): json.dumps({field: value for field, value in video.items() if field != 'id'}, separators=(',', ':')) for video in videos}
        if not mapping:
            return

        def publish(pipe):
            latest = pipe.zrevrange(self.key, 0, 0, withscores=True)
            timestamp = max(video_update_timestamp(), int(latest[0][1]) if latest else 0)
            pipe.multi()
            pipe.zadd(self.key, dict.fromkeys(mapping, timestamp))
            pipe.hset(self.metadata_key, mapping=mapping)

        try:
            # WATCH both keys so metadata-only changes also invalidate a concurrent cleanup.
            cache.transaction(publish, self.key, self.metadata_key)
        except RedisError:
            logger.exception('Failed to publish video updates: count=%s', len(mapping))

    def _metadata(self, entries):
        if not entries:
            return []
        payloads = cache.hmget(self.metadata_key, [video_id for video_id, _ in entries])
        return [{'id': int(video_id), 'updated_at': int(updated_at), **json.loads(payload or '{}')} for (video_id, updated_at), payload in zip(entries, payloads, strict=True)]

    def since(self, since):
        return self._metadata(cache.zrangebyscore(self.key, since, '+inf', withscores=True))

    def latest(self, since=0):
        entries = cache.zrevrangebyscore(self.key, '+inf', since, start=0, num=VIDEO_UPDATES_MIN_KEEP, withscores=True)
        return self._metadata(entries)

    def trim(self):
        cutoff = video_update_timestamp() - VIDEO_UPDATES_RETENTION_MS

        def cleanup(pipe):
            excess = pipe.zcard(self.key) - VIDEO_UPDATES_MIN_KEEP
            expired = pipe.zrangebyscore(self.key, '-inf', f'({cutoff}', start=0, num=excess) if excess > 0 else []
            pipe.multi()
            if expired:
                pipe.zrem(self.key, *expired)
                pipe.hdel(self.metadata_key, *expired)
            return len(expired)

        return cache.transaction(cleanup, self.key, self.metadata_key, value_from_callable=True)


video_updates_cache = VideoUpdatesCache()


def reserve_share_preview_cleanup(*, created=False):
    """Approximate count and best-effort enqueue deduplication; never an execution lock."""
    try:
        raw = cache.get(SHARE_PREVIEW_COUNT_KEY)
        try:
            count = int(raw) if raw is not None else -1
        except ValueError:
            count = -1
        needs_calibration = count < 0
        if created:
            if needs_calibration:
                cache.set(SHARE_PREVIEW_COUNT_KEY, 1)
                count = 1
            else:
                count = cache.incr(SHARE_PREVIEW_COUNT_KEY)
        if needs_calibration or count >= SHARE_PREVIEW_CACHE_LIMIT:
            token = uuid4().hex
            if cache.set(SHARE_PREVIEW_PENDING_KEY, token, nx=True, ex=SHARE_PREVIEW_CLEANUP_TTL):
                return token
    except RedisError:
        logger.exception('Failed to track share preview cache usage')
    return None


def release_share_preview_cleanup(token):
    if token is None:
        return
    try:
        if cache.get(SHARE_PREVIEW_PENDING_KEY) == token.encode('ascii'):
            cache.delete(SHARE_PREVIEW_PENDING_KEY)
    except RedisError:
        logger.exception('Failed to clear share preview cleanup marker')


def set_share_preview_count(count):
    try:
        cache.set(SHARE_PREVIEW_COUNT_KEY, count)
    except RedisError:
        logger.exception('Failed to calibrate share preview cache count')


def decrement_share_preview_count():
    try:
        cache.decr(SHARE_PREVIEW_COUNT_KEY)
    except RedisError:
        logger.exception('Failed to decrement share preview cache count')


def serialize_video_update(video):
    return {
        'id': video.pk,
        'state': video.state,
        'upload_time': video.upload_time.isoformat(),
        'player_id': video.player_id,
        'ongoing_tournament': False,
    }
