import json
import os
import unittest
from unittest.mock import patch

from backend.app import create_app
from backend.config import APP
from backend.login_protocol import ROTAS, FlowError
from backend.post_login import LoginHttpClient, build_login_config, continue_login, extract_session
from login_fixtures import ANDROID_ID, USER_ID, captured_creation, creation, jwt, reply

EXPECTED = ["membro", "entrar_earn", "membro", "saldo"]


class FakeConnection:
    def __init__(self, key, calls, plan, user_id):
        self.key, self.plan, self.user_id = key, plan, user_id
        self.record = {"key": key, "headers": []}
        calls.append(self.record)

    def putrequest(self, method, path, **kwargs):
        self.record.update(method=method, path=path)

    def putheader(self, name, value):
        self.record["headers"].append((name, value))

    def endheaders(self, body):
        self.record["body"] = body

    def getresponse(self):
        result = self.plan.get(self.key)
        if isinstance(result, list):
            result = result.pop(0)
        if callable(result):
            result = result()
        if isinstance(result, Exception):
            raise result
        status, envelope = result if result is not None else (200, {"code": 200, "data": reply(self.key, self.user_id)})
        self.status = status
        self.raw = envelope if isinstance(envelope, bytes) else json.dumps(envelope).encode()
        return self

    def read(self, limit):
        return self.raw[:limit]

    def getheader(self, name, default=""):
        return "application/json" if name == "Content-Type" else default

    def close(self):
        pass


class PostLoginTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {}, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.calls = []

    def run_flow(self, plan=None, user_id=USER_ID, creation_response=None):
        calls, plan = self.calls, plan or {}

        def connect(client, host, timeout):
            self.assertIn(host, {"api.mojoreels.com", "h5.mojoreels.com"})
            self.assertGreater(timeout, 0)
            self.assertLessEqual(timeout, 30)
            return FakeConnection(client.steps[-1]["name"], calls, plan, user_id)

        with patch.object(LoginHttpClient, "_connect", connect):
            return continue_login(captured_creation(user_id) if creation_response is None else creation_response)

    def test_login_finishes_without_any_environment_or_sdk_configuration(self):
        result = self.run_flow()
        self.assertEqual(result["state"], "completed", result["error"])
        self.assertEqual([call["key"] for call in self.calls], EXPECTED)
        self.assertEqual(result["summary"]["wallet"]["cashBalance"], 12.5)
        self.assertTrue(all(step["state"] == "completed" for step in result["steps"]))

    def test_observed_acess_token_authenticates_without_email(self):
        for email_present in (True, False):
            with self.subTest(email_present=email_present):
                value = captured_creation()
                if not email_present:
                    del value["response"]["data"]["data"]["email"]
                session = extract_session(value)
                self.assertEqual(session["access_token"], jwt())
                self.assertEqual(session["user_id"], USER_ID)
                self.assertEqual(session["cid"], "f" * 32)

    def test_every_authenticated_request_uses_current_credentials(self):
        value = captured_creation()
        sent_cid = value["request"]["cid"]
        self.assertEqual(self.run_flow(creation_response=value)["state"], "completed")
        for call in self.calls:
            headers = {key.lower(): value for key, value in call["headers"]}
            self.assertEqual(headers["x-cid"], "f" * 32)
            self.assertEqual(headers["x-ccid"], "f" * 32)
            self.assertEqual(headers["x-deviceid"], ANDROID_ID)
            self.assertEqual(headers["x-token"], "Bearer " + jwt())
            self.assertEqual(headers["x-userid"], USER_ID)
            self.assertEqual(headers["x-d"], USER_ID)
            if "cookie" in headers:
                self.assertEqual(headers["cookie"], "uid=" + USER_ID + "; accessToken=" + jwt())
        self.assertEqual(value["request"]["cid"], sent_cid)
        self.assertNotEqual(sent_cid, "f" * 32)

    @patch.dict(os.environ, {"MOJO_TOKEN": "stale-token", "MOJO_GAID": "stale-gaid", "MOJO_LOGIN_CONFIG_JSON": "not valid JSON"})
    def test_legacy_environment_values_do_not_change_the_current_login(self):
        result = self.run_flow()
        self.assertEqual(result["state"], "completed", result["error"])
        for call in self.calls:
            text = repr(call)
            self.assertNotIn("stale-token", text)
            self.assertNotIn("stale-gaid", text)
        self.assertNotIn("stale-token", json.dumps(result))

    def test_native_and_webview_profiles_do_not_send_body_headers_on_native_get(self):
        self.run_flow()
        member, opening, verification, wallet = self.calls
        native = {key.lower(): value for key, value in member["headers"]}
        self.assertEqual(native["user-agent"], APP["native_user_agent"])
        self.assertNotIn("content-type", native)
        self.assertNotIn("content-length", native)
        self.assertEqual(native["x-gaid"], "")
        self.assertEqual(native["x-appsflyerid"], "1700000000000-123")
        self.assertEqual(member["method"], "GET")
        self.assertEqual(wallet["method"], "GET")
        self.assertEqual(opening["method"], "POST")
        self.assertEqual(json.loads(opening["body"]), {})
        opening_headers = {key.lower(): value for key, value in opening["headers"]}
        self.assertEqual(opening_headers["content-type"], "application/json")
        self.assertEqual(opening_headers["content-length"], "2")
        self.assertEqual(opening_headers["x-tags"], "2")
        self.assertEqual({key.lower(): value for key, value in wallet["headers"]}["host"], "h5.mojoreels.com")

    def test_only_member_earn_and_wallet_routes_are_available(self):
        self.assertEqual(set(ROTAS), {"membro", "entrar_earn", "saldo"})
        value = captured_creation()
        client = LoginHttpClient(build_login_config(value, extract_session(value)), [])
        with patch.object(client, "_connect") as connect, self.assertRaises(FlowError):
            client.request("relatorio_instalacao")
        connect.assert_not_called()

    def test_legacy_access_token_shape_still_works(self):
        value = creation()
        result = self.run_flow(creation_response=value)
        self.assertEqual(result["state"], "completed", result["error"])

    def test_refresh_token_is_never_used_as_an_access_token(self):
        value = captured_creation()
        del value["response"]["data"]["data"]["acessToken"]
        with self.assertRaises(FlowError):
            extract_session(value)

    def test_conflicting_access_token_aliases_are_rejected(self):
        value = captured_creation()
        value["response"]["data"]["data"]["accessToken"] = jwt("different-user")
        with self.assertRaises(FlowError):
            extract_session(value)

    def test_invalid_returned_cid_is_not_replaced_by_the_request_cid(self):
        value = captured_creation()
        for cid in ("", "not-a-cid", 123, "f" * 34):
            with self.subTest(cid=cid):
                value["response"]["data"]["data"]["cid"] = cid
                with self.assertRaises(FlowError):
                    extract_session(value)

    def test_member_identity_mismatch_stops_before_wallet(self):
        result = self.run_flow(plan={"membro": (200, {"code": 200, "data": {"userId": "another-user"}})})
        self.assertEqual(result["state"], "failed")
        self.assertEqual([call["key"] for call in self.calls], ["membro"])
        self.assertEqual(result["steps"][-1]["state"], "failed")

    def test_business_error_stops_and_preserves_the_response(self):
        envelope = {"code": 500, "message": "not allowed", "data": None}
        result = self.run_flow(plan={"membro": (200, envelope)})
        self.assertEqual(result["state"], "failed")
        self.assertEqual([call["key"] for call in self.calls], ["membro"])
        self.assertEqual(result["steps"][-1]["response"]["data"], envelope)

    def test_wallet_refusal_keeps_all_received_responses(self):
        envelope = {"code": 403, "message": "denied", "data": None}
        result = self.run_flow(plan={"saldo": (403, envelope)})
        self.assertEqual(result["state"], "failed")
        self.assertEqual([call["key"] for call in self.calls], EXPECTED)
        self.assertEqual(result["steps"][-1]["upstream"]["status"], 403)
        self.assertEqual(result["steps"][-1]["response"]["data"], envelope)

    def test_transport_error_is_not_retried(self):
        result = self.run_flow(plan={"membro": OSError("private-connection-details")})
        self.assertEqual(result["state"], "failed")
        self.assertEqual([call["key"] for call in self.calls], ["membro"])
        self.assertNotIn("private-connection-details", result["error"])
        self.assertIsNone(result["steps"][-1]["upstream"]["status"])

    def test_html_errors_remain_visible(self):
        result = self.run_flow(plan={"membro": (403, b"<html>Denied</html>")})
        step = result["steps"][-1]
        self.assertEqual(result["state"], "failed")
        self.assertEqual(step["upstream"]["status"], 403)
        self.assertEqual(step["response"]["raw"], "<html>Denied</html>")

    def test_conflicting_creation_identity_never_reaches_authenticated_api(self):
        value = captured_creation()
        value["response"]["data"]["data"]["userId"] = "wrong-user"
        with patch.object(LoginHttpClient, "_connect") as connect:
            result = continue_login(value)
        self.assertEqual(result["state"], "failed")
        connect.assert_not_called()

    def test_invalid_balance_is_not_fabricated_or_reported_as_completed(self):
        result = self.run_flow(plan={"saldo": (200, {"code": 200, "data": {"cashBalance": "NaN"}})})
        self.assertEqual(result["state"], "failed")
        self.assertEqual(result["steps"][-1]["state"], "failed")

    def test_separate_runs_do_not_share_tokens(self):
        first = self.run_flow(user_id="first-current-user")
        first_end = len(self.calls)
        second = self.run_flow(user_id="second-current-user")
        self.assertEqual(first["state"], "completed")
        self.assertEqual(second["state"], "completed")
        for call in self.calls[:first_end]:
            self.assertNotIn(jwt("second-current-user"), str(call))
        for call in self.calls[first_end:]:
            self.assertNotIn(jwt("first-current-user"), str(call))

    def test_http_endpoint_finishes_with_only_android_id_and_empty_environment(self):
        original = captured_creation()
        calls = self.calls

        def connect(client, host, timeout):
            return FakeConnection(client.steps[-1]["name"], calls, {}, USER_ID)

        with patch("backend.app.anonymous_login", return_value=original), patch.object(LoginHttpClient, "_connect", connect):
            result = create_app().test_client().post('/api/anonymous-login', json={"androidId": ANDROID_ID})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json["response"]["raw"], original["response"]["raw"])
        self.assertEqual(result.json["login"]["state"], "completed")
        self.assertEqual(result.json["login"]["userId"], USER_ID)
        self.assertEqual([call["key"] for call in calls], EXPECTED)

    def test_missing_earn_account_is_opened_before_balance_is_requested(self):
        state = {"entered": False}

        def open_earn():
            state["entered"] = True
            return 200, {"code": 200, "data": {"entered": True}}

        def balance():
            if not state["entered"]:
                return 400, {"code": 400, "msg": "Conta Earn não encontrada. Abra primeiro a seção Earn."}
            return 200, {"code": 200, "data": {"cashBalance": 0, "currency": "BRL"}}

        result = self.run_flow(plan={"entrar_earn": open_earn, "saldo": balance})
        self.assertEqual(result["state"], "completed", result["error"])
        self.assertEqual(result["summary"]["wallet"]["cashBalance"], 0)
        self.assertEqual([call["key"] for call in self.calls], EXPECTED)

    def test_wallet_is_not_requested_without_entered_true(self):
        for data in ({}, {"entered": False}, {"entered": "true"}, None):
            with self.subTest(data=data):
                self.calls.clear()
                result = self.run_flow(plan={"entrar_earn": (200, {"code": 200, "data": data})})
                self.assertEqual(result["state"], "failed")
                self.assertEqual([call["key"] for call in self.calls], ["membro", "entrar_earn"])
                self.assertEqual(result["steps"][-1]["state"], "failed")
                self.assertIn('entered=true', result["error"])

    def test_failed_earn_post_is_not_repeated(self):
        result = self.run_flow(plan={"entrar_earn": OSError("unknown post outcome")})
        self.assertEqual(result["state"], "failed")
        self.assertEqual([call["key"] for call in self.calls], ["membro", "entrar_earn"])
        self.assertEqual(result["steps"][-1]["upstream"]["status"], None)

    def test_earn_rejection_preserves_api_validation_errors(self):
        error = {"code": 400, "msg": "Device data required", "data": {"missingFields": ["deviceLanguage"]}}
        result = self.run_flow(plan={"entrar_earn": (400, error)})
        self.assertEqual(result["state"], "failed")
        self.assertEqual([call["key"] for call in self.calls], ["membro", "entrar_earn"])
        self.assertEqual(result["steps"][-1]["response"]["data"], error)

    def test_user_is_verified_again_after_opening_earn(self):
        plan = {"membro": [
            (200, {"code": 200, "data": {"userId": USER_ID}}),
            (200, {"code": 200, "data": {"userId": "different-user"}}),
        ]}
        result = self.run_flow(plan=plan)
        self.assertEqual(result["state"], "failed")
        self.assertEqual([call["key"] for call in self.calls], EXPECTED[:3])


if __name__ == '__main__':
    unittest.main()
