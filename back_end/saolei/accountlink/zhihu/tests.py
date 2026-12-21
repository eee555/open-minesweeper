import errno
import json
import socket
import ssl
from unittest.mock import Mock, patch
from urllib.error import URLError

from django.tasks import TaskResultStatus
from django.test import Client, override_settings, SimpleTestCase, TestCase
from django.utils import timezone
from django_tasks_db.models import DBTaskResult
from zhihu_api import ZhihuClient

from userprofile.models import UserProfile
from utils.exceptions import ExceptionToResponse
from .client import fetch_profile, zhihu_client
from .services import refresh_profile
from .tasks import enqueue_profile_refresh, task_refresh_zhihu_profile
from ..models import AccountLinkQueue, AccountZhihu
from ..services import unverify_account_link, verify_account_link
from ..utils import Platform

IDENTIFIER = '000000000000000000000000000000ab'
BASE = '/api/accountlink/zhihu'


class CurlResponse:
    def __init__(self, member, status=200):
        self.content = json.dumps(member).encode()
        self.status_code = status


class CurlSession:
    def __init__(self, member, status=200, before_response=None):
        self.member = member
        self.status = status
        self.before_response = before_response
        self.requests = []

    def get(self, url, headers, timeout):
        self.requests.append((url, dict(headers), timeout))
        if self.before_response is not None:
            self.before_response()
        return CurlResponse(self.member, self.status)


