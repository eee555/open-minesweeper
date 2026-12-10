from filelock import ReadWriteLock


def hold_lock(path, exclusive, started, entered, release):
    started.set()
    lock = ReadWriteLock(path, is_singleton=False)
    try:
        with lock.write_lock() if exclusive else lock.read_lock():
            entered.set()
            release.wait(15)
    finally:
        lock.close()
