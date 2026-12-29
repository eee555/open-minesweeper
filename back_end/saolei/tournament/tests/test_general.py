from datetime import timedelta
import json
from unittest.mock import patch

from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import Client, override_settings, SimpleTestCase
from django.utils import timezone

from config.text_choices import Tournament_TextChoices
from tournament.general.services import finish_general, restart_general_task, reweight_general
from tournament.general.utils import general_points, validate_columns, validate_result
from tournament.models import GeneralParticipant, GeneralTournament, TournamentUser
from tournament.services import refresh_tournament_user_total_fields
from utils.exceptions import ExceptionToResponse
from .base import TournamentTestCaseBase


@override_settings(RATELIMIT_ENABLE=False, BAIDU_VERIFY_SKIP=True)
class GeneralTestCase(TournamentTestCaseBase):
    def setUp(self):
        super().setUp()
        self.user.realname = 'General host'
        self.user.save(update_fields=['_realname', 'date_updated'])
        self.client.force_login(self.user)
        now = timezone.now()
        self.general = GeneralTournament.objects.create(
            name={'en': 'Custom'}, description={'en': 'Rules'}, host=self.user,
            start_time=now - timedelta(hours=4), end_time=now - timedelta(hours=1),
            row_type=[{'key': 'score', 'label': 'Score', 'type': 'number'}],
            state=Tournament_TextChoices.State.NORMAL, _token='abc12', weight=101,
        )
        self.tournament_cache.update_tournament(self.general)

    def post(self, path, data):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(f'/api/tournament/general/{path}', data=json.dumps(data), content_type='application/json')

    def config(self, **overrides):
        values = {
            'name': self.general.name, 'description': self.general.description, 'row_type': self.general.row_type,
            'start_time': self.general.start_time.isoformat(), 'end_time': self.general.end_time.isoformat(),
            'registration_mode': 'fixed', 'participant_duration': None, 'live_update': False, 'allow_arbiter': self.general.allow_arbiter,
        }
        values.update(overrides)
        return values

    def registration(self, **overrides):
        values = {
            'tournament_id': self.general.id, 'user_id': self.user.id,
            'start_time': self.general.start_time.isoformat(), 'end_time': self.general.end_time.isoformat(), 'token': 'abc12',
        }
        values.update(overrides)
        return values

    def participant(self, *, user=None, name=None, score=0, rank=None):
        with self.captureOnCommitCallbacks(execute=True):
            return GeneralParticipant.objects.create(
                tournament=self.general, user=user, display_name=name,
                start_time=self.general.start_time, end_time=self.general.end_time, token='abc12', rank_score=score, rank=rank,
            )

    def result(self, **overrides):
        values = {'tournament_id': self.general.id, 'user_id': self.user.id, 'rank': 1, 'rank_score': 5, 'row_data': {'score': {'value': 0, 'text': 'zero'}}}
        values.update(overrides)
        return values


