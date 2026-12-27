import os
from pathlib import Path
import signal
from subprocess import run, TimeoutExpired
from unittest.mock import Mock, patch

from django.core.files.base import ContentFile
from django.test import SimpleTestCase

from config.text_choices import MS_TextChoices
from .exceptions import ExceptionToResponse
from .parser import MSVideoParser, pack_board_bitmap

FIXTURES = Path(__file__).resolve().parents[1] / 'common/test_fixtures/video_upload_ranking'
FRONTEND_FIXTURES = Path(__file__).resolve().parents[3] / 'front_end/cypress/fixtures'


class VibiterParserTests(SimpleTestCase):
    def test_real_versions_keep_their_software_mode_and_metadata_in_both_entry_points(self):
        cases = [
            ('0.1.1_E_49.236_174_Anonymous.evf', 'Vibiter 0.1.1', 'e', 49236, 174, 'Anonymous', MS_TextChoices.State.OFFICIAL),
            ('0.2.0_B_1.149_5_Anonymous.evf', 'Vibiter 0.2.0', 'b', 1148, 5, 'Rudeus', MS_TextChoices.State.OFFICIAL),
            ('0.2.1_E_43.325_151_Anonymous.evf', 'Vibiter 0.2.1', 'e', 43324, 151, 'Rudeus', MS_TextChoices.State.OFFICIAL),
            ('0.2.2_E_47.483_154_Anonymous.evf', 'Vibiter 0.2.2', 'e', 47483, 154, 'Rudeus', MS_TextChoices.State.OFFICIAL),
            ('0.3.0_B_3.551_14_Anonymous.evf', 'Vibiter 0.3.0', 'b', 3550, 14, 'Pu Tian Yi(Hu Bei)', MS_TextChoices.State.OFFICIAL),
            ('0.3.1_B_0.000_1_Anonymous.evf', 'Vibiter 0.3.1', 'b', 0, 1, 'HZM', MS_TextChoices.State.PLAIN),
            ('0.5.0_B_2.091_13_Anonymous.evf', 'Vibiter 0.5.0', 'b', 2091, 13, 'Pu Tian Yi(Hu Bei)', MS_TextChoices.State.OFFICIAL),
            ('0.5.1_I_14.376_67_Anonymous.evf', 'Vibiter 0.5.1', 'i', 14376, 67, 'Pu Tian Yi(Hu Bei)', MS_TextChoices.State.OFFICIAL),
        ]
        for name, version, level, timems, bv, identifier, state in cases:
            for metadata_only in [False, True]:
                with self.subTest(name=name, metadata_only=metadata_only):
                    file = ContentFile((FRONTEND_FIXTURES / name).read_bytes(), name='renamed.evf')
                    if metadata_only:
                        result = MSVideoParser.parse_video_metadata(file, skip_pluck=True)
                    else:
                        result = vars(MSVideoParser(file, skip_pluck=True))
                    self.assertEqual(result['software'], MS_TextChoices.Software.VIBITER)
                    self.assertEqual(result['version'], version)
                    self.assertEqual(result['mode'], '00')
                    self.assertEqual(result['level'], level)
                    self.assertEqual(result['timems'], timems)
                    self.assertEqual(result['bv'], bv)
                    self.assertEqual(result['identifier'], identifier)
                    self.assertEqual(result['state'], state)

    def test_isolated_parser_preserves_vibiter_metadata(self):
        for name in ['0.2.2_E_47.483_154_Anonymous.evf', '0.3.1_B_0.000_1_Anonymous.evf']:
            with self.subTest(name=name):
                file = ContentFile((FRONTEND_FIXTURES / name).read_bytes(), name=name)
                expected = MSVideoParser(file)
                actual = MSVideoParser(file, isolate=True)
                self.assertEqual(vars(actual), vars(expected))