@override_settings(RATELIMIT_ENABLE=False, SESSION_COOKIE_SECURE=False, TASKS={'default': {'BACKEND': 'django_tasks_db.DatabaseBackend', 'QUEUES': ['default']}})
class ZhihuAccountTests(TestCase):
    def setUp(self):
        self.user = UserProfile.objects.create_user(username='zhihu-owner', email='owner@example.test')
        self.other = UserProfile.objects.create_user(username='zhihu-other', email='other@example.test')
        self.staff = UserProfile.objects.create_user(username='zhihu-staff', email='staff@example.test', is_staff=True)
        self.client = Client(enforce_csrf_checks=True)
        self.session = CurlSession({'id': IDENTIFIER, 'url_token': 'current-profile', 'name': '知乎昵称'})
        sdk = ZhihuClient(curl_session=self.session, reader_min_interval=0)
        factory = patch('accountlink.zhihu.client.zhihu_client', return_value=sdk)
        self.factory = factory.start()
        self.addCleanup(factory.stop)
        self.client.force_login(self.user)

    def create(self, identifier=IDENTIFIER):
        return self.client.post('/api/accountlink/create/', {'platform': 'z', 'identifier': identifier})

    def moderate(self, action='verify', identifier=IDENTIFIER, user=None):
        self.client.force_login(self.staff)
        token = self.client.get('/api/userprofile/admin/csrf').json()['csrf_token']
        return self.client.post(
            f'/api/accountlink/{action}/', {'id': (user or self.user).pk, 'platform': 'z', 'identifier': identifier},
            HTTP_X_CSRFTOKEN=token,
        )

    def bind(self):
        AccountLinkQueue.objects.create(platform='z', identifier=IDENTIFIER, userprofile=self.user)
        verify_account_link(self.user.pk, Platform.ZHIHU, IDENTIFIER, self.staff.pk)
        self.account = AccountZhihu.objects.get(pk=IDENTIFIER)

    def task_args(self):
        return enqueue_profile_refresh(IDENTIFIER, self.user.pk).args_kwargs['args']

    def test_submit_normalizes_hex_id_and_approval_does_not_wait_for_upstream(self):
        response = self.create(f' {IDENTIFIER.upper()} ')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['identifier'], IDENTIFIER)
        self.assertFalse(response.json()['verified'])
        self.assertEqual(self.create().status_code, 409)
        self.assertFalse(AccountZhihu.objects.exists())
        with self.captureOnCommitCallbacks(execute=True):
            response = self.moderate(identifier=f' {IDENTIFIER.upper()} ')
        self.assertEqual(response.status_code, 200, response.content)
        account = AccountZhihu.objects.get(pk=IDENTIFIER)
        self.assertEqual(account.name, '')
        self.assertIsNone(account.update_time)
        queued = DBTaskResult.objects.get(task_path=task_refresh_zhihu_profile.module_path)
        self.assertEqual(queued.status, TaskResultStatus.READY)
        self.assertEqual(queued.args_kwargs['args'][:2], [IDENTIFIER, self.user.pk])
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.moderate().status_code, 200)
        self.assertEqual(DBTaskResult.objects.filter(task_path=queued.task_path).count(), 1)
        self.factory.assert_not_called()
        self.user.refresh_from_db()
        self.assertFalse(self.user.verified)
        self.assertFalse(self.user.hide_realname)

    def test_invalid_ids_and_unauthorized_moderation_are_rejected(self):
        for identifier in ('a' * 31, 'a' * 33, 'g' * 32, 'name', 'https://www.zhihu.com/people/user', '１２' * 16):
            with self.subTest(identifier=identifier):
                self.assertEqual(self.create(identifier).status_code, 422)
                self.assertEqual(self.moderate(identifier=identifier).status_code, 422)
        self.client.logout()
        self.assertIn(self.create().status_code, (401, 403))
        self.client.force_login(self.user)
        self.assertEqual(self.create().status_code, 200)
        data = {'id': self.user.pk, 'platform': 'z', 'identifier': IDENTIFIER}
        self.assertEqual(self.client.post('/api/accountlink/verify/', data).status_code, 403)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.post('/api/accountlink/verify/', data).status_code, 403)
        self.assertFalse(AccountZhihu.objects.exists())

    def test_enqueue_failure_keeps_successful_binding(self):
        self.create()
        with patch('accountlink.api.enqueue_profile_refresh', side_effect=RuntimeError('Queue unavailable')):
            with self.captureOnCommitCallbacks(execute=True):
                response = self.moderate()
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(AccountZhihu.objects.filter(pk=IDENTIFIER, parent=self.user).exists())
        self.assertTrue(AccountLinkQueue.objects.get(userprofile=self.user, platform='z').verified)
        self.factory.assert_not_called()

    def test_visibility_collision_and_unlink_reapply(self):
        self.create()
        self.client.logout()
        pending = self.client.get(f'/api/accountlink/{self.user.pk}').json()
        self.assertEqual(pending['summary'], [])
        self.assertIsNone(pending['z'])
        self.moderate()
        self.client.logout()
        public = self.client.get(f'/api/accountlink/{self.user.pk}').json()
        self.assertEqual(public['z']['id'], IDENTIFIER)
        self.assertIsNone(public['z']['update_time'])
        self.assertTrue(public['summary'][0]['verified'])
        self.client.force_login(self.other)
        self.assertEqual(self.create().status_code, 200)
        self.assertEqual(self.moderate(user=self.other).status_code, 409)
        self.assertEqual(AccountZhihu.objects.get(pk=IDENTIFIER).parent_id, self.user.pk)
        self.assertEqual(self.moderate(action='unverify').status_code, 200)
        self.client.force_login(self.user)
        self.assertEqual(self.create().status_code, 200)
        self.moderate()
        self.client.force_login(self.user)
        self.assertEqual(self.client.post('/api/accountlink/delete/', {'platform': 'z'}).status_code, 200)
        self.assertFalse(AccountZhihu.objects.exists())
        self.assertEqual(self.create().status_code, 200)

    def test_different_id_cannot_replace_existing_account(self):
        self.bind()
        second = '1' * 32
        AccountLinkQueue.objects.create(platform='z', identifier=second, userprofile=self.user)
        self.assertEqual(self.moderate(identifier=second).status_code, 409)
        self.assertEqual(list(AccountZhihu.objects.values_list('pk', flat=True)), [IDENTIFIER])

    def test_profile_task_parses_real_sdk_curl_response_and_updates_optional_name(self):
        self.bind()
        result = task_refresh_zhihu_profile.call(*self.task_args())
        self.assertEqual(result['status'], 'UPDATED')
        self.account.refresh_from_db()
        self.assertEqual(self.account.name, '知乎昵称')
        self.assertEqual(self.account.url_token, 'current-profile')
        self.assertIsNotNone(self.account.update_time)
        url, headers, _ = self.session.requests[0]
        self.assertEqual(url, f'https://www.zhihu.com/api/v4/members/{IDENTIFIER}?include=id,url_token,name')
        self.assertNotIn('User-Agent', headers)
        self.session.member.update(name=None, url_token='renamed-profile')
        refresh_profile(*self.task_args())
        self.account.refresh_from_db()
        self.assertEqual(self.account.name, '')
        self.assertEqual(self.account.url_token, 'renamed-profile')

    def test_invalid_or_failed_responses_preserve_previous_profile(self):
        self.bind()
        previous_time = timezone.now()
        AccountZhihu.objects.filter(pk=IDENTIFIER).update(name='previous', url_token='previous-profile', update_time=previous_time)
        args = self.task_args()
        cases = [
            ({'id': '1' * 32, 'url_token': 'someone-else'}, 200, 'response'),
            ({'id': IDENTIFIER, 'url_token': '../bad'}, 200, 'response'),
            ({'id': IDENTIFIER, 'url_token': 'valid', 'name': 'x' * 129}, 200, 'response'),
            ({'id': IDENTIFIER}, 200, 'response'),
            ({'error': {'code': 40353, 'message': 'sensitive raw upstream body'}}, 403, 'upstream'),
            ({'message': 'sensitive raw upstream body'}, 429, 'rate_limit'),
            ({'message': 'sensitive raw upstream body'}, 503, 'upstream'),
        ]
        for member, status, category in cases:
            with self.subTest(status=status, category=category):
                self.session.member, self.session.status = member, status
                result = task_refresh_zhihu_profile.call(*args)
                self.assertEqual(result, {'type': 'error', 'object': 'zhihu', 'category': category})
                self.account.refresh_from_db()
                self.assertEqual((self.account.name, self.account.url_token, self.account.update_time), ('previous', 'previous-profile', previous_time))
        with patch.object(self.session, 'get', side_effect=TimeoutError):
            self.assertEqual(task_refresh_zhihu_profile.call(*args)['category'], 'timeout')
        with patch.object(self.session, 'get', side_effect=URLError(TimeoutError())):
            self.assertEqual(task_refresh_zhihu_profile.call(*args)['category'], 'timeout')
        self.account.refresh_from_db()
        self.assertEqual((self.account.name, self.account.url_token, self.account.update_time), ('previous', 'previous-profile', previous_time))

    def test_old_task_cannot_write_after_unlink_or_same_owner_rebind(self):
        self.bind()
        args = self.task_args()

        def rebind():
            unverify_account_link(self.user.pk, Platform.ZHIHU, IDENTIFIER)
            self.bind()

        self.session.before_response = rebind
        result = task_refresh_zhihu_profile.call(*args)
        self.assertEqual(result['category'], 'not_found')
        current = AccountZhihu.objects.get(pk=IDENTIFIER)
        self.assertEqual(current.name, '')
        self.assertIsNone(current.update_time)
        self.session.before_response = None
        new_task = enqueue_profile_refresh(IDENTIFIER, self.user.pk)
        self.assertNotEqual(new_task.args_kwargs['args'], args)
        unverify_account_link(self.user.pk, Platform.ZHIHU, IDENTIFIER)
        self.assertEqual(task_refresh_zhihu_profile.call(*new_task.args_kwargs['args'])['category'], 'not_found')
        self.assertFalse(AccountZhihu.objects.exists())

    def test_refresh_api_deduplicates_and_scopes_tasks_to_current_binding(self):
        self.bind()
        response = self.client.post(f'{BASE}/{IDENTIFIER}/refresh')
        self.assertEqual(response.status_code, 202, response.content)
        task_id = response.json()['id']
        again = self.client.post(f'{BASE}/{IDENTIFIER}/refresh')
        self.assertEqual(again.json()['id'], task_id)
        DBTaskResult.objects.filter(pk=task_id).update(status=TaskResultStatus.RUNNING)
        self.assertEqual(self.client.post(f'{BASE}/{IDENTIFIER}/refresh').json()['id'], task_id)
        self.factory.assert_not_called()
        path = f'{BASE}/tasks/{task_id}'
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(path).status_code, 403)
        self.assertEqual(self.client.post(f'{BASE}/{IDENTIFIER}/refresh').status_code, 403)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(path).status_code, 403)
        self.client.force_login(self.user)
        args = DBTaskResult.objects.get(pk=task_id).args_kwargs['args']
        result = task_refresh_zhihu_profile.call(*args)
        DBTaskResult.objects.filter(pk=task_id).update(status=TaskResultStatus.SUCCESSFUL, return_value=result)
        self.assertEqual(self.client.get(path).json()['return_value']['status'], 'UPDATED')
        DBTaskResult.objects.filter(pk=task_id).update(status=TaskResultStatus.FAILED, return_value=None)
        self.assertEqual(self.client.get(path).json(), {'id': task_id, 'status': 'FAILED', 'return_value': None})
        unverify_account_link(self.user.pk, Platform.ZHIHU, IDENTIFIER)
        self.bind()
        self.assertEqual(self.client.get(path).status_code, 404)

    def test_memorial_profile_refresh_requires_admin_csrf(self):
        self.bind()
        UserProfile.objects.filter(pk=self.user.pk).update(is_memorial=True, is_active=False, email='zhihu@accounts.invalid')
        self.client.force_login(self.staff)
        self.assertEqual(self.client.post(f'{BASE}/{IDENTIFIER}/refresh').status_code, 403)
        token = self.client.get('/api/userprofile/admin/csrf').json()['csrf_token']
        response = self.client.post(f'{BASE}/{IDENTIFIER}/refresh', HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 202, response.content)
        self.assertEqual(self.client.get(f'{BASE}/tasks/{response.json()["id"]}').status_code, 200)


