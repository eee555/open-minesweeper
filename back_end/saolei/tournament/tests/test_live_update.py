from io import StringIO

from django.core.management import call_command
from django.test import SimpleTestCase

from config.text_choices import Tournament_TextChoices
from tournament.models import GeneralTournament, GSCTournament, MiniGSCTournament, Tournament, WeeklyEffTournament, WeeklyTournament
from .base import TournamentTestCaseBase


class TournamentLiveUpdateTests(SimpleTestCase):
    def test_only_general_stores_the_field_and_preset_tournaments_return_constants(self):
        for model in (Tournament, GSCTournament, MiniGSCTournament, WeeklyTournament, WeeklyEffTournament):
            with self.subTest(model=model.__name__):
                self.assertIs(model().live_update, model is MiniGSCTournament)
                self.assertNotIn('live_update', {field.name for field in model._meta.concrete_fields})
        self.assertIs(GeneralTournament._meta.get_field('live_update').model, GeneralTournament)
        self.assertFalse(GeneralTournament().live_update)
        self.assertTrue(GeneralTournament(live_update=True).live_update)


class TestLiveUpdateSerialization(TournamentTestCaseBase):
    def test_detail_and_cached_or_database_lists_use_each_subclass_value(self):
        values = {'start_time': self.tournament.start_time, 'end_time': self.tournament.end_time, 'state': Tournament_TextChoices.State.NORMAL}
        tournaments = [
            self.tournament,
            MiniGSCTournament.objects.create(order=1, **values),
            self.create_weekly_tournament(),
            WeeklyEffTournament.objects.create(year=2026, week=1, subclass=Tournament_TextChoices.Subclass.WEEKLY_EFF, **values),
            GeneralTournament.objects.create(name={'en': 'Custom'}, description={'en': 'Rules'}, live_update=True, **values),
        ]
        expected = {}
        for tournament in tournaments:
            expected[tournament.id] = isinstance(tournament, (MiniGSCTournament, GeneralTournament))
            self.tournament_cache.update_tournament(Tournament.objects.get(pk=tournament.id))
            response = self.client.get('/api/tournament/get', {'tournament_id': tournament.id})
            self.assertEqual(response.status_code, 200, response.content)
            self.assertIs(response.json()['live_update'], expected[tournament.id])
        for category in ('normal', 'all'):
            with self.subTest(category=category):
                response = self.client.get('/api/tournament/get_list', {'category': category})
                self.assertEqual(response.status_code, 200, response.content)
                self.assertEqual({row['id']: row['live_update'] for row in response.json()}, expected)
        call_command('rebuild_tournament_cache', stdout=StringIO())
        self.assertEqual({row.id: row.live_update for row in self.tournament_cache.get_tournament_all()}, expected)
