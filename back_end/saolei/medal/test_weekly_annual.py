from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

from django.test import override_settings, TestCase

from config.text_choices import Medal_TextChoices, Tournament_TextChoices
from tournament.models import Tournament, TournamentParticipant, TournamentUser, WeeklyParticipant, WeeklyTournament
from tournament.services import award_tournament_rank_scores, disqualify_participant
from tournament.weekly.tasks import _task_weekly_finish_impl
from userprofile.models import UserProfile
from .cache import delete_player_states
from .models import MedalGrant, MedalScan
from .services import player_states, replace_pins
from .utils import WEEKLY_ANNUAL_BEST, WEEKLY_ANNUAL_CLOSE, WEEKLY_ANNUAL_TOTAL
from .weekly_annual import refresh_weekly_annual_medals


class WeeklyAnnualMedalTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = UserProfile.objects.create_user(username='annual_alice', email='annual-alice@example.com')
        cls.bob = UserProfile.objects.create_user(username='annual_bob', email='annual-bob@example.com')
        cls.other = UserProfile.objects.create_user(username='annual_other', email='annual-other@example.com')

    def tournament(self, week, *, year=2026, state=Tournament_TextChoices.State.AWARDED, tournament_format=Tournament_TextChoices.WeeklyFormat.CLASSIC):
        return WeeklyTournament.objects.create(
            year=year, week=week, subclass=Tournament_TextChoices.Subclass.WEEKLY, state=state, weight=50, tournament_format=tournament_format,
            end_time=WEEKLY_ANNUAL_CLOSE - timedelta(weeks=53 - week),
        )

    def participant(self, tournament, user, score, rank, points):
        return WeeklyParticipant.objects.create(
            tournament=tournament, user=user, classic_score=score, rank=rank, rank_score=points,
        )

    def active_awards(self):
        return set(MedalGrant.objects.filter(revoked_at__isnull=True).values_list('definition_code', 'user_id'))

    def test_waits_for_season_and_committed_rank_scores(self):
        event = self.tournament(53)
        participant = self.participant(event, self.alice, 100_000, 1, 50)
        self.participant(event, self.bob, 120_000, 100, 0)
        with patch('medal.weekly_annual.timezone.now', return_value=WEEKLY_ANNUAL_CLOSE - timedelta(seconds=1)):
            refresh_weekly_annual_medals()
        self.assertEqual(self.active_awards(), set())
        TournamentParticipant.objects.filter(pk=participant.pk).update(rank_score=0)
        with patch('medal.weekly_annual.timezone.now', return_value=WEEKLY_ANNUAL_CLOSE):
            refresh_weekly_annual_medals()
            self.assertEqual(self.active_awards(), set())
            with patch('medal.signals.task_refresh_weekly_annual_medals') as task:
                with self.captureOnCommitCallbacks(execute=False) as callbacks:
                    award_tournament_rank_scores(event)
                    task.enqueue.assert_not_called()
                self.assertIn(task.enqueue, callbacks)
            refresh_weekly_annual_medals()
        self.assertEqual(self.active_awards(), {(WEEKLY_ANNUAL_TOTAL, self.alice.id), (WEEKLY_ANNUAL_BEST, self.alice.id)})

    @override_settings(RATELIMIT_ENABLE=False)
    def test_annual_medals_are_visible_before_qualifying_players_receive_them(self):
        event = self.tournament(53)
        self.participant(event, self.alice, 100_000, 1, 50)
        annual_series = {
            WEEKLY_ANNUAL_TOTAL: Medal_TextChoices.Series.WEEKLY_ANNUAL_TOTAL,
            WEEKLY_ANNUAL_BEST: Medal_TextChoices.Series.WEEKLY_ANNUAL_BEST,
        }
        response = self.client.get('/api/medal/catalog')
        self.assertEqual(response.status_code, 200, response.content)
        entries = {item['code']: item for item in response.json() if item['code'] in annual_series}
        self.assertEqual({code: item['series'] for code, item in entries.items()}, annual_series)
        for item in entries.values():
            self.assertEqual(item['kind'], Medal_TextChoices.Kind.EVENT_PLACE)
            self.assertFalse(item['hidden'])

        def annual_items(user):
            with patch('medal.api.enqueue_player_backfill'):
                response = self.client.get(f'/api/medal/players/{user.id}')
            self.assertEqual(response.status_code, 200, response.content)
            return {item['code']: item for group in response.json()['series'] for item in group['items'] if item['code'] in annual_series}

        unearned = annual_items(self.alice)
        self.assertEqual({code: item['series'] for code, item in unearned.items()}, annual_series)
        for item in unearned.values():
            self.assertEqual(item['kind'], Medal_TextChoices.Kind.EVENT_PLACE)
            self.assertFalse(item['hidden'])
            self.assertEqual((item['stage'], item['grant_id'], item['rank'], item['tournament_id']), (None, None, None, None))
        with patch('medal.weekly_annual.timezone.now', return_value=WEEKLY_ANNUAL_CLOSE):
            refresh_weekly_annual_medals()
        awarded = annual_items(self.alice)
        self.assertEqual(awarded.keys(), annual_series.keys())
        for item in awarded.values():
            self.assertEqual((item['stage'], item['rank']), (1, 1))
            self.assertIsNotNone(item['grant_id'])
        self.assertIsNone(awarded[WEEKLY_ANNUAL_TOTAL]['tournament_id'])
        self.assertEqual(awarded[WEEKLY_ANNUAL_BEST]['tournament_id'], event.id)
        self.assertEqual(annual_items(self.bob), unearned)

    def test_staff_annual_override_requires_no_scope_and_restores_through_season_task(self):
        actor = UserProfile.objects.create_user(username='annual_staff', email='annual-staff@example.com', is_staff=True)
        self.client.force_login(actor)
        endpoint = '/api/medal/staff/overrides'
        payload = {
            'user_id': self.alice.id, 'code': WEEKLY_ANNUAL_TOTAL, 'mode': 'grant', 'reason': '年度复核',
            'stage': 1, 'granted_on': WEEKLY_ANNUAL_CLOSE.date().isoformat(),
        }
        response = self.client.post(endpoint, {**payload, 'scope_key': '53'}, content_type='application/json')
        self.assertEqual(response.status_code, 400)
        self.assertFalse(MedalGrant.objects.filter(user=self.alice, definition_code=WEEKLY_ANNUAL_TOTAL).exists())

        response = self.client.post(endpoint, payload, content_type='application/json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.active_awards(), {(WEEKLY_ANNUAL_TOTAL, self.alice.id)})

        restore = {'user_id': self.alice.id, 'code': WEEKLY_ANNUAL_TOTAL, 'mode': 'auto', 'reason': '恢复自动评定'}
        with patch('medal.api.task_refresh_weekly_annual_medals') as annual_task, patch('medal.api.enqueue_player_refresh') as player_refresh:
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.post(endpoint, restore, content_type='application/json')
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.json()['enqueued'])
                annual_task.enqueue.assert_not_called()
            annual_task.enqueue.assert_called_once_with()
            player_refresh.assert_not_called()
        self.assertEqual(self.active_awards(), set())

    def test_rank_score_rolls_back_when_summary_write_fails(self):
        event = self.tournament(53)
        participant = self.participant(event, self.alice, 100_000, 1, 0)
        with patch.object(TournamentUser.objects, 'bulk_update', side_effect=RuntimeError('rollback')):
            with self.assertRaisesRegex(RuntimeError, 'rollback'):
                award_tournament_rank_scores(event)
        participant.refresh_from_db()
        self.assertEqual(participant.rank_score, 0)

    def test_annual_enqueue_failure_does_not_skip_tournament_cache(self):
        event = self.tournament(53)
        self.participant(event, self.alice, 100_000, 1, 0)

        def fail_to_enqueue():
            raise RuntimeError('queue unavailable')

        task = SimpleNamespace(enqueue=fail_to_enqueue)
        with patch('medal.signals.task_refresh_weekly_annual_medals', task):
            with patch('medal.signals.timezone.now', return_value=WEEKLY_ANNUAL_CLOSE):
                with patch('tournament.services.cache.update_tournament_users') as publish:
                    with self.assertLogs('django.test', level='ERROR'), self.captureOnCommitCallbacks(execute=True):
                        award_tournament_rank_scores(event)
                    publish.assert_called_once()

    def test_revoking_pinned_annual_award_preserves_existing_cached_pin(self):
        first = self.tournament(1)
        last = self.tournament(53)
        removed = self.participant(first, self.alice, 100_000, 1, 0)
        self.participant(last, self.bob, 200_000, 1, 0)
        award_tournament_rank_scores(first)
        award_tournament_rank_scores(last)
        MedalScan.objects.create(user=self.alice, scanned_at=WEEKLY_ANNUAL_CLOSE)
        existing = MedalGrant.objects.create(user=self.alice, definition_code='novice.realname', stage=1, granted_at=WEEKLY_ANNUAL_CLOSE)
        self.addCleanup(delete_player_states, [self.alice.id])

        with patch('medal.weekly_annual.timezone.now', return_value=WEEKLY_ANNUAL_CLOSE):
            refresh_weekly_annual_medals()
            annual = MedalGrant.objects.get(user=self.alice, definition_code=WEEKLY_ANNUAL_BEST)
            with self.captureOnCommitCallbacks(execute=True):
                replace_pins(self.alice, [existing.id, annual.id])
            with self.assertNumQueries(0):
                self.assertEqual([grant['code'] for grant in player_states([self.alice.id])[0]['grants']], [existing.definition_code, WEEKLY_ANNUAL_BEST])
            with patch('medal.signals.task_refresh_weekly_annual_medals'):
                with self.captureOnCommitCallbacks(execute=True):
                    disqualify_participant(removed.id, tournament_id=first.id)
            with self.captureOnCommitCallbacks(execute=True):
                refresh_weekly_annual_medals()
            with self.assertNumQueries(0):
                self.assertEqual([grant['code'] for grant in player_states([self.alice.id])[0]['grants']], [existing.definition_code])

    def test_uses_season_points_and_best_valid_single_event(self):
        first = self.tournament(1)
        last = self.tournament(53)
        self.participant(first, self.alice, 150_000, 1, 50)
        self.participant(last, self.alice, 200_000, 2, 25)
        best = self.participant(last, self.bob, 100_000, 1, 50)
        self.participant(first, self.other, 780_000, 2, 25)
        self.participant(self.tournament(1, year=2027), self.other, 50_000, 1, 50)
        self.participant(self.tournament(2, state=Tournament_TextChoices.State.CANCELLED), self.other, 20_000, 1, 50)
        self.participant(self.tournament(3, tournament_format=Tournament_TextChoices.WeeklyFormat.NF), self.other, 10_000, 1, 100)
        with patch('medal.weekly_annual.timezone.now', return_value=WEEKLY_ANNUAL_CLOSE):
            refresh_weekly_annual_medals()
            with patch('medal.weekly_annual.write_stage') as write:
                refresh_weekly_annual_medals()
                write.assert_not_called()
        self.assertEqual(self.active_awards(), {(WEEKLY_ANNUAL_TOTAL, self.alice.id), (WEEKLY_ANNUAL_BEST, self.bob.id)})
        self.assertEqual(MedalGrant.objects.get(definition_code=WEEKLY_ANNUAL_TOTAL).evidence['rank_score'], 75)
        self.assertEqual(MedalGrant.objects.get(definition_code=WEEKLY_ANNUAL_BEST).participant_id, best.id)

    def test_late_cancellation_unblocks_awards_and_skips_weekly_finish(self):
        first = self.tournament(1)
        self.participant(first, self.alice, 100_000, 1, 50)
        last = self.tournament(53, state=Tournament_TextChoices.State.NORMAL)
        with patch('medal.weekly_annual.timezone.now', return_value=WEEKLY_ANNUAL_CLOSE):
            refresh_weekly_annual_medals()
            self.assertEqual(self.active_awards(), set())
            with patch('medal.signals.task_refresh_weekly_annual_medals') as task:
                with self.captureOnCommitCallbacks(execute=False) as callbacks:
                    # 取消 API 直接保存赛事父类。
                    tournament = Tournament.objects.get(pk=last.pk)
                    tournament.state = Tournament_TextChoices.State.CANCELLED
                    tournament.save(update_fields=['state'])
                self.assertIn(task.enqueue, callbacks)
            self.assertEqual(_task_weekly_finish_impl(last.pk), {'skipped': 'cancelled'})
            refresh_weekly_annual_medals()
        self.assertEqual(self.active_awards(), {(WEEKLY_ANNUAL_TOTAL, self.alice.id), (WEEKLY_ANNUAL_BEST, self.alice.id)})

    def test_cancellation_during_weekly_finish_prevents_publishing_results(self):
        event = self.tournament(53, state=Tournament_TextChoices.State.NORMAL)

        def cancel_during_ranking(tournament):
            record = Tournament.objects.get(pk=tournament.pk)
            record.state = Tournament_TextChoices.State.CANCELLED
            record.save(update_fields=['state'])
            return 0

        with patch('tournament.weekly.tasks.refresh_tournament_ranks', side_effect=cancel_during_ranking):
            with patch('tournament.weekly.tasks.reveal_videos_for_tournament') as reveal, patch('tournament.weekly.tasks.task_award_tournament') as award:
                self.assertEqual(_task_weekly_finish_impl(event.pk), {'skipped': 'cancelled'})
                reveal.assert_not_called()
                award.enqueue.assert_not_called()
        event.refresh_from_db()
        self.assertEqual(event.state, Tournament_TextChoices.State.CANCELLED)

    def test_ties_and_disqualification_reconcile_grants(self):
        first = self.tournament(1)
        last = self.tournament(53)
        removed = self.participant(first, self.bob, 100_000, 1, 0)
        self.participant(last, self.alice, 100_000, 1, 50)
        with patch('medal.weekly_annual.timezone.now', return_value=WEEKLY_ANNUAL_CLOSE):
            award_tournament_rank_scores(first)
            refresh_weekly_annual_medals()
            self.assertEqual(self.active_awards(), {
                (code, user.id) for code in (WEEKLY_ANNUAL_TOTAL, WEEKLY_ANNUAL_BEST) for user in (self.alice, self.bob)
            })
            with patch('medal.signals.task_refresh_weekly_annual_medals') as task:
                with self.captureOnCommitCallbacks(execute=False) as callbacks:
                    self.assertTrue(disqualify_participant(removed.id, tournament_id=first.id))
                self.assertIn(task.enqueue, callbacks)
            self.assertFalse(TournamentParticipant.objects.filter(pk=removed.id).exists())
            refresh_weekly_annual_medals()
        self.assertEqual(self.active_awards(), {(WEEKLY_ANNUAL_TOTAL, self.alice.id), (WEEKLY_ANNUAL_BEST, self.alice.id)})
        self.assertEqual(MedalGrant.objects.filter(user=self.bob, revoked_at__isnull=False).count(), 2)
