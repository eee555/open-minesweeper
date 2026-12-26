from datetime import datetime, timedelta, timezone as datetime_timezone
from unittest.mock import patch

from django.test import Client, override_settings, TestCase
from django.utils import timezone

from accountlink.models import AccountGitHub, AccountLinkQueue
from userprofile.models import UserProfile
from .. import cache, services
from ..clients import MediaFetchError, MediaMetadata
from ..models import Media, UserMedia
from ..utils import MediaFormat, MediaStatus


"""作品页 API 回归：查询、归属核验、降级边界、管理员审核与 CSRF。"""


REFERENCE = datetime(2026, 1, 1, tzinfo=datetime_timezone.utc)


TARGET = datetime(2026, 2, 1, tzinfo=datetime_timezone.utc)


@override_settings(RATELIMIT_ENABLE=False)
class MediaApiTests(TestCase):
    def setUp(self):
        cache.clear_rankings()
        cache.set_hot_reference(REFERENCE)
        self.user = UserProfile.objects.create_user(
            username='media-api-user', password='test-password', email='media-api-user@example.com',
        )
        UserProfile.objects.filter(pk=self.user.pk).update(date_joined=timezone.now() - timedelta(days=10))
        self.user.refresh_from_db()
        self.staff = UserProfile.objects.create_user(
            username='media-api-staff', password='test-password', email='media-api-staff@example.com', is_staff=True,
        )
        self.superuser = UserProfile.objects.create_user(
            username='media-api-super', password='test-password', email='media-api-super@example.com', is_superuser=True,
        )
        self.staff_client = Client()
        self.staff_client.force_login(self.staff)
        self.client.force_login(self.user)
        # 缓存同步现在就在请求路径完成；只需固定空表时的 T_db 兜底基准。
        patcher = patch.object(cache, 'default_hot_reference', return_value=REFERENCE)
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        cache.clear_rankings()

    def _create_media(self, suffix='BV1xx411c7mD', **kwargs):
        return services.create_media(
            self.user, media_format=MediaFormat.B_V, suffix=suffix, title='test title',
            created_at=timezone.now() - timedelta(days=1), language='', **kwargs,
        )

    def _bind(self, identifier='42', user=None, verified=True, platform='B'):
        return AccountLinkQueue.objects.create(
            platform=platform, identifier=identifier, userprofile=user or self.user, verified=verified,
        )

    def _metadata(self, author_id='42'):
        return MediaMetadata(title='auto title', created_at=timezone.now() - timedelta(days=2), author_id=author_id)

    def _submit(self, suffix='BV1xx411c7mD', media_format=MediaFormat.B_V):
        return self.client.post(
            '/api/media/submit',
            {'format': media_format, 'suffix': suffix, 'language': ''},
            content_type='application/json',
        )

    def test_works_and_user_ranking(self):
        media = self._create_media()
        for _ in range(3):
            services.like_media(self.user, media.pk)
        services.verify_media(media.pk, self.staff.pk)
        response = self.client.get('/api/media/works?sort=hot')
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertFalse(body['has_more'])
        self.assertEqual(body['items'][0]['id'], media.pk)
        self.assertEqual(body['items'][0]['suffix'], media.suffix)
        self.assertNotIn('url', body['items'][0])
        self.assertNotIn('embed_url', body['items'][0])
        self.assertIn('hot_now', body['items'][0])
        self.assertNotIn('external_author_id', body['items'][0])
        user_rank = self.client.get('/api/media/user-ranking?sort=likes')
        self.assertEqual(user_rank.status_code, 200, user_rank.content)
        self.assertEqual(user_rank.json()['items'][0]['user_id'], self.user.pk)
        self.assertEqual(user_rank.json()['items'][0]['likes'], 3)

    def test_submission_languages_default_by_platform_and_accept_overrides(self):
        self._bind()
        self._bind(platform='c')
        for index, (media_format, language, expected) in enumerate((
            ('B_v', None, 'zh-cn'), ('B_a', '', 'zh-cn'), ('c_p', '  ', 'zh-cn'),
            ('B_v', 'en', 'en'), ('B_v', 'es', 'es'), ('B_v', '日本語', '日本語'),
        )):
            payload = {'format': media_format, 'suffix': f'BV1xx411c7m{index}' if media_format == 'B_v' else str(index + 1)}
            if language is not None:
                payload['language'] = language
            with self.subTest(media_format=media_format, language=language):
                with patch('media.clients.fetch_media_metadata_optional', return_value=self._metadata()):
                    response = self.client.post('/api/media/submit', payload, content_type='application/json')
                self.assertEqual(response.status_code, 200, response.content)
                self.assertEqual(response.json()['language'], expected)

    def test_user_ranking_exposes_redis_reference(self):
        media = self._create_media()
        services.verify_media(media.pk, self.staff.pk)
        cache.set_hot_reference(TARGET)
        user_rank = self.client.get('/api/media/user-ranking?sort=hot')
        self.assertEqual(user_rank.status_code, 200, user_rank.content)
        self.assertEqual(datetime.fromisoformat(user_rank.json()['anchor']), TARGET)

    def test_latest_pending_and_detailbatch(self):
        verified = self._create_media('BV1verified001')
        services.verify_media(verified.pk, self.staff.pk)
        pending = self._create_media('BV1pending0001')
        latest = self.client.get('/api/media/latest')
        self.assertEqual(latest.status_code, 200, latest.content)
        self.assertEqual([item['id'] for item in latest.json()['items']], [verified.pk])
        pending_body = self.client.get('/api/media/pending')
        self.assertEqual(pending_body.status_code, 200, pending_body.content)
        self.assertEqual([item['id'] for item in pending_body.json()['items']], [pending.pk])
        detail = self.client.get(f'/api/media/detailbatch?ids={verified.pk},{pending.pk}')
        self.assertEqual(detail.status_code, 200, detail.content)
        self.assertEqual(len(detail.json()), 2)
        self.assertEqual(self.client.get('/api/media/detailbatch?ids=abc').status_code, 400)

    def test_query_and_user_page_show_rejected(self):
        media = self._create_media()
        services.reject_media(media.pk, self.staff.pk, 'not minesweeper related')
        query = self.client.get('/api/media/query/icontains?value=test&field=title')
        self.assertEqual(query.status_code, 200, query.content)
        self.assertEqual(query.json()['total'], 1)
        self.assertEqual(query.json()['items'][0]['status'], MediaStatus.REJECTED)
        page = self.client.get(f'/api/media/user/{self.user.pk}?pageSize=20')
        self.assertEqual(page.status_code, 200, page.content)
        item = page.json()['items'][0]
        self.assertEqual(item['reject_reason'], 'not minesweeper related')
        self.assertEqual(item['rejected_by'], self.staff.pk)
        self.assertEqual(self.client.get('/api/media/query/nope?value=x').status_code, 400)

    def test_me_requires_login_and_returns_zero_defaults(self):
        self.client.logout()
        self.assertEqual(self.client.get('/api/media/me').status_code, 403)
        self.client.force_login(self.user)
        response = self.client.get('/api/media/me')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertGreaterEqual(response.json()['balance'], 9)
        self.assertEqual(response.json()['likes_sent'], 0)
        self.assertEqual(response.json()['daily_likes_used'], 0)
        self.assertFalse(UserMedia.objects.filter(pk=self.user.pk).exists())

    def test_submit_requires_verified_link(self):
        self._bind('42', verified=False)
        with patch('media.clients.fetch_media_metadata_optional', return_value=self._metadata()):
            response = self._submit()
        self.assertEqual(response.status_code, 403, response.content)
        self.assertFalse(Media.objects.exists())

    def test_submit_success_and_author_mismatch(self):
        self._bind('42')
        with patch('media.clients.fetch_media_metadata_optional', return_value=self._metadata('999')):
            mismatch = self._submit()
        self.assertEqual(mismatch.status_code, 403, mismatch.content)
        with patch('media.clients.fetch_media_metadata_optional', return_value=self._metadata('42')):
            success = self._submit()
        self.assertEqual(success.status_code, 200, success.content)
        body = success.json()
        self.assertEqual(body['title'], 'auto title')
        self.assertFalse(body['metadata_pending'])
        self.assertNotIn('external_author_id', body)

    def test_submit_degraded_and_structural_error(self):
        self._bind('42')
        with patch('media.clients.fetch_media_metadata_optional', return_value=None):
            degraded = self._submit()
        self.assertEqual(degraded.status_code, 200, degraded.content)
        self.assertEqual(degraded.json()['title'], '')
        self.assertTrue(degraded.json()['metadata_pending'])
        with patch('media.clients.fetch_media_metadata_optional', side_effect=MediaFetchError('parse_error', 502)):
            rejected = self._submit('BV1xx411c7mE')
        self.assertEqual(rejected.status_code, 502, rejected.content)
        self.assertFalse(Media.objects.filter(suffix='BV1xx411c7mE').exists())

    def test_github_submission_uses_source_id_and_checks_owner(self):
        self._bind(platform='g')
        AccountGitHub.objects.create(id=42, parent=self.user)
        for media_format, locator, duplicate_locator, source_id in (
            (MediaFormat.G_R, f'https://github.com/{"o" * 39}/{"r" * 100}', 'renamed/project', '1296269'),
            (MediaFormat.G_G, 'https://gist.github.com/old-owner/00ABC', 'renamed/00abc', '00abc'),
        ):
            metadata = self._metadata()._replace(source_id=source_id)
            with self.subTest(media_format=media_format):
                with patch('media.clients.fetch_media_metadata', return_value=metadata._replace(author_id='99')):
                    self.assertEqual(self._submit(locator, media_format).status_code, 403)
                with patch('media.clients.fetch_media_metadata', return_value=metadata):
                    response = self._submit(locator, media_format)
                    duplicate = self._submit(duplicate_locator, media_format)
                self.assertEqual(response.status_code, 200, response.content)
                self.assertEqual(response.json()['suffix'], source_id)
                self.assertEqual(response.json()['language'], 'en')
                self.assertEqual(response.json()['status'], MediaStatus.PENDING)
                self.assertFalse(response.json()['metadata_pending'])
                self.assertNotIn('url', response.json())
                self.assertNotIn('embed_url', response.json())
                self.assertEqual(duplicate.status_code, 409)
                self.assertEqual(Media.objects.filter(format=media_format).count(), 1)

    def test_github_fetch_failure_never_creates_degraded_media(self):
        self._bind(platform='g')
        AccountGitHub.objects.create(id=42, parent=self.user)
        for media_format, locator in ((MediaFormat.G_R, 'owner/project'), (MediaFormat.G_G, '00abc')):
            for category, status_code in (('timeout', 504), ('upstream_error', 502), ('response_too_large', 400)):
                with self.subTest(media_format=media_format, category=category):
                    with patch('media.clients.fetch_media_metadata', side_effect=MediaFetchError(category, status_code)):
                        response = self._submit(locator, media_format)
                    self.assertEqual(response.status_code, status_code)
                    self.assertEqual(response.json()['detail'], category)
                    self.assertFalse(Media.objects.exists())

    def test_github_binding_is_rechecked_after_fetch(self):
        self._bind(platform='g')

        def unlinked_during_fetch(*args):
            AccountGitHub.objects.filter(parent=self.user).delete()
            return self._metadata()._replace(source_id='00abc')

        for media_format, locator in ((MediaFormat.G_R, 'owner/project'), (MediaFormat.G_G, '00abc')):
            AccountGitHub.objects.create(id=42, parent=self.user)
            with self.subTest(media_format=media_format):
                with patch('media.clients.fetch_media_metadata', side_effect=unlinked_during_fetch):
                    response = self._submit(locator, media_format)
                self.assertEqual(response.status_code, 403)
                self.assertFalse(Media.objects.exists())

    def test_gist_submission_requires_both_account_and_verified_queue(self):
        link = self._bind(platform='g')
        metadata = self._metadata()._replace(source_id='00abc')
        with patch('media.clients.fetch_media_metadata', return_value=metadata):
            self.assertEqual(self._submit('00abc', MediaFormat.G_G).status_code, 403)
            AccountGitHub.objects.create(id=42, parent=self.user)
            link.verified = False
            link.save(update_fields=['verified'])
            self.assertEqual(self._submit('00abc', MediaFormat.G_G).status_code, 403)
        self.assertFalse(Media.objects.exists())

    def test_submit_duplicate_returns_409(self):
        self._bind('42')
        self._create_media()
        with patch('media.clients.fetch_media_metadata_optional', return_value=self._metadata()):
            response = self._submit()
        self.assertEqual(response.status_code, 409, response.content)

    def test_submit_normalizes_numeric_suffix(self):
        self._bind('42')
        with patch('media.clients.fetch_media_metadata_optional', return_value=self._metadata()):
            first = self._submit('01646742', MediaFormat.B_A)
            second = self._submit('1646742', MediaFormat.B_A)
        self.assertEqual(first.status_code, 200, first.content)
        self.assertEqual(second.status_code, 409, second.content)
        self.assertEqual(Media.objects.filter(format=MediaFormat.B_A).count(), 1)
        self.assertEqual(Media.objects.get(format=MediaFormat.B_A).suffix, '1646742')

    def test_submit_rejects_unknown_format_or_mismatched_suffix(self):
        self._bind('42')
        with patch('media.clients.fetch_media_metadata_optional', return_value=self._metadata()):
            unknown = self.client.post(
                '/api/media/submit',
                {'format': 'B_o', 'suffix': '9786', 'language': ''},
                content_type='application/json',
            )
            mismatch = self.client.post(
                '/api/media/submit',
                {'format': MediaFormat.B_V, 'suffix': 'https://www.bilibili.com/read/cv1646742', 'language': ''},
                content_type='application/json',
            )
        self.assertEqual(unknown.status_code, 400, unknown.content)
        self.assertEqual(mismatch.status_code, 400, mismatch.content)
        self.assertFalse(Media.objects.exists())

    def test_like_endpoint(self):
        media = self._create_media()
        response = self.client.post('/api/media/like', {'media_id': media.pk}, content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['likes'], 1)
        self.assertEqual(response.json()['status'], MediaStatus.PENDING)
        self.assertEqual(response.json()['daily_likes_used'], 1)
        counted = self.client.post('/api/media/like', {'media_id': media.pk, 'count': 5}, content_type='application/json')
        self.assertEqual(counted.status_code, 200, counted.content)
        self.assertEqual(counted.json()['likes'], 2)

    def test_like_daily_limit_returns_429(self):
        UserProfile.objects.filter(pk=self.user.pk).update(date_joined=timezone.now() - timedelta(days=30))
        self.user.refresh_from_db()
        media = self._create_media()
        for _ in range(10):
            liked = self.client.post('/api/media/like', {'media_id': media.pk}, content_type='application/json')
            self.assertEqual(liked.status_code, 200, liked.content)
        self.assertEqual(liked.json()['daily_likes_used'], 10)
        limited = self.client.post('/api/media/like', {'media_id': media.pk}, content_type='application/json')
        self.assertEqual(limited.status_code, 429, limited.content)
        self.assertEqual(UserMedia.objects.get(pk=self.user.pk).daily_likes, 10)

    def test_two_level_bans(self):
        self._bind('42')
        UserMedia.objects.create(user=self.user, banned=True)
        with patch('media.clients.fetch_media_metadata_optional', return_value=None):
            self.assertEqual(self._submit().status_code, 403)
        self.assertEqual(self.client.get('/api/media/works').status_code, 200)
        media = self._create_media('BV1banned00001')
        self.assertEqual(self.client.post('/api/media/like', {'media_id': media.pk}, content_type='application/json').status_code, 200)
        UserProfile.objects.filter(pk=self.user.pk).update(is_banned=True)
        self.assertEqual(self.client.post('/api/media/like', {'media_id': media.pk}, content_type='application/json').status_code, 403)

    def test_admin_verify_normal_submission_needs_no_external_author_id(self):
        """投稿时已核对上游作者归属，审核只提交 id；任何信息修改字段都显式拒绝。"""
        url = '/api/media/admin/verify'
        media = self._create_media()
        response = self.staff_client.post(url, {'id': media.pk}, content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        media.refresh_from_db()
        self.assertEqual(media.status, MediaStatus.VERIFIED)
        self.assertEqual(media.title, 'test title')
        self.assertFalse(media.metadata_pending)
        self.assertNotIn('external_author_id', response.json())
        untouched = self._create_media('BV1untouch01')
        for extra in ({'title': 'admin edit'}, {'created_at': REFERENCE.isoformat()}, {'external_author_id': '42'}):
            with self.subTest(extra=extra):
                response = self.staff_client.post(url, {'id': untouched.pk, **extra}, content_type='application/json')
                self.assertEqual(response.status_code, 400, response.content)
        untouched.refresh_from_db()
        self.assertEqual(untouched.status, MediaStatus.PENDING)
        self.assertEqual(untouched.title, 'test title')

    def test_admin_verify_degraded_checks_link_without_persisting_id(self):
        media = services.create_media(
            self.user, media_format=MediaFormat.B_V, suffix='BV1degraded001', language='', metadata_pending=True,
        )
        url = '/api/media/admin/verify'
        payload = {'id': media.pk, 'title': 'manual title', 'external_author_id': '42'}
        self.assertEqual(self.staff_client.post(url, payload, content_type='application/json').status_code, 403)
        self._bind('7')
        self.assertEqual(self.staff_client.post(url, payload, content_type='application/json').status_code, 403)
        self._bind('42')
        self.assertEqual(self.staff_client.post(url, {'id': media.pk, 'external_author_id': '42'}, content_type='application/json').status_code, 400)
        self.assertEqual(self.staff_client.post(url, {'id': media.pk, 'title': 'manual title'}, content_type='application/json').status_code, 400)
        media.refresh_from_db()
        self.assertEqual(media.status, MediaStatus.PENDING)
        response = self.staff_client.post(url, payload, content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        media.refresh_from_db()
        self.assertEqual(media.status, MediaStatus.VERIFIED)
        self.assertEqual(media.title, 'manual title')
        self.assertFalse(media.metadata_pending)
        self.assertNotIn('external_author_id', response.json())

    def test_admin_reject_reopen_ban_edit(self):
        media = self._create_media()
        for _ in range(2):
            services.like_media(self.user, media.pk)
        response = self.staff_client.post('/api/media/admin/reject', {'id': media.pk, 'reason': 'not minesweeper'}, content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        media.refresh_from_db()
        self.assertEqual(media.status, MediaStatus.REJECTED)
        self.assertEqual(media.likes, 0)
        self.assertEqual(response.json()['reject_reason'], 'not minesweeper')
        response = self.staff_client.post('/api/media/admin/reopen', {'id': media.pk}, content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['status'], MediaStatus.PENDING)
        self.assertEqual(self.staff_client.post('/api/media/admin/ban', {'user_id': self.user.pk}, content_type='application/json').status_code, 200)
        self.assertTrue(UserMedia.objects.get(pk=self.user.pk).banned)
        self.assertEqual(self.staff_client.post('/api/media/admin/unban', {'user_id': self.user.pk}, content_type='application/json').status_code, 200)
        self.assertFalse(UserMedia.objects.get(pk=self.user.pk).banned)
        degraded = services.create_media(
            self.user, media_format=MediaFormat.B_V, suffix='BV1edit000001', language='', metadata_pending=True,
        )
        response = self.staff_client.post('/api/media/admin/edit', {'id': degraded.pk, 'title': 'edited'}, content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        degraded.refresh_from_db()
        self.assertEqual(degraded.title, 'edited')

    def test_admin_edit_only_accepts_degraded_metadata_corrections(self):
        """管理员只能给降级投稿补录元数据；改 URL / format / suffix 与改正常投稿一律拒绝。"""
        url = '/api/media/admin/edit'
        verified = self._create_media('BV1verified002')
        services.verify_media(verified.pk, self.staff.pk)
        self.assertEqual(self.staff_client.post(url, {'id': verified.pk, 'title': 'x'}, content_type='application/json').status_code, 409)
        normal = self._create_media('BV1normal0002')
        self.assertEqual(self.staff_client.post(url, {'id': normal.pk, 'title': 'x'}, content_type='application/json').status_code, 400)
        degraded = services.create_media(
            self.user, media_format=MediaFormat.B_V, suffix='BV1degraded002', language='', metadata_pending=True,
        )
        payload = {'id': degraded.pk, 'title': 'manual title', 'language': 'zh', 'created_at': REFERENCE.isoformat()}
        response = self.staff_client.post(url, payload, content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        degraded.refresh_from_db()
        self.assertEqual(degraded.title, 'manual title')
        self.assertEqual(degraded.language, 'zh')
        self.assertEqual(degraded.created_at, REFERENCE)
        for forbidden in ('url', 'format', 'suffix'):
            with self.subTest(field=forbidden):
                response = self.staff_client.post(url, {'id': degraded.pk, forbidden: 'https://example.test/changed'}, content_type='application/json')
                self.assertIn(response.status_code, (400, 422), response.content)
        degraded.refresh_from_db()
        self.assertEqual(degraded.format, MediaFormat.B_V)
        self.assertEqual(degraded.suffix, 'BV1degraded002')

    def test_admin_delete_requires_superuser(self):
        media = self._create_media()
        services.verify_media(media.pk, self.staff.pk)
        self.assertEqual(self.staff_client.post('/api/media/admin/delete', {'id': media.pk}, content_type='application/json').status_code, 401)
        client = Client()
        client.force_login(self.superuser)
        response = client.post('/api/media/admin/delete', {'id': media.pk}, content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(response.json()['deleted'])
        self.assertFalse(Media.objects.filter(pk=media.pk).exists())

    def test_admin_writes_require_staff(self):
        paths = (
            '/api/media/admin/verify', '/api/media/admin/reject', '/api/media/admin/reopen',
            '/api/media/admin/ban', '/api/media/admin/unban', '/api/media/admin/edit',
        )
        for path in paths:
            with self.subTest(path=path):
                self.assertEqual(self.client.post(path, {}, content_type='application/json').status_code, 403)
        self.assertEqual(self.client.get('/api/media/admin/rejected').status_code, 403)
        self.assertEqual(self.staff_client.get('/api/media/admin/rejected').status_code, 200)


@override_settings(RATELIMIT_ENABLE=False)
class MediaApiCsrfTests(TestCase):
    token_url = '/api/userprofile/admin/csrf'

    def setUp(self):
        cache.clear_rankings()
        cache.set_hot_reference(REFERENCE)
        self.user = UserProfile.objects.create_user(
            username='media-csrf-user', password='test-password', email='media-csrf-user@example.com',
        )
        self.staff = UserProfile.objects.create_user(
            username='media-csrf-staff', password='test-password', email='media-csrf-staff@example.com', is_staff=True,
        )
        self.superuser = UserProfile.objects.create_user(
            username='media-csrf-super', password='test-password', email='media-csrf-super@example.com', is_superuser=True,
        )
        self.client = Client(enforce_csrf_checks=True)
        patcher = patch.object(cache, 'default_hot_reference', return_value=REFERENCE)
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        cache.clear_rankings()

    def _token(self, user=None):
        self.client.force_login(user or self.staff)
        response = self.client.get(self.token_url)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()['csrf_token']

    def _media(self, suffix='BV1csrf000001'):
        return services.create_media(
            self.user, media_format=MediaFormat.B_V, suffix=suffix, title='csrf title',
            created_at=timezone.now() - timedelta(days=1), language='',
        )

    def test_admin_writes_reject_missing_token(self):
        self.client.force_login(self.staff)
        paths = (
            '/api/media/admin/verify', '/api/media/admin/reject', '/api/media/admin/reopen',
            '/api/media/admin/ban', '/api/media/admin/unban', '/api/media/admin/edit',
        )
        for path in paths:
            with self.subTest(path=path):
                response = self.client.post(path, {}, content_type='application/json')
                self.assertEqual(response.status_code, 403, response.content)

    def test_valid_token_runs_but_bad_token_and_cross_origin_do_not(self):
        token = self._token()
        media = self._media()
        payload = {'id': media.pk, 'reason': 'wrong'}
        response = self.client.post('/api/media/admin/reject', payload, content_type='application/json', HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 200, response.content)
        media.refresh_from_db()
        self.assertEqual(media.status, MediaStatus.REJECTED)
        other = self._media('BV1csrf000002')
        for headers in ({'HTTP_X_CSRFTOKEN': 'x' * 64}, {'HTTP_X_CSRFTOKEN': token, 'HTTP_ORIGIN': 'https://evil.invalid'}):
            with self.subTest(headers=headers):
                response = self.client.post('/api/media/admin/reject', {'id': other.pk}, content_type='application/json', **headers)
                self.assertEqual(response.status_code, 403, response.content)
        other.refresh_from_db()
        self.assertEqual(other.status, MediaStatus.PENDING)

    def test_superuser_delete_requires_csrf(self):
        media = self._media('BV1csrf000003')
        services.verify_media(media.pk, self.staff.pk)
        token = self._token(self.superuser)
        self.assertEqual(self.client.post('/api/media/admin/delete', {'id': media.pk}, content_type='application/json').status_code, 403)
        response = self.client.post('/api/media/admin/delete', {'id': media.pk}, content_type='application/json', HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertFalse(Media.objects.filter(pk=media.pk).exists())

    def test_ordinary_user_writes_keep_csrf_free_contract(self):
        self._bind()
        self.client.force_login(self.user)
        with patch('media.clients.fetch_media_metadata_optional', return_value=None):
            response = self.client.post(
                '/api/media/submit',
                {'format': MediaFormat.B_V, 'suffix': 'BV1xx411c7mD', 'language': ''},
                content_type='application/json',
            )
        self.assertEqual(response.status_code, 200, response.content)

    def _bind(self):
        AccountLinkQueue.objects.create(platform='B', identifier='42', userprofile=self.user, verified=True)
