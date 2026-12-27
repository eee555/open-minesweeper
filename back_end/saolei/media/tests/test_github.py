from gzip import compress
from io import BytesIO
import json
from unittest.mock import patch

from django.test import SimpleTestCase
import requests
from urllib3.response import HTTPResponse

from ..clients import fetch_media_metadata_optional, MediaFetchError
from ..utils import MediaFormat


"""GitHub 仓库与 Gist 元数据契约、网络错误与来源边界，所有请求离线。"""


class GitHubResponseTests(SimpleTestCase):
    def setUp(self):
        self.data = {}
        self.calls = []
        self.responses = []
        network = patch('requests.sessions.Session.send', side_effect=self.respond)
        self.network = network.start()
        self.addCleanup(network.stop)

    def respond(self, request, **kwargs):
        self.calls.append(request)
        response = requests.Response()
        response.status_code = 200
        response.url = request.url
        response.request = request
        response.headers['Content-Type'] = 'application/json'
        response._content = json.dumps(self.data).encode()
        response._content_consumed = True
        if self.responses:
            response.status_code, headers = self.responses.pop(0)
            response.headers.update(headers)
        return response


class GitHubRepositoryTests(GitHubResponseTests):
    def setUp(self):
        super().setUp()
        self.data = {
            'id': 1296269, 'full_name': 'owner/project', 'created_at': '2020-01-01T00:00:00Z',
            'private': False, 'fork': False, 'owner': {'id': 42, 'type': 'User'},
        }

    def fetch(self):
        return fetch_media_metadata_optional(MediaFormat.G_R, 'owner/project')

    def test_repository_and_owner_ids_are_distinct_and_no_credentials_are_sent(self):
        metadata = self.fetch()
        self.assertEqual(metadata.source_id, '1296269')
        self.assertEqual(metadata.author_id, '42')
        self.assertEqual(metadata.title, 'owner/project')
        self.assertEqual(metadata.created_at.isoformat(), '2020-01-01T00:00:00+00:00')
        self.assertEqual(self.calls[0].url, 'https://api.github.com/repos/owner/project')
        self.assertNotIn('Authorization', self.calls[0].headers)

    def test_repository_ids_match_browser_integer_precision(self):
        self.data['id'] = 2**53 - 1
        self.assertEqual(self.fetch().source_id, str(2**53 - 1))
        self.data['id'] = 2**53
        with self.assertRaises(MediaFetchError) as caught:
            self.fetch()
        self.assertEqual(caught.exception.category, 'invalid_metadata')

    def test_forks_private_repositories_and_organizations_are_rejected(self):
        for field, value in (('fork', True), ('private', True), ('owner', {'id': 42, 'type': 'Organization'})):
            original = self.data.copy()
            self.data[field] = value
            with self.subTest(field=field), self.assertRaises(MediaFetchError) as caught:
                self.fetch()
            self.assertEqual(caught.exception.category, 'unsupported_repository')
            self.data = original

    def test_required_fields_and_future_dates_cannot_be_treated_as_valid(self):
        for field, value in (('id', True), ('id', 0), ('private', None), ('fork', None), ('created_at', '2999-01-01T00:00:00Z'), ('full_name', '../project')):
            original = self.data.copy()
            self.data[field] = value
            with self.subTest(field=field), self.assertRaises(MediaFetchError):
                self.fetch()
            self.data = original

    def test_404_rate_limits_and_timeouts_do_not_degrade(self):
        for status, headers, category in ((404, {}, 'not_found'), (429, {}, 'rate_limited'), (403, {'X-RateLimit-Remaining': '0'}, 'rate_limited'), (500, {}, 'upstream_error')):
            self.responses = [(status, headers)]
            with self.subTest(status=status), self.assertRaises(MediaFetchError) as caught:
                self.fetch()
            self.assertEqual(caught.exception.category, category)
        self.network.side_effect = requests.ReadTimeout()
        with self.assertRaises(MediaFetchError) as caught:
            self.fetch()
        self.assertEqual(caught.exception.category, 'timeout')

    def test_redirects_are_bounded_and_cannot_leave_the_api_host(self):
        self.responses = [(301, {'Location': 'https://api.github.com/repositories/1296269'})]
        self.assertEqual(self.fetch().source_id, '1296269')
        self.assertEqual(self.calls[-1].url, 'https://api.github.com/repositories/1296269')
        for target in ('https://evil.test/repo', 'http://api.github.com/repos/a/b', 'https://api.github.com:443/repo', 'https://user@api.github.com/repo'):
            self.responses = [(301, {'Location': target})]
            before = len(self.calls)
            with self.subTest(target=target), self.assertRaises(MediaFetchError):
                self.fetch()
            self.assertEqual(len(self.calls), before + 1)
        self.responses = [(301, {'Location': '/repositories/1296269'})] * 3
        with self.assertRaises(MediaFetchError):
            self.fetch()

    def test_overall_deadline_and_response_size_are_checked(self):
        with patch('media.clients.monotonic', side_effect=[0, 0, 9]):
            with self.assertRaises(MediaFetchError) as caught:
                self.fetch()
        self.assertEqual(caught.exception.category, 'timeout')
        with patch('media.clients.GITHUB_RESPONSE_LIMIT', 10):
            with self.assertRaises(MediaFetchError) as caught:
                self.fetch()
        self.assertEqual(caught.exception.category, 'invalid_metadata')


