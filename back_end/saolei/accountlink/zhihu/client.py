from functools import lru_cache
import logging
from urllib.error import URLError

from zhihu_api import ZhihuClient, ZhihuConnectionError, ZhihuError, ZhihuNotFoundError, ZhihuRateLimitError, ZhihuReaderError, ZhihuResponseError

from utils.exceptions import ExceptionToResponse
from .utils import profile_values

logger = logging.getLogger('accountlink')


@lru_cache(maxsize=1)
def zhihu_client() -> ZhihuClient:
    """Worker 内复用 SDK 客户端，沿用其默认请求间隔；不缓存用户资料。"""
    return ZhihuClient()


def fetch_profile(zhihu_id: str) -> dict:
    try:
        identity = zhihu_client().get_user(zhihu_id)
    except ZhihuNotFoundError:
        raise ExceptionToResponse('zhihu', 'not_found', 502) from None
    except ZhihuRateLimitError:
        raise ExceptionToResponse('zhihu', 'rate_limit', 429) from None
    except ZhihuReaderError as exc:
        category = 'rate_limit' if exc.status == 429 else 'upstream'
        logger.warning('Zhihu profile failed id=%s exception_type=%s', zhihu_id, type(exc).__name__)
        raise ExceptionToResponse('zhihu', category, 429 if category == 'rate_limit' else 502) from None
    except ZhihuConnectionError as exc:
        cause = exc.__cause__
        reason = cause.reason if isinstance(cause, URLError) else cause
        logger.warning(
            'Zhihu profile failed id=%s exception_type=%s cause_type=%s reason_type=%s errno=%s verify_code=%s',
            zhihu_id, type(exc).__name__, type(cause).__name__, type(reason).__name__,
            getattr(reason, 'errno', None), getattr(reason, 'verify_code', None),
        )
        category = 'timeout' if isinstance(reason, TimeoutError) else 'upstream'
        raise ExceptionToResponse('zhihu', category, 502) from None
    except TimeoutError:
        raise ExceptionToResponse('zhihu', 'timeout', 502) from None
    except ZhihuResponseError:
        raise ExceptionToResponse('zhihu', 'response', 502) from None
    except ZhihuError as exc:
        logger.warning('Zhihu profile failed id=%s exception_type=%s', zhihu_id, type(exc).__name__)
        raise ExceptionToResponse('zhihu', 'upstream', 502) from None
    try:
        return profile_values(identity, zhihu_id)
    except ValueError:
        raise ExceptionToResponse('zhihu', 'response', 502) from None
