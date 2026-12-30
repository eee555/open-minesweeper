from datetime import timedelta
import json
from unittest.mock import patch

from django.test import Client
from django.utils import timezone
from django_tasks_db.models import DBTaskResult

from config.text_choices import Tournament_TextChoices
from tournament.general.services import finish_general, restart_general_task
from tournament.models import GeneralParticipant, GeneralTournament, TournamentUser
from .test_general import GeneralTestCase


class TestGeneralApi(GeneralTestCase):
    def staff(self):
        staff = self.create_user('general_staff')
        staff.is_staff = True
        staff.save(update_fields=['is_staff'])
        client = Client(enforce_csrf_checks=True)
        client.force_login(staff)
        token = client.get('/api/userprofile/admin/csrf').json()['csrf_token']
        return client, {'HTTP_X_CSRFTOKEN': token}

    def test_application_quota_and_protected_fields(self):
        config = self.config()
        del config['allow_arbiter']
        response = self.post('new', config)
        self.assertEqual(response.status_code, 200, response.content)
        tournament = GeneralTournament.objects.get(pk=response.json()['id'])
        self.assertEqual((tournament.state, tournament.host_id, tournament.weight), ('p', self.user.id, 0))
        self.assertFalse(tournament.allow_arbiter)
        self.assertFalse(response.json()['allow_arbiter'])
        self.assertEqual(tournament.row_type, [])
        self.assertEqual(response.json()['data']['row_type'], [])
        self.assertEqual(self.post('new', self.config()).status_code, 409)
        self.assertEqual(self.post('new', self.config(weight=100)).status_code, 422)
        self.assertEqual(self.post('new', self.config(row_type=[])).status_code, 422)
        self.assertEqual(self.post('new', self.config(start_time='2026-01-01T00:00:00')).status_code, 422)

    def test_application_fields_freeze_on_approval_even_without_participants(self):
        response = self.post('new', self.config())
        tournament_id = response.json()['id']
        start = self.general.start_time + timedelta(days=2)
        end = self.general.end_time + timedelta(days=2)
        values = self.config(
            name={'en': 'Revised', 'es': 'Revisado'}, description={'en': 'Revised rules'},
            start_time=start.isoformat(), end_time=end.isoformat(), registration_mode='window', participant_duration=7200, live_update=True, allow_arbiter=False,
        )
        response = self.post('set', {'tournament_id': tournament_id, **values})
        self.assertEqual(response.status_code, 200, response.content)
        tournament = GeneralTournament.objects.get(pk=tournament_id)
        self.assertEqual((tournament.name, tournament.description), (values['name'], values['description']))
        self.assertEqual((tournament.start_time, tournament.end_time, tournament.registration_mode, tournament.participant_duration, tournament.live_update), (start, end, 'window', timedelta(hours=2), True))
        client, headers = self.staff()
        with self.captureOnCommitCallbacks(execute=True):
            response = client.post('/api/tournament/validate', {'id': tournament_id, 'valid': True}, **headers)
        self.assertEqual(response.status_code, 200, response.content)
        tournament.refresh_from_db()
        self.assertEqual(tournament.state, Tournament_TextChoices.State.NORMAL)
        self.assertFalse(tournament.allow_arbiter)
        self.assertFalse(self.tournament_cache.get_tournament(tournament_id).allow_arbiter)
        saved = {field: getattr(tournament, field) for field in values}
        for overrides, category in (
            ({'name': {'en': 'Changed'}}, 'text_frozen'),
            ({'description': {'en': 'Changed'}}, 'text_frozen'),
            ({'start_time': (start - timedelta(hours=1)).isoformat()}, 'schedule_frozen'),
            ({'end_time': (end + timedelta(hours=1)).isoformat()}, 'schedule_frozen'),
            ({'registration_mode': 'fixed', 'participant_duration': None}, 'schedule_frozen'),
            ({'participant_duration': 3600}, 'schedule_frozen'),
            ({'live_update': False}, 'access_frozen'),
            ({'allow_arbiter': True}, 'arbiter_frozen'),
        ):
            with self.subTest(fields=tuple(overrides)):
                response = self.post('set', {'tournament_id': tournament_id, **values, **overrides})
                self.assertEqual(response.status_code, 409, response.content)
                self.assertEqual(response.json()['category'], category)
                tournament.refresh_from_db()
                self.assertEqual({field: getattr(tournament, field) for field in values}, saved)

    def test_columns_update_without_metadata_or_rewriting_existing_results(self):
        participant = self.participant(user=self.user, score=1, rank=1)
        participant.row_data = {'score': {'value': 5, 'text': 'Old'}}
        participant.save(update_fields=['row_data'])
        columns = [{'key': 'renamed', 'label': 'New', 'type': 'boolean'}]
        response = self.post('columns', {'tournament_id': self.general.id, 'row_type': columns})
        self.assertEqual(response.status_code, 200, response.content)
        self.general.refresh_from_db()
        self.assertEqual(self.general.row_type, columns)
        self.assertFalse(self.general.live_update)
        participant.refresh_from_db()
        self.assertEqual(participant.row_data, {'score': {'value': 5, 'text': 'Old'}})
        self.assertEqual(self.post('results', self.result()).status_code, 422)
        self.assertEqual(self.client.post('/api/tournament/set', {'id': self.general.id, 'start_time': timezone.now().isoformat()}).status_code, 403)

    def test_metadata_and_column_saves_cannot_overwrite_each_other(self):
        self.general.state = Tournament_TextChoices.State.PENDING
        self.general.save(update_fields=['state'])
        metadata = self.config(name={'en': 'New name'})
        columns = [{'key': 'new', 'label': 'New column', 'type': 'string'}]
        self.assertEqual(self.post('columns', {'tournament_id': self.general.id, 'row_type': columns}).status_code, 200)
        response = self.post('set', {'tournament_id': self.general.id, **metadata})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['data']['row_type'], columns)
        self.assertEqual(self.post('set', {'tournament_id': self.general.id, **metadata, 'row_type': []}).status_code, 422)
        self.assertEqual(self.post('columns', {'tournament_id': self.general.id, 'row_type': [], 'name': {'en': 'Other'}}).status_code, 422)
        response = self.post('columns', {'tournament_id': self.general.id, 'row_type': []})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['data']['name'], metadata['name'])
        self.general.refresh_from_db()
        self.assertEqual(self.general.row_type, [])
        self.assertEqual(self.general.name, metadata['name'])

    def test_columns_require_the_host_and_freeze_after_awarding_or_cancellation(self):
        values = {'tournament_id': self.general.id, 'row_type': []}
        self.assertEqual(Client().post('/api/tournament/general/columns', values, content_type='application/json').status_code, 403)
        client, headers = self.staff()
        self.assertEqual(client.post('/api/tournament/general/columns', values, content_type='application/json', **headers).status_code, 403)
        for state, status in (
            (Tournament_TextChoices.State.PENDING, 200), (Tournament_TextChoices.State.NORMAL, 200),
            (Tournament_TextChoices.State.AWARDED, 409), (Tournament_TextChoices.State.CANCELLED, 409),
        ):
            with self.subTest(state=state):
                self.general.state = state
                self.general.save(update_fields=['state'])
                response = self.post('columns', values)
                self.assertEqual(response.status_code, status, response.content)

    def test_changing_pending_tournament_to_fixed_generates_a_shared_hidden_token_on_approval(self):
        self.general.state = Tournament_TextChoices.State.PENDING
        self.general.registration_mode = 'window'
        self.general.participant_duration = timedelta(hours=2)
        self.general._token = ''
        self.general.start_time = timezone.now() + timedelta(days=1)
        self.general.end_time = self.general.start_time + timedelta(hours=3)
        with self.captureOnCommitCallbacks(execute=True):
            self.general.save(update_fields=['state', 'registration_mode', 'participant_duration', '_token', 'start_time', 'end_time'])
        response = self.post('set', {'tournament_id': self.general.id, **self.config()})
        self.assertEqual(response.status_code, 200, response.content)
        self.general.refresh_from_db()
        self.assertEqual(self.general._token, '')
        client, headers = self.staff()
        with self.captureOnCommitCallbacks(execute=True):
            response = client.post('/api/tournament/validate', {'id': self.general.id, 'valid': True}, **headers)
        self.assertEqual(response.status_code, 200, response.content)
        self.general.refresh_from_db()
        self.assertEqual(len(self.general._token), 5)
        first = self.post('participant', {'tournament_id': self.general.id})
        other = self.create_user('fixed_general_player')
        other.realname = 'Player'
        other.save(update_fields=['_realname', 'date_updated'])
        self.client.force_login(other)
        second = self.post('participant', {'tournament_id': self.general.id})
        self.assertEqual(first.status_code, 200, first.content)
        self.assertEqual(second.status_code, 200, second.content)
        self.assertEqual((first.json()['token'], second.json()['token']), ('', ''))
        self.assertEqual(set(GeneralParticipant.objects.filter(tournament=self.general).values_list('token', flat=True)), {self.general._token})

    def test_actual_request_body_limits_include_json_whitespace(self):
        self.participant(user=self.user)
        data = json.dumps(self.result())
        exact = ' ' * (16384 - len(data.encode())) + data
        response = self.client.post('/api/tournament/general/results', exact, content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        response = self.client.post('/api/tournament/general/results', ' ' + exact, content_type='application/json')
        self.assertEqual(response.status_code, 413)
        data = json.dumps({'tournament_id': self.general.id, 'row_type': []})
        exact = ' ' * (16384 - len(data.encode())) + data
        self.assertEqual(self.client.post('/api/tournament/general/columns', exact, content_type='application/json').status_code, 200)
        self.assertEqual(self.client.post('/api/tournament/general/columns', ' ' + exact, content_type='application/json').status_code, 413)
        data = json.dumps(self.config())
        exact = ' ' * (262144 - len(data.encode())) + data
        self.assertEqual(self.client.post('/api/tournament/general/new', exact, content_type='application/json').status_code, 200)
        self.assertEqual(self.client.post('/api/tournament/general/new', ' ' + exact, content_type='application/json').status_code, 413)

    def test_award_pending_blocks_writes_and_staff_cannot_replace_the_host(self):
        participant = self.participant(user=self.user, score=1, rank=1)
        requested_at = timezone.now()
        with patch('django.utils.timezone.now', return_value=requested_at):
            response = self.post('award', {'tournament_id': self.general.id})
        self.assertEqual(response.status_code, 202, response.content)
        self.assertEqual(DBTaskResult.objects.get(pk=response.json()['id']).run_after, requested_at + timedelta(hours=1))
        self.assertEqual(self.post('award', {'tournament_id': self.general.id}).status_code, 409)
        self.assertEqual(self.post('results', self.result()).status_code, 409)
        self.assertEqual(self.post('set', {'tournament_id': self.general.id, **self.config()}).status_code, 409)
        self.assertEqual(self.post('columns', {'tournament_id': self.general.id, 'row_type': []}).status_code, 409)
        self.assertEqual(self.post('participant/supplement', self.registration(user_id=None, display_name='Late entry')).status_code, 409)
        self.assertEqual(self.client.delete(f'/api/tournament/general/participant/{participant.id}').status_code, 409)
        self.assertEqual(self.client.get('/api/tournament/general/results', {'tournament_id': self.general.id}).status_code, 200)
        client, headers = self.staff()
        self.assertEqual(client.post('/api/tournament/set_staff', {'tournament_id': self.general.id, 'host_id': self.user.id}, **headers).status_code, 403)
        self.assertEqual(client.get('/api/tournament/general/results', {'tournament_id': self.general.id}).status_code, 403)

    def test_general_deletion_requires_five_full_minutes_after_the_personal_window(self):
        participant = self.participant(user=self.user)
        now = timezone.now()
        url = f'/api/tournament/general/participant/{participant.id}'
        for elapsed in (timedelta(minutes=-1), timedelta(minutes=5) - timedelta(microseconds=1), timedelta(minutes=5)):
            with self.subTest(elapsed=elapsed), patch('django.utils.timezone.now', return_value=now), self.captureOnCommitCallbacks(execute=True):
                participant.end_time = now - elapsed
                participant.save(update_fields=['end_time'])
                response = self.client.delete(url)
                self.assertEqual(response.status_code, 204 if elapsed == timedelta(minutes=5) else 403, response.content)

    def test_reweight_api_only_enqueues_and_restart_references_are_checked(self):
        self.participant(user=self.user, score=1, rank=1)
        response = self.post('award', {'tournament_id': self.general.id})
        with self.captureOnCommitCallbacks(execute=True):
            finish_general(self.general.id, response.json()['id'])
        self.general.refresh_from_db()
        old_task = self.general.task
        with self.captureOnCommitCallbacks(execute=True):
            replacement = restart_general_task(old_task, [self.general.id], {})
        self.general.refresh_from_db()
        self.assertEqual(self.general.task_id, replacement.id)
        client, headers = self.staff()
        response = client.post('/api/tournament/set_staff', {'tournament_id': self.general.id, 'weight': 200}, **headers)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertIn('status', response.json())
        self.general.refresh_from_db()
        self.assertEqual(self.general.weight, 101)
        self.assertEqual(TournamentUser.objects.get(user=self.user).general_total, 101)
        self.assertEqual(self.general.task_id, replacement.id)

    def test_exports_full_data_with_nonconsecutive_cursors_and_host_permissions(self):
        first = self.create_video(tournament_identifier=[])
        self.create_video(tournament_identifier=[])
        last = self.create_video(tournament_identifier=[])
        self.general.videos.add(first, last)
        response = self.client.get('/api/tournament/get_videos/tournament', {'tournament_id': self.general.id, 'limit': 1})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['total'], 2)
        self.assertEqual(response.json()['next_cursor'], first.id)
        self.assertEqual(response.json()['videos'][0]['video__identifier'], first.video.identifier)
        self.assertIn('left', response.json()['videos'][0])
        response = self.client.get('/api/tournament/get_videos/tournament', {'tournament_id': self.general.id, 'after_id': first.id, 'limit': 1})
        self.assertEqual(response.json()['videos'][0]['id'], last.id)
        self.assertIsNone(response.json()['next_cursor'])
        self.assertEqual(Client().get('/api/tournament/get_videos/tournament', {'tournament_id': self.general.id}).status_code, 403)
        GeneralTournament.objects.filter(pk=self.general.id).update(host=None)
        self.assertEqual(Client().get('/api/tournament/general/results', {'tournament_id': self.general.id}).status_code, 403)

    def test_only_staff_can_cancel_general_and_enqueue_delayed_reveal(self):
        self.assertEqual(self.client.post('/api/tournament/cancel', {'id': self.general.id}).status_code, 403)
        client, headers = self.staff()
        cancelled_at = timezone.now()
        with patch('django.utils.timezone.now', return_value=cancelled_at), self.captureOnCommitCallbacks(execute=True):
            response = client.post('/api/tournament/cancel', {'id': self.general.id}, **headers)
        self.assertEqual(response.status_code, 202, response.content)
        self.general.refresh_from_db()
        self.assertEqual(self.general.state, Tournament_TextChoices.State.CANCELLED)
        self.assertIsNone(self.tournament_cache.get_tournament(self.general.id))
        task = DBTaskResult.objects.get(pk=response.json()['id'])
        self.assertEqual(task.task_path, 'tournament.tasks.task_reveal_tournament')
        self.assertEqual(task.args_kwargs['args'], [self.general.id])
        self.assertEqual(task.run_after, cancelled_at + timedelta(hours=1))

    def test_empty_award_is_allowed(self):
        response = self.post('award', {'tournament_id': self.general.id})
        with self.captureOnCommitCallbacks(execute=True):
            finish_general(self.general.id, response.json()['id'])
        self.general.refresh_from_db()
        self.assertEqual(self.general.state, 'a')
        self.assertFalse(GeneralParticipant.objects.filter(tournament=self.general).exists())
