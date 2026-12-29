import json
from unittest.mock import patch

from django.test import override_settings, SimpleTestCase
from requests.exceptions import Timeout

from config.text_choices import Tournament_TextChoices
from tournament.general.services import validate_general_award
from tournament.general.utils import TEXT_CENSOR_MAX_BYTES, TEXT_CENSOR_OVERLAP, verify_general_text
from tournament.models import GeneralParticipant, GeneralTournament
from utils.exceptions import ExceptionToResponse
from .test_general import GeneralTestCase


class GeneralTextBatchTests(SimpleTestCase):
    def test_long_text_respects_utf8_limit_without_losing_characters(self):
        text = 'a' * 19999 + '𠮷' + '中' * 4000
        with patch('tournament.general.utils.verify_text', return_value=True) as verify:
            self.assertEqual(verify_general_text(text), text)
        chunks = [item.args[0] for item in verify.call_args_list]
        self.assertEqual(len(chunks), 2)
        self.assertTrue(all(len(chunk.encode('utf-8')) <= TEXT_CENSOR_MAX_BYTES for chunk in chunks))
        self.assertEqual(chunks[0] + chunks[1][TEXT_CENSOR_OVERLAP:], text)

    def test_overlapping_segments_keep_words_at_the_boundary_under_review(self):
        with patch('tournament.general.utils.verify_text', side_effect=lambda text: 'blocked' not in text) as verify:
            with self.assertRaises(ExceptionToResponse) as error:
                verify_general_text('a' * 19998 + 'blocked')
        self.assertEqual(verify.call_count, 2)
        self.assertEqual(error.exception.body['category'], 'illegal')