class ZhihuConnectionTests(SimpleTestCase):
    def test_profile_factory_uses_browser_headers_with_real_sdk_parsing(self):
        def respond(**kwargs):
            if kwargs.get('headers'):
                return CurlResponse({'error': {'code': 40353}}, 403)
            return CurlResponse({'id': IDENTIFIER, 'url_token': 'current-profile', 'name': '知乎昵称'})

        zhihu_client.cache_clear()
        sdk = zhihu_client()
        self.addCleanup(zhihu_client.cache_clear)
        self.addCleanup(sdk._curl_session.close)
        with patch('curl_cffi.requests.Session.request', side_effect=respond) as request:
            self.assertEqual(fetch_profile(IDENTIFIER), {'name': '知乎昵称', 'url_token': 'current-profile'})
        request.assert_called_once_with(
            method='GET', url=f'https://www.zhihu.com/api/v4/members/{IDENTIFIER}?include=id,url_token,name',
            timeout=15.0, allow_redirects=False,
        )

    def test_real_sdk_api_errors_log_status_and_numeric_code_without_response_text(self):
        secret = 'https://proxy-user:proxy-password@example.test/private-response'
        for status, code, category in ((403, 40353, 'upstream'), (403, 40352, 'rate_limit'), (404, 10003, 'not_found'), (429, None, 'rate_limit'), (403, secret, 'upstream')):
            with self.subTest(status=status, code=code):
                session = CurlSession({'error': {'code': code, 'message': secret}}, status)
                sdk = ZhihuClient(curl_session=session, reader_min_interval=0)
                with patch('accountlink.zhihu.client.zhihu_client', return_value=sdk), self.assertLogs('accountlink', level='WARNING') as logs:
                    with self.assertRaises(ExceptionToResponse) as caught:
                        fetch_profile(IDENTIFIER)
                self.assertEqual(caught.exception.category, category)
                self.assertEqual(caught.exception.status_code, 429 if category == 'rate_limit' else 502)
                logged_code = code if isinstance(code, int) else None
                self.assertIn(f'status={status} code={logged_code}', logs.output[0])
                self.assertNotIn(secret, logs.output[0])

    def test_real_sdk_connection_failures_log_safe_root_causes(self):
        secret = 'https://proxy-user:proxy-password@example.test/private-response'
        certificate_error = ssl.SSLCertVerificationError(ssl.SSL_ERROR_SSL, secret)
        certificate_error.verify_code = 20
        for reason in (
            OSError(errno.ENETUNREACH, secret), socket.gaierror(socket.EAI_AGAIN, secret),
            certificate_error, ConnectionRefusedError(errno.ECONNREFUSED, secret), TimeoutError(secret), secret,
        ):
            with self.subTest(reason_type=type(reason).__name__):
                session = Mock()
                session.get.side_effect = URLError(reason)
                sdk = ZhihuClient(curl_session=session, reader_min_interval=0)
                with patch('accountlink.zhihu.client.zhihu_client', return_value=sdk), self.assertLogs('accountlink', level='WARNING') as logs:
                    with self.assertRaises(ExceptionToResponse) as caught:
                        fetch_profile(IDENTIFIER)
                category = 'timeout' if isinstance(reason, TimeoutError) else 'upstream'
                self.assertEqual(caught.exception.body, {'type': 'error', 'object': 'zhihu', 'category': category})
                message = logs.output[0]
                self.assertIn('exception_type=ZhihuConnectionError cause_type=URLError', message)
                self.assertIn(f'reason_type={type(reason).__name__}', message)
                self.assertIn(f'errno={getattr(reason, "errno", None)}', message)
                self.assertIn(f'verify_code={getattr(reason, "verify_code", None)}', message)
                self.assertNotIn(secret, message)
                session.get.assert_called_once()
