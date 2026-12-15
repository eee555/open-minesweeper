import base64
from unittest.mock import patch

from django.conf import settings
from django.core.cache import caches
from django.test import override_settings, TestCase

from msuser.models import UserMS
from userprofile.models import UserProfile
from ..models import ExpandVideoModel, VideoModel


@override_settings(RATELIMIT_ENABLE=False)
class VideoBoardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = UserProfile.objects.create_user(username='board-owner', email='board-owner@example.com', userms=UserMS.objects.create())
        cls.other = UserProfile.objects.create_user(username='board-other', email='board-other@example.com', userms=UserMS.objects.create())
        cls.staff = UserProfile.objects.create_user(username='board-staff', email='board-staff@example.com', userms=UserMS.objects.create(), is_staff=True)
        cls.bitmap = b'\xff\x03' + b'\0' * 6
        cls.public = VideoModel.objects.create(
            player=cls.owner, video=ExpandVideoModel.objects.create(), file='unused.evf', software='e', level='b', board=cls.bitmap,
        )
        cls.private = VideoModel.objects.create(
            player=cls.owner, video=ExpandVideoModel.objects.create(), file='unused.evf', software='e', level='b', board=cls.bitmap, ongoing_tournament=True,
        )

    def board_url(self, video_id=None):
        return f'/api/video/{self.public.pk if video_id is None else video_id}/board'

    def test_returns_only_level_and_base64_bitmap_in_one_query_without_reading_files(self):
        with patch('videomanager.api.default_storage.open', side_effect=AssertionError('No replay file reads')), self.assertNumQueries(1):
            response = self.client.get(self.board_url())
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json(), {'level': 'b', 'board': base64.b64encode(self.bitmap).decode('ascii')})
        self.assertEqual(base64.b64decode(response.json()['board'], validate=True), self.bitmap)
        self.assertIn('no-store', response['Cache-Control'])

    def test_custom_levels_and_missing_historical_boards_keep_their_values(self):
        for level, bitmap in [('c2_3_2', b'\x21'), ('e', None)]:
            with self.subTest(level=level, bitmap=bitmap):
                VideoModel.objects.filter(pk=self.public.pk).update(level=level, board=bitmap)
                response = self.client.get(self.board_url())
                self.assertEqual(response.status_code, 200, response.content)
                self.assertEqual(response.json(), {'level': level, 'board': None if bitmap is None else base64.b64encode(bitmap).decode('ascii')})

    def test_public_boards_are_visible_in_every_review_state(self):
        for state in ['a', 'b', 'c', 'd']:
            with self.subTest(state=state):
                VideoModel.objects.filter(pk=self.public.pk).update(state=state)
                self.assertEqual(self.client.get(self.board_url()).status_code, 200)

    def test_unpublished_board_is_only_visible_to_its_owner_including_for_staff(self):
        for user, expected in [(None, 403), (self.other, 403), (self.staff, 403), (self.owner, 200)]:
            self.client.logout()
            if user is not None:
                self.client.force_login(user)
            with self.subTest(user=user.pk if user else None):
                response = self.client.get(self.board_url(self.private.pk))
                self.assertEqual(response.status_code, expected, response.content)
                self.assertEqual(self.client.get(self.board_url(self.private.pk + 1000)).status_code, 404)

    def test_invalid_ids_are_rejected_before_queries_and_writes_are_not_allowed(self):
        for video_id in [0, -1, 2**63, 'abc']:
            with self.subTest(video_id=video_id), self.assertNumQueries(0):
                response = self.client.get(self.board_url(video_id))
                self.assertEqual(response.status_code, 422, response.content)
        self.assertEqual(self.client.post(self.board_url()).status_code, 405)

    def test_development_cors_supports_cross_origin_get_and_preflight(self):
        origin = 'https://board-client.example'
        response = self.client.get(self.board_url(), HTTP_ORIGIN=origin)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response['Access-Control-Allow-Origin'], origin)
        response = self.client.get(self.board_url(self.private.pk), HTTP_ORIGIN=origin)
        self.assertEqual(response.status_code, 403, response.content)
        self.assertEqual(response['Access-Control-Allow-Origin'], origin)
        response = self.client.options(self.board_url(), HTTP_ORIGIN=origin, HTTP_ACCESS_CONTROL_REQUEST_METHOD='GET')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response['Access-Control-Allow-Origin'], origin)
        self.assertIn('GET', response['Access-Control-Allow-Methods'])

    @override_settings(
        RATELIMIT_ENABLE=True,
        RATELIMIT_USE_CACHE='video-board-limit-tests',
        CACHES={**settings.CACHES, 'video-board-limit-tests': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache', 'LOCATION': 'video-board-limit-tests'}},
    )
    def test_rate_limit_is_per_ip_and_resets_with_the_next_window(self):
        rate_cache = caches['video-board-limit-tests']
        rate_cache.clear()
        self.addCleanup(rate_cache.clear)
        with patch('django_ratelimit.core.time.time', return_value=1000000000):
            for _ in range(5):
                self.assertEqual(self.client.get(self.board_url(), REMOTE_ADDR='192.0.2.1').status_code, 200)
            self.assertEqual(self.client.get(self.board_url(), REMOTE_ADDR='192.0.2.1').status_code, 429)
            self.assertEqual(self.client.get(self.board_url(), REMOTE_ADDR='192.0.2.2').status_code, 200)
        with patch('django_ratelimit.core.time.time', return_value=1000000001):
            self.assertEqual(self.client.get(self.board_url(), REMOTE_ADDR='192.0.2.1').status_code, 200)
