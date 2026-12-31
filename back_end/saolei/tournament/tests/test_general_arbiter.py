from datetime import timedelta

from django.test import SimpleTestCase
from django.utils import timezone

from config.text_choices import MS_TextChoices, Tournament_TextChoices
from identifier.models import Identifier
from tournament.models import GeneralParticipant, GeneralTournament, GSCTournament, MiniGSCTournament, WeeklyEffTournament, WeeklyTournament
from .test_general import GeneralTestCase


class TournamentArbiterDefaultsTests(SimpleTestCase):
    def test_existing_tournament_types_have_constant_arbiter_support(self):
        for model, allowed in ((GSCTournament, True), (MiniGSCTournament, True), (WeeklyTournament, False), (WeeklyEffTournament, False)):
            with self.subTest(model=model):
                self.assertIs(model().allow_arbiter, allowed)
        self.assertFalse(GeneralTournament().allow_arbiter)


class TestGeneralArbiter(GeneralTestCase):
    def create_general(self, allowed):
        now = timezone.now()
        with self.captureOnCommitCallbacks(execute=True):
            return GeneralTournament.objects.create(
                name={'en': 'Arbiter setting'}, description={'en': 'Rules'}, host=self.user,
                start_time=now - timedelta(hours=1), end_time=now + timedelta(hours=1),
                state=Tournament_TextChoices.State.NORMAL, _token=f'abc{int(allowed)}x', allow_arbiter=allowed,
            )

    def create_participant(self, tournament, identifier=None):
        with self.captureOnCommitCallbacks(execute=True):
            return GeneralParticipant.objects.create(
                tournament=tournament, user=self.user, token=tournament._token,
                start_time=tournament.start_time, end_time=tournament.end_time, arbiter_identifier=identifier,
            )

    def test_registration_respects_permission_without_binding_disabled_identifiers(self):
        for allowed in (False, True):
            with self.subTest(allowed=allowed):
                tournament = self.create_general(allowed)
                participant = self.create_participant(tournament)
                text = f'Player {tournament._token}'
                response = self.post('participant/identifier', {'tournament_id': tournament.id, 'identifier': text})
                self.assertEqual(response.status_code, 200 if allowed else 403, response.content)
                participant.refresh_from_db()
                if allowed:
                    self.assertEqual(participant.arbiter_identifier.identifier, text)
                else:
                    self.assertEqual(response.json()['category'], 'arbiter_disabled')
                    self.assertIsNone(participant.arbiter_identifier_id)
                    self.assertFalse(Identifier.objects.filter(identifier=text).exists())
                self.assertEqual(self.tournament_cache.get_tournament(tournament.id).allow_arbiter, allowed)
                response = self.client.get('/api/tournament/get', {'tournament_id': tournament.id})
                self.assertEqual(response.json()['allow_arbiter'], allowed)
                rows = self.client.get('/api/tournament/get_list', {'category': 'normal'}).json()
                cached_value = next(
                    row['allow_arbiter']
                    for row in rows
                    if row['id'] == tournament.id
                )
                self.assertEqual(cached_value, allowed)

    def test_video_checkin_accepts_avf_only_when_allowed_and_keeps_token_uploads(self):
        for allowed in (False, True):
            with self.subTest(allowed=allowed):
                tournament = self.create_general(allowed)
                identifier = Identifier.objects.create(identifier=f'Player {tournament._token}', safe=True)
                self.create_participant(tournament, identifier)
                avf = self.create_video(software=MS_TextChoices.Software.AVF, identifier=identifier.identifier)
                avf.refresh_from_db()
                self.assertEqual(tournament.videos.filter(pk=avf.pk).exists(), allowed)
                self.assertEqual(avf.ongoing_tournament, allowed)
                evf = self.create_video(tournament_identifier=[tournament._token])
                self.assertTrue(tournament.videos.filter(pk=evf.pk).exists())
                self.assertTrue(evf.ongoing_tournament)

    def test_existing_video_backfill_obeys_arbiter_setting(self):
        for allowed in (False, True):
            with self.subTest(allowed=allowed):
                tournament = self.create_general(allowed)
                identifier = Identifier.objects.create(identifier=f'Player {tournament._token}', safe=True)
                avf = self.create_video(software=MS_TextChoices.Software.AVF, identifier=identifier.identifier)
                evf = self.create_video(tournament_identifier=[tournament._token])
                self.create_participant(tournament, identifier)
                self.assertEqual(tournament.videos.filter(pk=avf.pk).exists(), allowed)
                self.assertTrue(tournament.videos.filter(pk=evf.pk).exists())
                avf.refresh_from_db()
                self.assertFalse(avf.ongoing_tournament)