@override_settings(BAIDU_VERIFY_SKIP=False)
class TestGeneralCensorship(GeneralTestCase):
    def test_application_bundles_all_translations_and_labels_in_one_review(self):
        data = self.config(
            name={'en': 'Custom', 'es': 'Personalizado', 'zh-cn': '自定义比赛'},
            description={'en': 'Rules', 'es': 'Reglas'},
            row_type=[{'key': key, 'label': 'Result', 'type': 'string'} for key in ('first', 'second')],
        )
        with patch('tournament.general.utils.verify_text', return_value=True) as verify:
            response = self.post('new', data)
        self.assertEqual(response.status_code, 200, response.content)
        verify.assert_called_once()
        self.assertEqual(json.loads(verify.call_args.args[0]), {'name': data['name'], 'description': data['description'], 'labels': ['Result']})

    def test_rejected_application_text_does_not_create_a_tournament(self):
        count = GeneralTournament.objects.count()
        for overrides in (
            {'name': {'en': 'Custom', 'es': 'blocked'}},
            {'description': {'en': 'Rules', 'zh-cn': 'blocked'}},
            {'row_type': [{'key': 'result', 'label': 'blocked', 'type': 'string'}]},
        ):
            with self.subTest(fields=tuple(overrides)), patch('tournament.general.utils.verify_text', side_effect=lambda text: 'blocked' not in text):
                response = self.post('new', self.config(**overrides))
                self.assertEqual(response.status_code, 400, response.content)
                self.assertEqual(response.json(), {'type': 'error', 'object': 'censorship', 'category': 'illegal'})
                self.assertEqual(GeneralTournament.objects.count(), count)

    def test_pending_metadata_changes_are_checked_before_saving(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.general.state = Tournament_TextChoices.State.PENDING
            self.general.save(update_fields=['state'])
        with patch('tournament.general.utils.verify_text', return_value=False) as verify:
            response = self.post('set', {'tournament_id': self.general.id, **self.config(name={'en': 'Rejected name'})})
        self.assertEqual(response.status_code, 400)
        verify.assert_called_once()
        self.assertEqual(json.loads(verify.call_args.args[0]), {'name': {'en': 'Rejected name'}})
        self.general.refresh_from_db()
        self.assertEqual(self.general.name, {'en': 'Custom'})

    def test_column_updates_only_review_changed_text_and_rejection_preserves_database_and_cache(self):
        columns = [{'key': 'score', 'label': 'Rejected label', 'type': 'number'}]
        with patch('tournament.general.utils.verify_text', return_value=False) as verify:
            response = self.post('set', {'tournament_id': self.general.id, **self.config(row_type=columns)})
        self.assertEqual(response.status_code, 400)
        verify.assert_called_once()
        self.assertEqual(json.loads(verify.call_args.args[0]), {'labels': ['Rejected label']})
        self.general.refresh_from_db()
        self.assertEqual(self.general.row_type, [{'key': 'score', 'label': 'Score', 'type': 'number'}])
        self.assertEqual(self.tournament_cache.get_tournament(self.general.id).data.row_type, self.general.row_type)
        columns[0]['label'] = 'Approved label'
        with patch('tournament.general.utils.verify_text', return_value=True) as verify:
            response = self.post('set', {'tournament_id': self.general.id, **self.config(row_type=columns)})
        self.assertEqual(response.status_code, 200, response.content)
        verify.assert_called_once()
        self.assertEqual(json.loads(verify.call_args.args[0]), {'labels': ['Approved label']})
        self.assertEqual(self.tournament_cache.get_tournament(self.general.id).data.row_type, columns)

    def test_unchanged_text_is_not_reviewed_when_only_column_type_changes(self):
        columns = [{'key': 'score', 'label': 'Score', 'type': 'boolean'}]
        with patch('tournament.general.utils.verify_text') as verify:
            response = self.post('set', {'tournament_id': self.general.id, **self.config(row_type=columns)})
        self.assertEqual(response.status_code, 200, response.content)
        verify.assert_not_called()

    def test_external_name_rejection_and_successful_idempotent_creation(self):
        values = self.registration(user_id=None, display_name='External player')
        with patch('tournament.general.utils.verify_text', return_value=False) as verify:
            response = self.post('participant/supplement', values)
        self.assertEqual(response.status_code, 400)
        verify.assert_called_once_with('External player')
        self.assertFalse(GeneralParticipant.objects.filter(tournament=self.general).exists())
        with patch('tournament.general.utils.verify_text', return_value=True) as verify:
            response = self.post('participant/supplement', values)
            repeated = self.post('participant/supplement', {**values, 'token': 'other'})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(repeated.status_code, 200, repeated.content)
        self.assertEqual(repeated.json()['id'], response.json()['id'])
        self.assertEqual(repeated.json()['token'], values['token'])
        verify.assert_called_once_with('External player')

    def test_moderation_unavailability_blocks_new_text_without_writing(self):
        count = GeneralTournament.objects.count()
        cases = (
            ('new', self.config()),
            ('set', {'tournament_id': self.general.id, **self.config(row_type=[{'key': 'result', 'label': 'New label', 'type': 'string'}])}),
            ('participant/supplement', self.registration(user_id=None, display_name='External player')),
        )
        for path, data in cases:
            with self.subTest(path=path), patch('tournament.general.utils.verify_text', side_effect=Timeout('private upstream details')):
                response = self.post(path, data)
                self.assertEqual(response.status_code, 503, response.content)
                self.assertEqual(response.json(), {'type': 'error', 'object': 'censorship', 'category': 'unknown'})
                self.assertEqual(GeneralTournament.objects.count(), count)
                self.assertFalse(GeneralParticipant.objects.filter(tournament=self.general).exists())
                self.general.refresh_from_db()
                self.assertEqual(self.general.row_type, [{'key': 'score', 'label': 'Score', 'type': 'number'}])

    def test_site_user_registration_and_result_cells_do_not_request_moderation(self):
        with patch('tournament.general.utils.verify_text') as verify:
            response = self.post('participant/supplement', self.registration())
        self.assertEqual(response.status_code, 200, response.content)
        verify.assert_not_called()
        self.general.row_type = [{'key': key, 'label': key, 'type': kind} for key, kind in (('note', 'string'), ('video', 'video'), ('number', 'number'))]
        with self.captureOnCommitCallbacks(execute=True):
            self.general.save(update_fields=['row_type'])
        participant = self.participant(name='External player')
        cells = {'note': 'blocked', 'video': {'id': 123, 'text': 'blocked'}, 'number': {'value': 1, 'text': 'blocked'}}
        with patch('tournament.general.utils.verify_text', return_value=False) as verify:
            response = self.post('results', self.result(user_id=None, display_name=participant.display_name, row_data=cells))
            validate_general_award(self.general)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['row_data'], cells)
        verify.assert_not_called()
