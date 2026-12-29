from tempfile import TemporaryDirectory
from threading import Barrier, Event, Thread
from time import monotonic, sleep
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from django.test import override_settings, SimpleTestCase
from redis.exceptions import LockNotOwnedError

from tournament.cache import AdmissionCacheSyncError, cache, TournamentCache
from tournament.locks import retain_tournament_admission, tournament_admission, TournamentBusy
from tournament.services import checkin_with_token
from utils.resource_scope import resource_scope


class TournamentAdmissionTests(SimpleTestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.settings = override_settings(TOURNAMENT_LOCK_DIRECTORY=self.directory.name)
        self.settings.enable()
        self.addCleanup(self.settings.disable)
        self.cache = TournamentCache()
        self.tournament_id = uuid4().int % 1000000000
        self.synchronize = patch.object(TournamentCache, 'synchronize_admission')
        self.synchronize.start()
        self.addCleanup(self.synchronize.stop)
        self.addCleanup(cache.delete, self.cache.admission_pause_key(self.tournament_id), self.cache.admission_pause_key(self.tournament_id, 10))

    def test_simultaneous_shared_admissions_do_not_reject_each_other(self):
        barrier = Barrier(4)
        failed = []

        def upload():
            try:
                with tournament_admission(self.tournament_id, user_id=10):
                    barrier.wait(timeout=3)
            except Exception as error:
                failed.append(error)

        threads = [Thread(target=upload) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=5)
        self.assertFalse(any(thread.is_alive() for thread in threads))
        self.assertEqual(failed, [])

    def test_waiting_cancellation_blocks_new_uploads_and_drains_admitted_uploads(self):
        entered = Event()
        failed = []

        def cancel():
            try:
                with tournament_admission(self.tournament_id, exclusive=True, wait=2):
                    entered.set()
            except Exception as error:
                failed.append(error)

        with tournament_admission(self.tournament_id, user_id=10):
            thread = Thread(target=cancel)
            thread.start()
            self.wait_for_pause()
            with self.assertRaises(TournamentBusy):
                with tournament_admission(self.tournament_id, user_id=20):
                    self.fail('New upload must not overtake cancellation')
            with tournament_admission(self.tournament_id + 1, user_id=10):
                pass
            self.assertFalse(entered.is_set())
        thread.join(timeout=2)
        self.assertFalse(thread.is_alive())
        self.assertEqual(failed, [])
        self.assertTrue(entered.is_set())
        self.assertFalse(self.cache.admission_paused(self.tournament_id))

    def wait_for_pause(self, user_id=None):
        deadline = monotonic() + 2
        while not self.cache.admission_paused(self.tournament_id, user_id) and monotonic() < deadline:
            sleep(0.001)
        self.assertTrue(self.cache.admission_paused(self.tournament_id, user_id))

    def test_deletion_pauses_only_target_user_and_waits_for_their_upload(self):
        entered = Event()
        failed = []

        def delete():
            try:
                with tournament_admission(self.tournament_id, user_id=10, exclusive=True, wait=2):
                    entered.set()
            except Exception as error:
                failed.append(error)

        with tournament_admission(self.tournament_id, user_id=10):
            thread = Thread(target=delete)
            thread.start()
            self.wait_for_pause(10)
            with self.assertRaises(TournamentBusy):
                with tournament_admission(self.tournament_id, user_id=10):
                    self.fail('Target user is paused')
            with tournament_admission(self.tournament_id, user_id=20):
                pass
            with tournament_admission(self.tournament_id + 1, user_id=10):
                pass
            self.assertFalse(entered.is_set())
        thread.join(timeout=3)
        self.assertFalse(thread.is_alive())
        self.assertEqual(failed, [])
        self.assertTrue(entered.is_set())
        self.assertFalse(self.cache.admission_paused(self.tournament_id, 10))

    def test_business_failure_resumes_admission_but_sync_failure_stays_closed_until_rebuilt(self):
        with self.assertRaisesRegex(ValueError, 'has videos'):
            with tournament_admission(self.tournament_id, user_id=10, exclusive=True):
                raise ValueError('has videos')
        self.assertFalse(self.cache.admission_paused(self.tournament_id, 10))
        with patch.object(TournamentCache, 'synchronize_admission', side_effect=RuntimeError('cache unavailable')):
            with self.assertRaises(AdmissionCacheSyncError):
                with tournament_admission(self.tournament_id, user_id=10, exclusive=True):
                    pass
        self.assertEqual(cache.ttl(self.cache.admission_pause_key(self.tournament_id, 10)), -1)
        with self.assertRaises(TournamentBusy):
            with tournament_admission(self.tournament_id, user_id=10):
                pass
        with self.cache.pause_admission(self.tournament_id):
            self.cache.clear_failed_admission_pauses()
            self.assertTrue(self.cache.admission_paused(self.tournament_id))
        self.assertFalse(self.cache.admission_paused(self.tournament_id, 10))

    def test_renewal_failure_preserves_a_failure_pause_even_when_the_lease_is_still_owned(self):
        key = self.cache.admission_pause_key(self.tournament_id, 10)
        for body_fails in (False, True):
            with self.subTest(body_fails=body_fails):
                lease = cache.lock(key, timeout=60, thread_local=False)
                renewed = Event()

                def fail_renewal(*args, renewed=renewed, **kwargs):
                    renewed.set()
                    raise RuntimeError('renewal failed')

                error = ValueError if body_fails else RuntimeError
                message = 'has videos' if body_fails else 'ownership lost'
                with patch('tournament.cache.cache.lock', return_value=lease), patch.object(lease, 'extend', side_effect=fail_renewal), patch('tournament.cache.TOURNAMENT_MANAGEMENT_TIMEOUT', 0.01):
                    with self.assertLogs('tournament', level='ERROR'), self.assertRaisesRegex(error, message):
                        with self.cache.pause_admission(self.tournament_id, 10):
                            self.assertTrue(renewed.wait(timeout=2))
                            self.assertTrue(lease.owned())
                            if body_fails:
                                raise ValueError('has videos')
                self.assertEqual(cache.get(key), b'failed')
                self.assertEqual(cache.ttl(key), -1)
                with self.assertRaises(TournamentBusy):
                    with tournament_admission(self.tournament_id, user_id=10):
                        self.fail('Renewal failure must keep the target user paused')
                with tournament_admission(self.tournament_id, user_id=20):
                    pass
                self.cache.clear_failed_admission_pauses()

    def test_lost_or_replaced_pause_lease_is_fenced_until_cache_rebuild(self):
        key = self.cache.admission_pause_key(self.tournament_id, 10)
        for replaced in (False, True):
            with self.subTest(replaced=replaced):
                replacement = None
                with self.assertRaisesRegex(RuntimeError, 'ownership lost'):
                    with self.cache.pause_admission(self.tournament_id, 10) as lease:
                        cache.delete(key)
                        if replaced:
                            replacement = cache.lock(key, timeout=60, thread_local=False)
                            self.assertTrue(replacement.acquire(blocking=False))
                self.assertEqual(cache.get(key), b'failed')
                self.assertEqual(cache.ttl(key), -1)
                with self.assertRaises(LockNotOwnedError):
                    lease.release()
                if replacement is not None:
                    with self.assertRaises(LockNotOwnedError):
                        replacement.release()
                self.assertEqual(cache.get(key), b'failed')
                with self.cache.pause_admission(self.tournament_id, 10) as blocked:
                    self.assertIsNone(blocked)
                self.cache.clear_failed_admission_pauses()
                self.assertFalse(self.cache.admission_paused(self.tournament_id, 10))

    def test_lease_cleanup_failure_keeps_admission_paused(self):
        key = self.cache.admission_pause_key(self.tournament_id, 10)
        for method in ('owned', 'release'):
            with self.subTest(method=method):
                lease = cache.lock(key, timeout=60, thread_local=False)
                with patch('tournament.cache.cache.lock', return_value=lease), patch.object(lease, method, side_effect=RuntimeError('cleanup failed')):
                    with self.assertRaisesRegex(RuntimeError, 'cleanup failed'):
                        with self.cache.pause_admission(self.tournament_id, 10):
                            pass
                self.assertEqual(cache.get(key), b'failed')
                self.assertEqual(cache.ttl(key), -1)
                cache.delete(key)

    def test_nested_scopes_retain_admission_and_timeout_restores_uploads(self):
        with resource_scope():
            with resource_scope():
                retain_tournament_admission([self.tournament_id + 1, self.tournament_id, self.tournament_id], user_id=10)
            with self.assertRaises(TournamentBusy):
                with tournament_admission(self.tournament_id, exclusive=True, wait=0.02):
                    pass
            with tournament_admission(self.tournament_id):
                pass
        with tournament_admission(self.tournament_id, exclusive=True):
            pass

    def test_removed_registration_during_admission_is_not_downgraded_to_ordinary_upload(self):
        participant = SimpleNamespace(tournament=self.tournament_id)
        video = SimpleNamespace(player_id=10, ongoing_tournament=False)
        with patch.object(TournamentCache, 'checkin_token', side_effect=[[participant], []]):
            with resource_scope(), self.assertRaises(TournamentBusy):
                checkin_with_token(video, ['token'])
        self.assertFalse(video.ongoing_tournament)

    def test_multi_tournament_failure_releases_previously_acquired_admission(self):
        participants = [SimpleNamespace(tournament=self.tournament_id), SimpleNamespace(tournament=self.tournament_id + 1)]
        video = SimpleNamespace(player_id=10, ongoing_tournament=False)
        with self.cache.pause_admission(self.tournament_id + 1):
            with patch.object(TournamentCache, 'checkin_token', return_value=participants):
                with self.assertRaises(TournamentBusy):
                    with resource_scope():
                        checkin_with_token(video, ['token'])
            with tournament_admission(self.tournament_id, exclusive=True, wait=0.1):
                pass
        self.assertFalse(video.ongoing_tournament)
