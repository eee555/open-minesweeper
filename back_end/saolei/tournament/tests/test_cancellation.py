from datetime import timedelta
from unittest.mock import patch

from django.utils import timezone
from django_tasks_db.models import DBTaskResult

from config.text_choices import Tournament_TextChoices
from tournament.models import GSCTournament, WeeklyParticipant
from tournament.services import checkin_with_token
from tournament.tasks import task_reveal_tournament
from .base import TournamentTestCaseBase


class TestTournamentCancellation(TournamentTestCaseBase):
    def setUp(self):
        super().setUp()
        self.user.is_staff = True
        self.user.save(update_fields=['is_staff'])
        self.client.force_login(self.user)

    def test_cancellation_during_upload_does_not_wait_and_delayed_reveal_finds_the_video(self):
        self.create_cached_gsc_participant()
        cancelled_at = self.tournament.end_time + timedelta(minutes=1)
        responses = []

        def cancel_after_checkin(video, tokens):
            tournaments = checkin_with_token(video, tokens)
            self.assertEqual([tournament.id for tournament in tournaments], [self.tournament.id])
            with patch('django.utils.timezone.now', return_value=cancelled_at), self.captureOnCommitCallbacks(execute=True):
                response = self.client.post('/api/tournament/cancel', {'id': self.tournament.id})
            self.assertEqual(response.status_code, 202, response.content)
            self.assertFalse(self.tournament.videos.exists())
            self.assertIsNone(self.tournament_cache.get_tournament(self.tournament.id))
            self.assertEqual(self.tournament_cache.get_participant_list(self.user.id), [])
            responses.append(response)
            return tournaments

        with patch('tournament.signals.checkin_with_token', side_effect=cancel_after_checkin):
            video = self.create_video()
        video.refresh_from_db()
        self.assertTrue(video.ongoing_tournament)
        self.assertTrue(self.tournament.videos.filter(pk=video.pk).exists())
        task = DBTaskResult.objects.get(pk=responses[0].json()['id'])
        self.assertEqual(task.run_after, cancelled_at + timedelta(hours=1))
        with patch('django.utils.timezone.now', return_value=task.run_after), self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(task_reveal_tournament.call(self.tournament.id), 1)
        video.refresh_from_db()
        self.assertFalse(video.ongoing_tournament)

    def test_all_cancellation_endpoints_use_the_same_delay_without_draining_uploads(self):
        cancelled_at = timezone.now()
        for index, (path, status) in enumerate((('/cancel', 202), ('/validate', 200), ('/weekly/set', 200)), start=10):
            with self.subTest(path=path):
                if path == '/weekly/set':
                    tournament = self.create_weekly_tournament(start_time=cancelled_at - timedelta(hours=4), end_time=cancelled_at - timedelta(hours=1))
                else:
                    tournament = GSCTournament.objects.create(
                        order=index, _token=f'G{index:05d}', state=Tournament_TextChoices.State.NORMAL,
                        start_time=cancelled_at - timedelta(hours=4), end_time=cancelled_at - timedelta(hours=1),
                    )
                self.tournament_cache.update_tournament(tournament)
                if path == '/weekly/set':
                    participant = WeeklyParticipant.objects.create(
                        user=self.user, tournament=tournament,
                        start_time=tournament.start_time, end_time=tournament.end_time,
                    )
                    self.tournament_cache.update_participant(participant)
                else:
                    self.create_cached_gsc_participant(tournament=tournament)
                data = {'id': tournament.id}
                if path == '/validate':
                    data['valid'] = 'false'
                elif path == '/weekly/set':
                    data['state'] = Tournament_TextChoices.State.CANCELLED
                previous_tasks = set(DBTaskResult.objects.values_list('id', flat=True))
                with patch('django.utils.timezone.now', return_value=cancelled_at), self.captureOnCommitCallbacks(execute=True):
                    response = self.client.post(f'/api/tournament{path}', data)
                self.assertEqual(response.status_code, status, response.content)
                tournament.refresh_from_db()
                self.assertEqual(tournament.state, Tournament_TextChoices.State.CANCELLED)
                self.assertIsNone(self.tournament_cache.get_tournament(tournament.id))
                self.assertFalse(self.tournament_cache.has_participant(self.user.id, tournament.id))
                task = DBTaskResult.objects.filter(task_path=task_reveal_tournament.module_path).exclude(id__in=previous_tasks).get()
                self.assertEqual(task.task_path, 'tournament.tasks.task_reveal_tournament')
                self.assertEqual(task.args_kwargs['args'], [tournament.id])
                self.assertEqual(task.run_after, cancelled_at + timedelta(hours=1))

    def test_protected_window_and_terminal_states_do_not_enqueue_reveal(self):
        original_tasks = DBTaskResult.objects.count()
        for state, status in (
            (Tournament_TextChoices.State.NORMAL, 403),
            (Tournament_TextChoices.State.AWARDED, 409), (Tournament_TextChoices.State.CANCELLED, 409),
        ):
            with self.subTest(state=state):
                self.tournament.state = state
                self.tournament.save(update_fields=['state'])
                response = self.client.post('/api/tournament/cancel', {'id': self.tournament.id})
                self.assertEqual(response.status_code, status, response.content)
                self.tournament.refresh_from_db()
                self.assertEqual(self.tournament.state, state)
                self.assertEqual(DBTaskResult.objects.count(), original_tasks)

    def test_enqueue_failure_rolls_back_cancellation_and_preserves_cache(self):
        participant = self.create_cached_gsc_participant()
        cancelled_at = self.tournament.end_time + timedelta(minutes=1)
        with patch('django.utils.timezone.now', return_value=cancelled_at), patch('tournament.api.enqueue_cancelled_tournament_reveal', side_effect=RuntimeError('enqueue failed')):
            with self.assertRaisesRegex(RuntimeError, 'enqueue failed'), self.captureOnCommitCallbacks(execute=True):
                self.client.post('/api/tournament/cancel', {'id': self.tournament.id})
        self.tournament.refresh_from_db()
        self.assertEqual(self.tournament.state, Tournament_TextChoices.State.NORMAL)
        self.assertIsNotNone(self.tournament_cache.get_tournament(self.tournament.id))
        self.assertEqual([item.id for item in self.tournament_cache.get_participant_list(self.user.id)], [participant.id])
