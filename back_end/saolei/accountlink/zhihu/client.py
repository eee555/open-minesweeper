from functools import lru_cache
import logging
from urllib.error import URLError

from curl_cffi.requests import Session
from zhihu_api import ZhihuAPIError, ZhihuClient, ZhihuConnectionError, ZhihuError, ZhihuNotFoundError, ZhihuRateLimitError, ZhihuReaderError, ZhihuResponseError

from utils.exceptions import ExceptionToResponse
from .utils import profile_values

logger = logging.getLogger('accountlink')


class ZhihuProfileSession(Session):
    def get(self, url, *, headers, timeout):
        # 使用 curl-cffi 的浏览器默认请求头；SDK 0.3.0 的附加头会使匿名成员查询返回 403。
        return super().get(url, timeout=timeout, allow_redirects=False)


@lru_cache(maxsize=1)
def zhihu_client() -> ZhihuClient:
    """Worker 内复用 SDK 客户端，沿用其默认请求间隔；不缓存用户资料。"""
    return ZhihuClient(curl_session=ZhihuProfileSession(impersonate='chrome'))


def fetch_profile(zhihu_id: str) -> dict:
    try:
        identity = zhihu_client().get_user(zhihu_id)
    except ZhihuAPIError as exc:
        status = exc.status if isinstance(exc.status, int) else None
        code = exc.code if isinstance(exc.code, int) else None
        logger.warning('Zhihu profile failed id=%s exception_type=%s status=%s code=%s', zhihu_id, type(exc).__name__, status, code)
        if isinstance(exc, ZhihuNotFoundError):
            category = 'not_found'
        elif isinstance(exc, ZhihuRateLimitError):
            category = 'rate_limit'
        else:
            category = 'upstream'
        raise ExceptionToResponse('zhihu', category, 429 if category == 'rate_limit' else 502) from None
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