class LegacyVideoParserTests(SimpleTestCase):
    def test_existing_formats_keep_their_review_states_in_both_entry_points(self):
        cases = [
            ('Exp_FL_35.09_3BV=132_3BVs=3.76_Pu Tian Yi(Hu Bei).avf', MS_TextChoices.Software.AVF, MS_TextChoices.State.OFFICIAL),
            ('Lin_Jin_Fan_Exp_60.623bv207.mvf', MS_TextChoices.Software.MVF, MS_TextChoices.State.PLAIN),
            ('3819-Time-1616-NF-9469-32-20151031.rmv', MS_TextChoices.Software.RMV, MS_TextChoices.State.OFFICIAL),
        ]
        for name, software, state in cases:
            for metadata_only in [False, True]:
                with self.subTest(name=name, metadata_only=metadata_only):
                    file = ContentFile((FRONTEND_FIXTURES / name).read_bytes(), name=name)
                    parser_method = MSVideoParser.parse_video_metadata if metadata_only else MSVideoParser
                    result = parser_method(file, skip_pluck=True)
                    self.assertEqual(result['software'] if metadata_only else result.software, software)
                    self.assertEqual(result['state'] if metadata_only else result.state, state)


def abort_parser_process(command, **kwargs):
    # Linux CI 使用真正的 SIGABRT；Windows 用立即退出避免系统崩溃对话框。
    script = (
        'import os\n'
        'if os.name == "posix":\n'
        '    import resource\n'
        '    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))\n'
        '    os.abort()\n'
        'os._exit(134)\n'
    )
    return run([command[0], '-X', 'faulthandler', '-c', script], **kwargs)


class BoardBitmapTests(SimpleTestCase):
    def test_row_major_lsb_first_packing(self):
        board = [
            [-1, 0, 1, -1],
            [2, -1, 3, 4],
            [-1, 5, 6, -1],
        ]
        self.assertEqual(pack_board_bitmap(board), b'\x29\x09')

    def test_marks_all_mines_without_neighbor_numbers(self):
        self.assertEqual(pack_board_bitmap([[-1, 8], [7, -1]]), b'\x09')

    def test_rejects_empty_and_ragged_boards(self):
        for board in ([], [[]], [[-1, 0], [-1]], [[0, 1], [2]]):
            with self.subTest(board=board), self.assertRaises(ExceptionToResponse) as error:
                pack_board_bitmap(board)
            self.assertEqual(error.exception.body, {'type': 'error', 'object': 'file', 'category': 'level'})

    def test_parser_stores_packed_board_from_native_board(self):
        video = Mock(is_completed=True, level=3, mode=10, software='Arbiter 0.52.3', end_time=0, player_identifier='', race_identifier='', board=[[-1, 8], [7, -1]])
        video.is_valid.return_value = 0
        with patch('utils.parser.MSVideoParser.read_file', return_value=(video, MS_TextChoices.Software.EVF)), patch('utils.parser.calculate_pluck_from_video', return_value=None):
            parser = MSVideoParser(ContentFile(b'replay', name='replay.evf'))
        self.assertEqual(parser.board, b'\x09')


class SkipPluckParserTests(SimpleTestCase):
    def test_skip_pluck_avoids_expensive_analysis_in_both_entry_points(self):
        for metadata_only in [False, True]:
            with self.subTest(metadata_only=metadata_only):
                video = Mock(is_completed=True, level=3, mode=10, software='Arbiter 0.52.3', player_identifier='', race_identifier='', end_time=0, board=[[-1]])
                video.is_valid.return_value = 0
                parser_method = MSVideoParser.parse_video_metadata if metadata_only else MSVideoParser
                read_path = 'utils.parser.create_video_from_data' if metadata_only else 'utils.parser.MSVideoParser.read_file'
                with patch(read_path, return_value=(video, MS_TextChoices.Software.EVF)), patch('utils.parser.calculate_pluck_from_video') as pluck:
                    result = parser_method(ContentFile(b'replay', name='replay'), skip_pluck=True)
                pluck.assert_not_called()
                self.assertIsNone(result['pluck'] if metadata_only else result.pluck)
                self.assertIsNone(result['ebspw'] if metadata_only else result.ebspw)
                self.assertIsNone(result['etpw'] if metadata_only else result.etpw)

    def test_isolated_skip_pluck_preserves_metadata_and_null_pluck(self):
        name = 'expert_personal.evf'
        file = ContentFile((FIXTURES / name).read_bytes(), name=name)
        parser = MSVideoParser(file, isolate=True, skip_pluck=True)
        self.assertIsNone(parser.pluck)
        self.assertIsNone(parser.ebspw)
        self.assertIsNone(parser.etpw)
        self.assertEqual(sum(byte.bit_count() for byte in parser.board), 99)