class TestGeneral(GeneralTestCase):
    def test_supplement_is_idempotent_and_does_not_save_results(self):
        first = self.post('participant/supplement', self.registration())
        self.assertEqual(first.status_code, 200, first.content)
        self.assertNotIn('rank', first.json())
        self.assertNotIn('row_data', first.json())
        self.assertEqual(first.json()['display_name'], '')
        self.assertIsNone(GeneralParticipant.objects.get(pk=first.json()['id']).display_name)
        self.assertTrue(self.tournament_cache.has_participant(self.user.id, self.general.id))
        self.assertTrue(TournamentUser.objects.filter(user=self.user).exists())
        repeated = self.post('participant/supplement', self.registration(token='other'))
        self.assertEqual(repeated.json()['id'], first.json()['id'])
        self.assertEqual(repeated.json()['token'], 'abc12')
        self.assertEqual(self.post('participant/supplement', self.registration(rank=1)).status_code, 422)
        self.assertEqual(self.post('participant/supplement', self.registration(start_time=timezone.now().isoformat())).status_code, 422)

    def test_external_names_are_case_sensitive_and_not_trimmed(self):
        first = self.post('participant/supplement', self.registration(user_id=None, display_name='Alice'))
        again = self.post('participant/supplement', self.registration(user_id=None, display_name='Alice'))
        lower = self.post('participant/supplement', self.registration(user_id=None, display_name='alice'))
        for response in (first, again, lower):
            self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(first.json()['user_id'], 0)
        self.assertEqual(first.json()['id'], again.json()['id'])
        self.assertNotEqual(first.json()['id'], lower.json()['id'])
        for name in ('', ' ', ' Alice', 'Alice ', 'a' * 101):
            with self.subTest(name=name):
                self.assertEqual(self.post('participant/supplement', self.registration(user_id=None, display_name=name)).status_code, 422)
        self.assertEqual(self.post('participant/supplement', self.registration(display_name='Override')).status_code, 422)

    def test_external_name_uniqueness_is_enforced_by_database_per_tournament(self):
        self.participant(name='Alice')
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.participant(name='Alice')
        other = GeneralTournament.objects.create(
            name={'en': 'Other'}, description={'en': 'Rules'}, host=self.user,
            start_time=self.general.start_time, end_time=self.general.end_time,
        )
        participant = GeneralParticipant.objects.create(tournament=other, display_name='Alice')
        self.assertEqual(participant.display_name, 'Alice')

    def test_null_names_allow_multiple_site_users_without_weakening_user_uniqueness(self):
        other = self.create_user('other_general_player')
        for user in (self.user, other):
            participant = self.participant(user=user)
            self.assertIsNone(participant.display_name)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.participant(user=self.user)

    def test_results_only_replace_existing_score_fields_and_never_award(self):
        self.assertEqual(self.post('results', self.result()).status_code, 404)
        participant = self.participant(user=self.user)
        response = self.post('results', self.result())
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['display_name'], '')
        self.assertEqual(self.post('results', self.result(row_data={})).status_code, 200)
        participant.refresh_from_db()
        self.assertEqual(participant.row_data, {})
        self.assertEqual(participant.rank_score, 5)
        self.assertEqual(TournamentUser.objects.get(user=self.user).score_total, 0)
        public = Client().get('/api/tournament/participants', {'tournament_id': self.general.id}).json()[0]
        self.assertEqual(public['display_name'], '')
        self.assertFalse({'rank', 'rank_score', 'row_data'}.intersection(public))
        for score in (None, -1, 65536, 1.5, '1', True):
            with self.subTest(score=score):
                self.assertEqual(self.post('results', self.result(rank_score=score)).status_code, 422)
        self.assertEqual(self.post('results', self.result(start_time=timezone.now().isoformat())).status_code, 422)

    def test_results_visibility_and_fixed_early_registration(self):
        self.general.end_time = timezone.now() + timedelta(hours=2)
        self.general.start_time = timezone.now() + timedelta(hours=1)
        self.general.allow_arbiter = True
        with self.captureOnCommitCallbacks(execute=True):
            self.general.save(update_fields=['start_time', 'end_time', 'allow_arbiter'])
        registered = self.post('participant', {'tournament_id': self.general.id})
        self.assertEqual(registered.status_code, 200, registered.content)
        self.assertEqual(registered.json()['token'], '')
        self.assertEqual(self.client.get('/api/tournament/general/results', {'tournament_id': self.general.id}).status_code, 403)
        self.general.live_update = True
        self.general.save(update_fields=['live_update'])
        self.assertEqual(self.client.get('/api/tournament/general/results', {'tournament_id': self.general.id}).status_code, 200)
        self.assertEqual(Client().get('/api/tournament/general/results', {'tournament_id': self.general.id}).status_code, 403)
        response = self.post('participant/identifier', {'tournament_id': self.general.id, 'identifier': 'earlyabc12'})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()['category'], 'registration_closed')

    def test_window_registration_caps_at_end_and_cannot_extend(self):
        now = timezone.now()
        self.general.registration_mode = 'window'
        self.general.participant_duration = timedelta(hours=2)
        self.general.end_time = now + timedelta(minutes=10)
        self.general.save(update_fields=['registration_mode', 'participant_duration', 'end_time'])
        first = self.post('participant', {'tournament_id': self.general.id})
        self.assertEqual(first.status_code, 200, first.content)
        again = self.post('participant', {'tournament_id': self.general.id})
        self.assertEqual(first.json(), again.json())
        participant = GeneralParticipant.objects.get(pk=first.json()['id'])
        self.assertEqual(participant.end_time, self.general.end_time)
        self.assertGreaterEqual(participant.start_time, now)
        self.assertEqual(len(participant.token), 5)

    def test_award_ceils_and_reweight_uses_current_weight_and_preserves_raw_scores(self):
        participant = self.participant(user=self.user, score=1, rank=1)
        self.participant(name='External', score=2, rank=1)
        self.participant(name='Unsubmitted')
        response = self.post('award', {'tournament_id': self.general.id})
        self.assertEqual(response.status_code, 202, response.content)
        task_id = response.json()['id']
        with self.captureOnCommitCallbacks(execute=True):
            finish_general(self.general.id, task_id)
            finish_general(self.general.id, task_id)
        self.assertEqual(TournamentUser.objects.get(user=self.user).general_total, 34)
        participant.refresh_from_db()
        self.assertEqual(participant.rank_score, 1)
        self.assertEqual(self.general.participants.count(), 3)
        reweight_general(self.general.id, 300)
        reweight_general(self.general.id, 200)
        reweight_general(self.general.id, 200)
        user = TournamentUser.objects.get(user=self.user)
        self.assertEqual(user.general_total, 67)
        self.assertEqual(user.score_total, 67)
        self.assertEqual(self.post('results', self.result()).status_code, 409)
        refresh_tournament_user_total_fields()
        user.refresh_from_db()
        self.assertEqual(user.general_total, 67)
        self.assertEqual(user.score_total, 67)
        self.assertFalse(self.tournament_cache.has_participant(self.user.id, self.general.id))

    def test_award_core_failure_rolls_back_points_and_requires_new_confirmation(self):
        self.participant(user=self.user, score=10, rank=1)
        response = self.post('award', {'tournament_id': self.general.id})
        with patch.object(GeneralTournament, 'save', side_effect=RuntimeError('fail')):
            with self.assertRaises(RuntimeError):
                finish_general(self.general.id, response.json()['id'])
        self.general.refresh_from_db()
        self.assertEqual(self.general.state, Tournament_TextChoices.State.NORMAL)
        self.assertEqual(TournamentUser.objects.get(user=self.user).general_total, 0)
        with self.assertRaises(ExceptionToResponse):
            restart_general_task(self.general.task, args=[self.general.id], kwargs={})

    def test_delete_normal_raw_score_does_not_revoke_points_and_awarded_delete_is_forbidden(self):
        participant = self.participant(user=self.user, score=100, rank=1)
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.delete(f'/api/tournament/general/participant/{participant.id}')
        self.assertEqual(response.status_code, 204, response.content)
        self.assertEqual(TournamentUser.objects.get(user=self.user).score_total, 0)
        participant = self.participant(user=self.user, score=100, rank=1)
        video = self.create_video(tournament_identifier=[])
        self.general.videos.add(video)
        self.assertEqual(self.client.delete(f'/api/tournament/general/participant/{participant.id}').status_code, 403)
        self.general.videos.clear()
        self.general.state = Tournament_TextChoices.State.AWARDED
        self.general.save(update_fields=['state'])
        self.assertEqual(self.client.delete(f'/api/tournament/general/participant/{participant.id}').status_code, 409)
        self.assertEqual(self.client.post(f'/api/tournament/participant/{participant.id}/disqualify').status_code, 403)

    def test_user_deletion_preserves_general_identity_scores_and_cleans_cache(self):
        player = self.create_user('departing')
        participant = self.participant(user=player, score=9, rank=2)
        self.participant(name=f'已注销用户#{player.id}')
        linked = self.participant(user=self.user, name=f'已注销用户#{player.id}_1')
        user_id = player.id
        with self.captureOnCommitCallbacks(execute=True):
            player.delete()
        participant.refresh_from_db()
        self.assertIsNone(participant.user_id)
        self.assertEqual(participant.display_name, f'已注销用户#{user_id}_2')
        linked.refresh_from_db()
        self.assertEqual(linked.user_id, self.user.id)
        self.assertEqual(linked.display_name, f'已注销用户#{user_id}_1')
        self.assertEqual(participant.rank_score, 9)
        self.assertEqual(self.tournament_cache.get_participant_list(user_id), [])

    def test_cache_public_data_has_no_shared_token_and_rebuild_keeps_ended_windows(self):
        participant = self.participant(user=self.user)
        cached = self.tournament_cache.get_tournament(self.general.id)
        self.assertEqual(cached.data.name, self.general.name)
        self.assertNotIn('token', cached.data.to_dict())
        call_command('rebuild_tournament_cache', verbosity=0)
        self.assertEqual(self.tournament_cache.get_participant_list(self.user.id)[0].id, participant.id)


class GeneralValidationTests(SimpleTestCase):
    def test_integer_rounding_and_nullable_cells(self):
        self.assertEqual([general_points(1, 1, 10), general_points(5, 0, 0), general_points(6, 1, 3)], [1, 0, 2])
        columns = [{'key': 'b', 'label': '𠮷' * 20, 'type': 'boolean'}]
        validate_columns(columns)
        for data in ({}, {'b': None}, {'b': False}):
            validate_result(columns, 1, 0, data)
        with self.assertRaises(ExceptionToResponse):
            validate_result(columns, 1, 0, {'b': 0})
        with self.assertRaises(ExceptionToResponse):
            validate_columns([{'key': 'rank', 'label': 'Reserved', 'type': 'string'}])
