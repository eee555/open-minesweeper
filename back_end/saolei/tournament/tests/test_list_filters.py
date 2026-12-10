from django.utils import timezone

from config.text_choices import Tournament_TextChoices
from tournament.cache import cache, NORMAL_TOURNAMENT_CACHE_KEY
from tournament.models import GSCTournament, MiniGSCTournament, Tournament, WeeklyEffTournament, WeeklyTournament
from .base import timedelta, TournamentTestCaseBase


class TestTournamentListFilters(TournamentTestCaseBase):
    def setUp(self):
        super().setUp()
        self.addCleanup(cache.delete, NORMAL_TOURNAMENT_CACHE_KEY)
        self.tournaments = {}
        now = timezone.now()
        for index, state in enumerate(Tournament_TextChoices.State.values, start=10):
            fields = {
                'state': state,
                'start_time': now - timedelta(hours=1),
                'end_time': now + timedelta(hours=1),
            }
            tournaments = [
                GSCTournament.objects.create(order=index, **fields),
                MiniGSCTournament.objects.create(order=index, **fields),
                WeeklyTournament.objects.create(year=2026, week=index, subclass=Tournament_TextChoices.Subclass.WEEKLY, **fields),
                WeeklyEffTournament.objects.create(year=2026, week=index, subclass=Tournament_TextChoices.Subclass.WEEKLY_EFF, **fields),
                Tournament.objects.create(subclass='u', **fields),
            ]
            for tournament in tournaments:
                self.tournaments[tournament.subclass, state] = tournament
                if state == Tournament_TextChoices.State.NORMAL and tournament.subclass != 'u':
                    self.tournament_cache.update_tournament(tournament)

    def test_subclass_and_state_filters_accept_multiple_values(self):
        response = self.client.get('/api/tournament/get_list', {
            'subclass': ['g', 'm'],
            'state': ['n', 'a'],
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            {item['id'] for item in response.json()},
            {
                self.tournament.id,
                self.tournaments['g', 'n'].id, self.tournaments['g', 'a'].id,
                self.tournaments['m', 'n'].id, self.tournaments['m', 'a'].id,
            },
        )
        self.assertTrue(all('order' in item['data'] for item in response.json()))

    def test_each_subclass_filters_database_results(self):
        for subclass in ['g', 'm', 'w', 'e', 'u']:
            with self.subTest(subclass=subclass):
                response = self.client.get('/api/tournament/get_list', {
                    'category': 'awarded', 'subclass': subclass,
                })
                self.assertEqual(response.status_code, 200)
                self.assertEqual([item['id'] for item in response.json()], [self.tournaments[subclass, 'a'].id])

    def test_state_filters_intersect_with_category(self):
        pending = self.client.get('/api/tournament/get_list', {
            'category': 'other', 'subclass': 'w', 'state': 'p',
        })
        cancelled = self.client.get('/api/tournament/get_list', {
            'category': 'other', 'state': 'c',
        })
        conflicting = self.client.get('/api/tournament/get_list', {
            'category': 'awarded', 'state': 'n',
        })

        self.assertEqual(pending.status_code, 200)
        self.assertEqual([item['id'] for item in pending.json()], [self.tournaments['w', 'p'].id])
        self.assertEqual(cancelled.status_code, 200)
        self.assertEqual({item['state'] for item in cancelled.json()}, {'c'})
        self.assertEqual(len(cancelled.json()), 5)
        self.assertEqual(conflicting.status_code, 200)
        self.assertEqual(conflicting.json(), [])

    def test_normal_filters_use_cache_without_database_queries(self):
        with self.assertNumQueries(0):
            selected = self.client.get('/api/tournament/get_list', {
                'category': 'normal', 'subclass': ['w', 'e'], 'state': 'n',
            })
            conflicting = self.client.get('/api/tournament/get_list', {
                'category': 'normal', 'subclass': 'g', 'state': 'a',
            })

        self.assertEqual(selected.status_code, 200)
        self.assertEqual(
            {item['id'] for item in selected.json()},
            {self.tournaments['w', 'n'].id, self.tournaments['e', 'n'].id},
        )
        self.assertEqual(conflicting.status_code, 200)
        self.assertEqual(conflicting.json(), [])
        # 清空缓存以验证接口不会回落数据库，测试结束时另由 addCleanup 清理。
        cache.delete(NORMAL_TOURNAMENT_CACHE_KEY)
        with self.assertNumQueries(0):
            empty = self.client.get('/api/tournament/get_list', {'category': 'normal', 'subclass': 'g'})
        self.assertEqual(empty.status_code, 200)
        self.assertEqual(empty.json(), [])

    def test_unknown_subclass_returns_empty_list(self):
        response = self.client.get('/api/tournament/get_list', {'subclass': 'missing'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

    def test_invalid_state_is_rejected(self):
        response = self.client.get('/api/tournament/get_list', {'state': ['n', 'invalid']})
        self.assertEqual(response.status_code, 422)