class ExpectedWinMetricsParserTests(SimpleTestCase):
    def test_both_entry_points_preserve_zero_and_reject_nonfinite_or_negative_expectations(self):
        cases = [(123.5, 35.25, 123.5, 35.25), (0.0, 0.0, 0.0, 0.0), (float('inf'), float('nan'), None, None), (-1.0, float('-inf'), None, None)]
        for metadata_only in [False, True]:
            for ebspw, etpw, expected_bbv, expected_time in cases:
                with self.subTest(metadata_only=metadata_only, ebspw=ebspw, etpw=etpw):
                    video = Mock(is_completed=True, level=3, mode=0, software='test', player_identifier='', race_identifier='', end_time=0, board=[[-1]], expected_bbbv_solved_per_win=ebspw, expected_time_per_win=etpw)
                    video.is_valid.return_value = 0
                    parser_method = MSVideoParser.parse_video_metadata if metadata_only else MSVideoParser
                    read_path = 'utils.parser.create_video_from_data' if metadata_only else 'utils.parser.MSVideoParser.read_file'
                    with patch(read_path, return_value=(video, MS_TextChoices.Software.EVF)), patch('utils.parser.calculate_pluck_from_video', return_value=0.0):
                        result = parser_method(ContentFile(b'replay', name='replay.evf'))
                    self.assertEqual(result['ebspw'] if metadata_only else result.ebspw, expected_bbv)
                    self.assertEqual(result['etpw'] if metadata_only else result.etpw, expected_time)


class IncompleteVideoParserTests(SimpleTestCase):
    def test_both_parser_entry_points_normalize_modes_by_file_format(self):
        for metadata_only in [False, True]:
            for software in MS_TextChoices.Software:
                with self.subTest(metadata_only=metadata_only, software=software):
                    video = Mock(is_completed=True, level=3, mode=10, software='Arbiter 0.52.3', player_identifier='player', race_identifier='', end_time=0, board=[[-1]])
                    video.is_valid.return_value = 0
                    parser_method = MSVideoParser.parse_video_metadata if metadata_only else MSVideoParser
                    read_path = 'utils.parser.create_video_from_data' if metadata_only else 'utils.parser.MSVideoParser.read_file'
                    with patch(read_path, return_value=(video, software)), patch('utils.parser.calculate_pluck_from_video', return_value=None) as pluck:
                        result = parser_method(ContentFile(b'replay', name='replay'))
                    expected = (
                        '10'
                        if software in (MS_TextChoices.Software.EVF, MS_TextChoices.Software.VIBITER)
                        else '00'
                    )
                    self.assertEqual(result['mode'] if metadata_only else result.mode, expected)
                    self.assertEqual(result['version'] if metadata_only else result.version, video.software)
                    pluck.assert_called_once_with(video, MS_TextChoices.Level.BEGINNER, expected)

    def test_incomplete_video_is_rejected_before_review_or_feature_analysis(self):
        for metadata_only in [False, True]:
            with self.subTest(metadata_only=metadata_only):
                video = Mock(is_completed=False)
                video.is_valid.return_value = 0
                parser_method = MSVideoParser.parse_video_metadata if metadata_only else MSVideoParser
                read_path = 'utils.parser.create_video_from_data' if metadata_only else 'utils.parser.MSVideoParser.read_file'
                with patch(read_path, return_value=(video, MS_TextChoices.Software.EVF)):
                    with self.assertRaises(ExceptionToResponse) as error:
                        parser_method(ContentFile(b'replay', name='incomplete.evf'))

                self.assertEqual(error.exception.body, {'type': 'error', 'object': 'file', 'category': 'incomplete'})
                video.is_valid.assert_not_called()
                video.analyse_for_features.assert_not_called()


