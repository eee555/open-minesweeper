from datetime import datetime, timezone as datetime_timezone
from unittest.mock import patch

from django.test import override_settings, TestCase
from django_tasks_db.models import DBTaskResult

from config.text_choices import Tournament_TextChoices
from tournament.models import Tournament, TournamentUser, WeeklyParticipant, WeeklyTournament
from tournament.services import award_tournament_rank_scores, disqualify_participant
from tournament.weekly.tasks import _task_weekly_finish_impl
from userprofile.models import UserProfile
from ..models import MedalGrant, MedalOverrideLog
from ..services import evaluate_player, player_summary, replace_pins
from ..tasks import task_refresh_weekly_annual_medals
from ..utils import NOVICE_REALNAME, WEEKLY_ANNUAL_BEST, WEEKLY_ANNUAL_CODES, WEEKLY_ANNUAL_TOTAL


@override_settings(RATELIMIT_ENABLE=False)
class WeeklyAnnualMedalTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = UserProfile.objects.create_user(username='annual_alice', email='annual-alice@example.com')
        cls.staff = UserProfile.objects.create_user(username='annual_staff', email='annual-staff@example.com', is_staff=True)

    def tournament(self, week, *, state=Tournament_TextChoices.State.AWARDED):
        return WeeklyTournament.objects.create(
            year=2026, week=week, subclass=Tournament_TextChoices.Subclass.WEEKLY, state=state, weight=50,
            end_time=datetime.fromisocalendar(2026, week, 7).replace(tzinfo=datetime_timezone.utc),
        )

    def participant(self, tournament, user, score, rank, points):
        return WeeklyParticipant.objects.create(
            tournament=tournament, user=user, classic_score=score, rank=rank, rank_score=points,
        )

    def test_public_catalog_shows_unearned_annual_awards_as_manual(self):
        response = self.client.get('/api/medal/catalog')
        self.assertEqual(response.status_code, 200)
        rows = {item['code']: item for item in response.json() if item['code'] in WEEKLY_ANNUAL_CODES}
        self.assertEqual(set(rows), set(WEEKLY_ANNUAL_CODES))
        self.assertTrue(all(row['manual_only'] and not row['hidden'] for row in rows.values()))
        with patch('medal.api.enqueue_player_backfill'):
            response = self.client.get(f'/api/medal/players/{self.alice.id}')
        self.assertEqual(response.status_code, 200)
        items = {item['code']: item for group in response.json()['series'] for item in group['items']}
        for code in WEEKLY_ANNUAL_CODES:
            item = items[code]
            self.assertTrue(item['manual_only'])
            self.assertEqual((item['stage'], item['grant_id'], item['next_threshold']), (None, None, None))
        self.assertFalse(items[NOVICE_REALNAME]['manual_only'])
        self.assertFalse(items['ability.time.b']['manual_only'])

    def test_recalculation_and_legacy_task_preserve_existing_award_and_pin(self):
        event = self.tournament(53)
        participant = self.participant(event, self.alice, 100_000, 1, 0)
        granted_at = datetime(2027, 1, 4, tzinfo=datetime_timezone.utc)
        award = MedalGrant.objects.create(user=self.alice, definition_code=WEEKLY_ANNUAL_TOTAL, stage=1, granted_at=granted_at)
        replace_pins(self.alice, [award.pk])
        after_season = datetime(2027, 1, 5, tzinfo=datetime_timezone.utc)
        with patch('django.utils.timezone.now', return_value=after_season), self.captureOnCommitCallbacks(execute=True):
            award_tournament_rank_scores(event)
            disqualify_participant(participant.pk, tournament_id=event.pk)
        self.assertFalse(DBTaskResult.objects.filter(task_path=task_refresh_weekly_annual_medals.module_path).exists())
        evaluate_player(self.alice.pk)
        task_refresh_weekly_annual_medals.call()
        award.refresh_from_db()
        self.assertEqual(award.granted_at, granted_at)
        self.assertIsNone(award.revoked_at)
        self.assertFalse(MedalGrant.objects.filter(definition_code=WEEKLY_ANNUAL_BEST).exists())
        self.assertEqual(player_summary(self.alice.pk)['pin_ids'], [award.pk])

    def test_staff_can_grant_and_revoke_but_cannot_restore_automatic_annual_award(self):
        self.client.force_login(self.staff)
        endpoint = '/api/medal/staff/overrides'
        payload = {'user_id': self.alice.pk, 'code': WEEKLY_ANNUAL_TOTAL, 'mode': 'grant', 'reason': '年度复核', 'stage': 1, 'granted_on': '2027-01-05'}
        self.assertEqual(self.client.post(endpoint, {**payload, 'scope_key': '53'}, content_type='application/json').status_code, 400)
        first = self.client.post(endpoint, payload, content_type='application/json')
        self.assertEqual(first.status_code, 200)
        retry = self.client.post(endpoint, {**payload, 'granted_on': '2027-01-06'}, content_type='application/json')
        self.assertEqual(retry.status_code, 200)
        self.assertEqual(retry.json()['grant_id'], first.json()['grant_id'])
        award = MedalGrant.objects.get(pk=first.json()['grant_id'])
        self.assertEqual(award.granted_at.date().isoformat(), '2027-01-05')
        self.assertEqual(MedalOverrideLog.objects.filter(user=self.alice).count(), 1)
        self.assertEqual(self.client.post(endpoint, {**payload, 'mode': 'auto'}, content_type='application/json').status_code, 400)
        replace_pins(self.alice, [award.pk])
        self.assertEqual(self.client.post(endpoint, {**payload, 'mode': 'revoke'}, content_type='application/json').status_code, 200)
        award.refresh_from_db()
        self.assertIsNotNone(award.revoked_at)
        self.assertEqual(player_summary(self.alice.pk)['pin_ids'], [])

    def test_rank_score_rolls_back_when_summary_write_fails(self):
        event = self.tournament(53)
        participant = self.participant(event, self.alice, 100_000, 1, 0)
        with patch.object(TournamentUser.objects, 'bulk_update', side_effect=RuntimeError('rollback')):
            with self.assertRaisesRegex(RuntimeError, 'rollback'):
                award_tournament_rank_scores(event)
        participant.refresh_from_db()
        self.assertEqual(participant.rank_score, 0)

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
