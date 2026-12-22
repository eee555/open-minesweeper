from datetime import datetime, timedelta, timezone as datetime_timezone
from unittest.mock import patch

from django.test import Client, override_settings, TestCase
from django.utils import timezone

from accountlink.models import AccountLinkQueue, AccountZhihu
from userprofile.models import UserProfile
from ..models import Media

ARTICLE_ID = '140036646'
AUTHOR_ID = '000000000000000000000000000000ab'
PUBLISHED_AT = datetime(2020, 5, 13, tzinfo=datetime_timezone.utc)


@override_settings(RATELIMIT_ENABLE=False, SESSION_COOKIE_SECURE=False)
class ZhihuMediaApiTests(TestCase):
    def setUp(self):
        self.user = UserProfile.objects.create_user(username='zhihu-media', email='zhihu-media@example.test')
        self.staff = UserProfile.objects.create_user(username='zhihu-media-staff', email='zhihu-media-staff@example.test', is_staff=True)
        self.client = Client(enforce_csrf_checks=True)
        self.client.force_login(self.user)
        self.account = AccountZhihu.objects.create(pk=AUTHOR_ID, parent=self.user)
        self.link = AccountLinkQueue.objects.create(platform='z', identifier=AUTHOR_ID, userprofile=self.user, verified=True)

    def submit(self, **overrides):
        return self.client.post('/api/media/submit', {'format': 'z_a', 'suffix': ARTICLE_ID, **overrides}, content_type='application/json')

    def test_submission_always_needs_manual_metadata_and_never_fetches_upstream(self):
        with patch('media.api._fetch_metadata', side_effect=AssertionError('Must not fetch Zhihu articles')) as fetch:
            response = self.submit(suffix=f'https://zhuanlan.zhihu.com/p/000{ARTICLE_ID}?utm_source=share')
            self.assertEqual(response.status_code, 200, response.content)
            self.assertEqual(response.json()['language'], 'zh-cn')
            self.assertTrue(response.json()['metadata_pending'])
            for status in ('pending', 'rejected'):
                Media.objects.update(status=status)
                self.assertEqual(self.submit().status_code, 409)
            fetch.assert_not_called()
        media = Media.objects.get()
        self.assertEqual((media.title, media.suffix), ('', ARTICLE_ID))

    def test_unverified_or_orphaned_binding_cannot_submit(self):
        AccountLinkQueue.objects.filter(pk=self.link.pk).update(verified=False)
        self.assertEqual(self.submit().status_code, 403)
        AccountLinkQueue.objects.filter(pk=self.link.pk).update(verified=True)
        self.account.delete()
        self.assertEqual(self.submit().status_code, 403)
        self.assertFalse(Media.objects.exists())

    def test_manual_review_requires_csrf_title_matching_author_and_publish_time(self):
        self.assertEqual(self.submit().status_code, 200)
        media = Media.objects.get()
        self.client.force_login(self.staff)
        payload = {'id': media.pk, 'title': '手动标题', 'external_author_id': AUTHOR_ID.upper(), 'created_at': PUBLISHED_AT.isoformat()}
        self.assertEqual(self.client.post('/api/media/admin/verify', payload, content_type='application/json').status_code, 403)
        token = self.client.get('/api/userprofile/admin/csrf').json()['csrf_token']
        for override, status in (
            ({'title': ''}, 400), ({'external_author_id': 'invalid'}, 400), ({'external_author_id': '1' * 32}, 403),
            ({'created_at': None}, 400), ({'created_at': '2020-05-13T00:00:00'}, 400),
            ({'created_at': (timezone.now() + timedelta(days=1)).isoformat()}, 400),
        ):
            with self.subTest(override=override):
                response = self.client.post('/api/media/admin/verify', {**payload, **override}, content_type='application/json', HTTP_X_CSRFTOKEN=token)
                self.assertEqual(response.status_code, status, response.content)
                media.refresh_from_db()
                self.assertEqual(media.status, 'pending')
                self.assertTrue(media.metadata_pending)
        response = self.client.post('/api/media/admin/verify', payload, content_type='application/json', HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 200, response.content)
        media.refresh_from_db()
        self.assertEqual((media.status, media.title, media.created_at), ('verified', '手动标题', PUBLISHED_AT))
        self.assertFalse(media.metadata_pending)
        items = self.client.get('/api/media/works?format=z_a').json()['items']
        self.assertEqual([item['id'] for item in items], [media.pk])

    def test_review_cannot_accept_a_removed_binding(self):
        self.assertEqual(self.submit().status_code, 200)
        media = Media.objects.get()
        self.account.delete()
        self.client.force_login(self.staff)
        token = self.client.get('/api/userprofile/admin/csrf').json()['csrf_token']
        payload = {'id': media.pk, 'title': '手动标题', 'external_author_id': AUTHOR_ID, 'created_at': PUBLISHED_AT.isoformat()}
        response = self.client.post('/api/media/admin/verify', payload, content_type='application/json', HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 403)
        media.refresh_from_db()
        self.assertEqual(media.status, 'pending')