class GitHubGistTests(GitHubResponseTests):
    def setUp(self):
        super().setUp()
        self.data = {
            'id': '00abc', 'public': True, 'created_at': '2020-01-01T00:00:00Z',
            'owner': {'id': 42, 'login': 'Current-Owner', 'type': 'User'},
            'description': 'Not stored as the title',
            'files': {'file.txt': {'content': '', 'raw_url': 'https://gist.githubusercontent.com/file'}},
        }

    def fetch(self):
        return fetch_media_metadata_optional(MediaFormat.G_G, '00abc')

    def test_only_metadata_is_returned_and_no_files_are_requested(self):
        self.data['fork_of'] = {'id': 'other-gist'}
        self.data['truncated'] = True
        metadata = self.fetch()
        self.assertEqual(metadata.source_id, '00abc')
        self.assertEqual(metadata.author_id, '42')
        self.assertEqual(metadata.title, 'Current-Owner/00abc')
        self.assertEqual(metadata.created_at.isoformat(), '2020-01-01T00:00:00+00:00')
        self.assertNotIn('files', metadata._fields)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.calls[0].url, 'https://api.github.com/gists/00abc')
        self.assertNotIn('Authorization', self.calls[0].headers)

    def test_secret_and_organization_gists_are_rejected(self):
        for field, value in (('public', False), ('owner', {'id': 42, 'login': 'org', 'type': 'Organization'})):
            original = self.data.copy()
            self.data[field] = value
            with self.subTest(field=field), self.assertRaises(MediaFetchError) as caught:
                self.fetch()
            self.assertEqual(caught.exception.category, 'unsupported_gist')
            self.data = original

    def test_missing_fields_invalid_ids_and_dates_are_rejected(self):
        original = self.data.copy()
        for field in ('id', 'public', 'owner', 'created_at'):
            self.data = original.copy()
            del self.data[field]
            with self.subTest(missing=field), self.assertRaises(MediaFetchError):
                self.fetch()
        for field, value in (
            ('id', 'different'), ('id', 123), ('public', 1), ('owner', None),
            ('owner', {'id': True, 'login': 'owner', 'type': 'User'}),
            ('owner', {'id': 2**63, 'login': 'owner', 'type': 'User'}),
            ('owner', {'id': 42, 'login': '../bad', 'type': 'User'}),
            ('created_at', '2999-01-01T00:00:00Z'), ('created_at', '2020-01-01T00:00:00'),
        ):
            self.data = {**original, field: value}
            with self.subTest(field=field, value=value), self.assertRaises(MediaFetchError):
                self.fetch()

    def test_failures_never_degrade(self):
        for status, category in ((404, 'not_found'), (429, 'rate_limited'), (500, 'upstream_error')):
            self.responses = [(status, {})]
            with self.subTest(status=status), self.assertRaises(MediaFetchError) as caught:
                self.fetch()
            self.assertEqual(caught.exception.category, category)
        for error, category in ((requests.ReadTimeout(), 'timeout'), (requests.ConnectionError(), 'upstream_error')):
            self.network.side_effect = error
            with self.subTest(error=type(error).__name__), self.assertRaises(MediaFetchError) as caught:
                self.fetch()
            self.assertEqual(caught.exception.category, category)

    def test_response_limit_includes_json_overhead_and_accepts_exact_boundary(self):
        self.data['files']['file.txt']['content'] = 'x' * (500_000 - len(json.dumps(self.data).encode()))
        self.assertEqual(self.fetch().source_id, '00abc')
        self.data['files']['file.txt']['content'] += 'x'
        with self.assertRaises(MediaFetchError) as caught:
            self.fetch()
        self.assertEqual(caught.exception.category, 'response_too_large')
        self.assertEqual(caught.exception.status_code, 400)

    def test_compression_cannot_bypass_the_response_limit(self):
        self.data['files']['file.txt']['content'] = 'x' * 500_000

        def compressed_response(request, **kwargs):
            response = self.respond(request, **kwargs)
            body = compress(response.content)
            response.headers.update({'Content-Encoding': 'gzip', 'Content-Length': str(len(body))})
            response.raw = HTTPResponse(body=BytesIO(body), headers=response.headers, preload_content=False)
            response._content = False
            response._content_consumed = False
            return response

        self.network.side_effect = compressed_response
        with self.assertRaises(MediaFetchError) as caught:
            self.fetch()
        self.assertEqual(caught.exception.category, 'response_too_large')
