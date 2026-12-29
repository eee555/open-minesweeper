from contextlib import contextmanager, ExitStack
from pathlib import Path
from time import monotonic

from django.conf import settings
from filelock import ReadWriteLock, Timeout

from config.tournaments import TOURNAMENT_ADMISSION_WAIT
from tournament.cache import AdmissionCacheSyncError, TournamentCache
from utils.exceptions import ExceptionToResponse
from utils.resource_scope import retain_resource

cache = TournamentCache()


class TournamentBusy(ExceptionToResponse):
    def __init__(self):
        super().__init__('tournament', 'busy', status_code=409)


def ensure_admission_open(tournament_id, user_id=None):
    if cache.admission_paused(tournament_id, user_id):
        raise TournamentBusy()


@contextmanager
def admission_lock(tournament_id, *, user_id=None, exclusive=False, wait=TOURNAMENT_ADMISSION_WAIT):
    directory = Path(getattr(settings, 'TOURNAMENT_LOCK_DIRECTORY', settings.BASE_DIR / 'runtime' / 'tournaments'))
    directory.mkdir(parents=True, exist_ok=True)
    name = str(tournament_id) if user_id is None else f'{tournament_id}.user-{user_id}'
    lock = ReadWriteLock(directory / f'{name}.sqlite3', is_singleton=False)
    try:
        try:
            if exclusive:
                lock.acquire_write(timeout=wait)
            else:
                # 共享读者只需等待锁内部的短暂竞争，不因同时上传而误报冲突。
                lock.acquire_read(timeout=wait)
        except Timeout:
            raise TournamentBusy() from None
        try:
            yield
        finally:
            lock.release()
    finally:
        lock.close()


@contextmanager
def tournament_admission(tournament_id, *, user_id=None, exclusive=False, wait=TOURNAMENT_ADMISSION_WAIT):
    deadline = monotonic() + wait
    with ExitStack() as stack:
        if exclusive:
            pause = stack.enter_context(cache.pause_admission(tournament_id, user_id))
            if pause is None:
                raise TournamentBusy()
            # 删除只排空该玩家；整场共享锁保证它与取消比赛不会交叉提交。
            if user_id is not None:
                stack.enter_context(admission_lock(tournament_id, wait=max(0, deadline - monotonic())))
            stack.enter_context(admission_lock(tournament_id, user_id=user_id, exclusive=True, wait=max(0, deadline - monotonic())))
            try:
                yield
            finally:
                # 即使 on_commit 抛错，数据库也可能已经提交；重新同步而非假定回滚。
                try:
                    cache.synchronize_admission(tournament_id, user_id)
                except Exception as error:
                    raise AdmissionCacheSyncError() from error
        else:
            ensure_admission_open(tournament_id, user_id)
            stack.enter_context(admission_lock(tournament_id, wait=max(0, deadline - monotonic())))
            if user_id is not None:
                stack.enter_context(admission_lock(tournament_id, user_id=user_id, wait=max(0, deadline - monotonic())))
            ensure_admission_open(tournament_id, user_id)
            yield


def retain_tournament_admission(tournament_ids, *, user_id=None):
    for tournament_id in sorted(set(tournament_ids)):
        retain_resource(('tournament', tournament_id, user_id), tournament_admission(tournament_id, user_id=user_id))
