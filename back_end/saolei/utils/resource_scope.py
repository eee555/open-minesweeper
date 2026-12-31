from contextlib import contextmanager, ExitStack
from contextvars import ContextVar

_resources = ContextVar('write_resources', default=None)


@contextmanager
def resource_scope():
    """将延迟取得的资源保留至最外层写操作及提交回调结束。"""
    if _resources.get() is not None:
        yield
        return
    with ExitStack() as stack:
        token = _resources.set((stack, set()))
        try:
            yield
        finally:
            _resources.reset(token)


def retain_resource(key, resource):
    scope = _resources.get()
    if scope is None:
        raise RuntimeError('A resource_scope must surround the write transaction')
    stack, keys = scope
    if key not in keys:
        stack.enter_context(resource)
        keys.add(key)
