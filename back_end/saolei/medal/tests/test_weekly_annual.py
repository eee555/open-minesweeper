from datetime import datetime, timezone as datetime_timezone
from unittest.mock import patch

from django.test import override_settings, TestCase

from config.text_choices import Tournament_TextChoices
from tournament.models import WeeklyParticipant, WeeklyTournament
from tournament.services import award_tournament_rank_scores, disqualify_participant
from userprofile.models import UserProfile
from ..models import MedalGrant, MedalOverrideLog
from ..services import evaluate_player, player_summary, replace_pins
from ..utils import NOVICE_REALNAME, WEEKLY_ANNUAL_BEST, WEEKLY_ANNUAL_CODES, WEEKLY_ANNUAL_TOTAL


@override_settings(RATELIMIT_ENABLE=False)
class WeeklyAnnualMedalTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = UserProfile.objects.create_user(username='annual_alice', email='annual-alice@example.com')
        cls.staff = UserProfile.objects.create_user(username='annual_staff', email='annual-staff@example.com', is_staff=True)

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

    def test_recalculation_and_disqualification_preserve_existing_award_and_pin(self):
        event = WeeklyTournament.objects.create(
            year=2026, week=53, subclass=Tournament_TextChoices.Subclass.WEEKLY, state=Tournament_TextChoices.State.AWARDED, weight=50,
            end_time=datetime.fromisocalendar(2026, 53, 7).replace(tzinfo=datetime_timezone.utc),
        )
        participant = WeeklyParticipant.objects.create(tournament=event, user=self.alice, classic_score=100_000, rank=1)
        granted_at = datetime(2027, 1, 4, tzinfo=datetime_timezone.utc)
        award = MedalGrant.objects.create(user=self.alice, definition_code=WEEKLY_ANNUAL_TOTAL, stage=1, granted_at=granted_at)
        replace_pins(self.alice, [award.pk])
        after_season = datetime(2027, 1, 5, tzinfo=datetime_timezone.utc)
        with patch('django.utils.timezone.now', return_value=after_season), self.captureOnCommitCallbacks(execute=True):
            award_tournament_rank_scores(event)
            disqualify_participant(participant.pk, tournament_id=event.pk)
        evaluate_player(self.alice.pk)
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