class IsolatedVideoParserTests(SimpleTestCase):
    def test_paths_and_expected_win_metrics_are_preserved_by_both_parser_entry_points(self):
        name = 'expert_personal.evf'
        file = ContentFile((FIXTURES / name).read_bytes(), name=name)
        video, _ = MSVideoParser.read_file(file)
        video.parse()
        video.analyse()
        video.current_time = 1e8
        video.analyse_for_features(['pluck'])
        expected = (video.c_path, video.e_path, video.expected_bbbv_solved_per_win, video.expected_time_per_win)
        self.assertGreater(expected[0], 0)
        self.assertGreater(expected[1], 0)
        self.assertGreater(expected[2], 0)
        self.assertGreater(expected[3], 0)

        parser = MSVideoParser(file)
        self.assertEqual((parser.cpath, parser.epath, parser.ebspw, parser.etpw), expected)
        self.assertEqual(parser.version, video.software)
        metadata = MSVideoParser.parse_video_metadata(file)
        self.assertEqual((metadata['cpath'], metadata['epath'], metadata['ebspw'], metadata['etpw']), expected)
        self.assertEqual(metadata['version'], video.software)

    def test_isolated_parser_preserves_all_fields_and_rewinds_the_original_file(self):
        for name in ['beginner_personal.evf', 'expert_personal.evf', 'custom_pluck.evf', 'standard_gsc.evf']:
            with self.subTest(name=name):
                file = ContentFile((FIXTURES / name).read_bytes(), name=name)
                expected = MSVideoParser(file)
                file.seek(5)
                actual = MSVideoParser(file, isolate=True)
                self.assertEqual(vars(actual), vars(expected))
                self.assertIs(actual.file, file)
                self.assertIs(actual.tournament_identifier, actual.tournament_identifiers)
                self.assertEqual(file.tell(), 0)

    def test_file_validation_errors_keep_their_category(self):
        for name, category in [('incomplete.evf', 'incomplete'), ('unsupported.txt', 'type')]:
            with self.subTest(name=name):
                data = (FIXTURES / name).read_bytes() if category == 'incomplete' else b'unsupported'
                with self.assertRaises(ExceptionToResponse) as error:
                    MSVideoParser(ContentFile(data, name=name), isolate=True)
                self.assertEqual(error.exception.body, {'type': 'error', 'object': 'file', 'category': category})

    def test_aborted_child_does_not_terminate_the_caller_or_prevent_the_next_parse(self):
        with patch('utils.parser.subprocess.run', side_effect=abort_parser_process):
            with self.assertLogs('utils.parser', level='ERROR') as logs, self.assertRaises(ExceptionToResponse) as error:
                MSVideoParser(ContentFile(b'crash', name='crashing.evf'), isolate=True)
        self.assertEqual(error.exception.body, {'type': 'error', 'object': 'rust', 'category': 'panic'})
        self.assertEqual(error.exception.status_code, 500)
        exit_code = -signal.SIGABRT if os.name == 'posix' else 134
        self.assertIn(f'exit_code={exit_code}', logs.output[0])
        self.assertIn('crashing.evf', logs.output[0])
        name = 'beginner_personal.evf'
        self.assertGreater(MSVideoParser(ContentFile((FIXTURES / name).read_bytes(), name=name), isolate=True).bv, 0)

    def test_timeout_is_a_parser_failure_and_does_not_reject_the_file(self):
        with patch('utils.parser.subprocess.run', side_effect=TimeoutExpired('parser', 60)):
            with self.assertLogs('utils.parser', level='ERROR'), self.assertRaises(ExceptionToResponse) as error:
                MSVideoParser(ContentFile(b'slow', name='slow.evf'), isolate=True)
        self.assertEqual(error.exception.body, {'type': 'error', 'object': 'rust', 'category': 'panic'})
        self.assertEqual(error.exception.status_code, 500)
