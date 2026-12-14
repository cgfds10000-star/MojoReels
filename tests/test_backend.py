import base64
import json
import os
import unittest
from unittest.mock import Mock, patch

import requests

from backend.app import create_app
from backend.mojo import URL, anonymous_login, build_request, make_cid, normalize_android_id

ANDROID_ID = "a1b2c3d4e5f67890"


def upstream(status=200, raw='{"code":0,"data":{"userId":"test-user"}}'):
    response = Mock(status_code=status, text=raw, headers={"Content-Type": "application/json"})
    try:
        response.json.return_value = json.loads(raw)
    except ValueError:
        response.json.side_effect = ValueError("not JSON")
    return response


class FlowTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {}, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_invalid_device_ids(self):
        for value in [None, 123, {}, [], "", "x" * 16, "a" * 15, "a" * 17,
                      "0000000000000000", "0123456789abcdef", "9774d56d682e549c"]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                normalize_android_id(value)

    def test_normalization(self):
        self.assertEqual(normalize_android_id("  " + ANDROID_ID.upper() + "  "), ANDROID_ID)
        self.assertEqual(len(make_cid(ANDROID_ID)), 33)
        self.assertEqual(make_cid(ANDROID_ID), make_cid(ANDROID_ID.upper()))

    @patch.dict(os.environ, {"MOJO_TOKEN": "private-token", "MOJO_GAID": "private-gaid"})
    @patch("backend.mojo.time.time_ns", return_value=1700000000123000000)
    def test_request_protocol(self, _clock):
        headers, body = build_request(ANDROID_ID)
        cid = make_cid(ANDROID_ID)
        self.assertEqual(headers, {
            "user-agent": "Dart/3.13 (dart:io)", "x-ccid": cid,
            "x-brand": "Nubia", "accept-encoding": "gzip", "x-model": "NX809J",
            "x-tags": "2", "x-appidentifier": "com.reels.mojo.android",
            "content-type": "application/json", "x-token": "", "x-cid": cid,
            "x-appname": "MojoReels", "x-syslanguagecode": "pt", "x-appversion": "1.0.4",
            "x-languagecode": "pt", "x-client-utc-offset-minutes": "480",
            "x-client-timezone": "Asia/Shanghai", "x-gaid": "",
            "x-deviceid": ANDROID_ID, "x-os": "Android", "x-client-time-ms": "1700000000123",
            "x-appsflyerid": "1700000000123-8876254528026594189",
        })
        self.assertEqual(body, ('{"deviceId":"' + cid + '","inviteCode":"","appsflyerId":"","fcmToken":"","source":""}').encode())

    @patch("backend.mojo.time.time_ns", side_effect=[1700000000000000000, 1700000001000000000])
    def test_timestamp_renewed_per_execution(self, _clock):
        first, _ = build_request(ANDROID_ID)
        second, _ = build_request(ANDROID_ID)
        self.assertNotEqual(first["x-appsflyerid"], second["x-appsflyerid"])

    @patch("backend.mojo.requests.post")
    def test_original_http_options_and_success_response(self, post):
        post.return_value = upstream()
        result = anonymous_login(ANDROID_ID)
        post.assert_called_once()
        self.assertEqual(post.call_args.args, (URL,))
        self.assertEqual(post.call_args.kwargs["timeout"], (10, 30))
        self.assertIs(post.call_args.kwargs["allow_redirects"], False)
        self.assertIsInstance(post.call_args.kwargs["data"], bytes)
        self.assertEqual(result["response"]["data"]["data"]["userId"], "test-user")

    @patch("backend.mojo.requests.post")
    def test_error_and_redirect_responses_are_preserved(self, post):
        for status in [302, 403, 429, 500]:
            with self.subTest(status=status):
                raw = '<html>  upstream error\n</html>'
                post.return_value = upstream(status, raw)
                result = anonymous_login(ANDROID_ID)
                self.assertEqual(result["upstream"]["status"], status)
                self.assertEqual(result["response"]["raw"], raw)
                self.assertEqual(result["response"]["format"], "text")


class AppTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {}, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.app = create_app()
        self.app.testing = True
        self.client = self.app.test_client()

    def test_healthcheck_and_no_cache(self):
        result = self.client.get('/healthz')
        self.assertEqual(result.json, {"status": "ok"})
        self.assertEqual(result.headers["Cache-Control"], "no-store")

    @patch("backend.app.anonymous_login")
    def test_bad_input_never_reaches_upstream(self, login):
        for data in [{}, [], {"androidId": {}}, {"androidId": ANDROID_ID, "url": "https://example.com"}]:
            self.assertEqual(self.client.post('/api/anonymous-login', json=data).status_code, 400)
        self.assertEqual(self.client.post('/api/anonymous-login', data='{', content_type='application/json').status_code, 400)
        self.assertEqual(self.client.post('/api/anonymous-login', data='x').status_code, 415)
        self.assertEqual(self.client.post('/api/anonymous-login', data='x' * 5000, content_type='application/json').status_code, 413)
        login.assert_not_called()

    @patch("backend.mojo.requests.post")
    def test_api_envelope_includes_real_upstream_status(self, post):
        post.return_value = upstream(403, '{"message":"denied"}')
        result = self.client.post('/api/anonymous-login', json={"androidId": ANDROID_ID})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json["upstream"]["status"], 403)
        self.assertEqual(result.json["response"]["raw"], '{"message":"denied"}')

    @patch("backend.app.anonymous_login")
    def test_transport_failures_are_safe_and_not_retried(self, login):
        for exception, status in [(requests.Timeout("secret"), 504), (requests.ConnectionError("secret"), 502)]:
            login.reset_mock()
            login.side_effect = exception
            result = self.client.post('/api/anonymous-login', json={"androidId": ANDROID_ID})
            self.assertEqual(result.status_code, status)
            self.assertNotIn("secret", result.text)
            login.assert_called_once_with(ANDROID_ID)

    @patch.dict(os.environ, {"MOJO_TOKEN": "never-expose-this", "MOJO_GAID": "private-gaid"})
    @patch("backend.mojo.requests.post")
    def test_legacy_static_credentials_are_not_used_by_anonymous_login(self, post):
        post.return_value = upstream()
        result = self.client.post('/api/anonymous-login', json={"androidId": ANDROID_ID})
        self.assertNotIn("never-expose-this", result.text)
        self.assertNotIn("private-gaid", result.text)
        self.assertEqual(post.call_args.kwargs['headers']['x-token'], '')
        self.assertEqual(post.call_args.kwargs['headers']['x-gaid'], '')

    @patch.dict(os.environ, {"SITE_USERNAME": "admin", "SITE_PASSWORD": "private-password"})
    def test_optional_site_credentials(self):
        client = create_app().test_client()
        self.assertEqual(client.get('/healthz').status_code, 200)
        self.assertEqual(client.get('/').status_code, 401)
        self.assertEqual(client.post('/api/anonymous-login', json={"androidId": ANDROID_ID}).status_code, 401)
        auth = base64.b64encode(b'admin:private-password').decode()
        result = client.post('/api/anonymous-login', json={}, headers={"Authorization": f"Basic {auth}"})
        self.assertEqual(result.status_code, 400)

    @patch.dict(os.environ, {"SITE_USERNAME": "admin"})
    def test_incomplete_site_credentials_fail_at_startup(self):
        with self.assertRaises(RuntimeError):
            create_app()

    @patch("backend.app.anonymous_login")
    def test_cross_origin_post_blocked(self, login):
        result = self.client.post('/api/anonymous-login', json={"androidId": ANDROID_ID}, headers={"Origin": "https://another.example"})
        self.assertEqual(result.status_code, 403)
        login.assert_not_called()

    def test_only_fixed_api_route_is_available(self):
        self.assertEqual(self.client.post('/api/some-other-endpoint', json={}).status_code, 405)
        self.assertEqual(self.client.get('/.env').status_code, 404)


if __name__ == '__main__':
    unittest.main()
