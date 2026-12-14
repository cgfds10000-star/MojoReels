import gzip
import json
import os
import unittest
from unittest.mock import patch

from backend.login_protocol import ROTAS, FlowError
from backend.app import create_app
from backend.post_login import LoginHttpClient, continue_login, extract_session
from login_fixtures import USER_ID, captured_creation, config, creation, jwt, reply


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


EXPECTED = [
    "configuracao_telas", "configuracao_global", "membro", "configuracao_web", "firebase_instancia",
    "relatorio_instalacao", "regras_risco", "experimentos_inicio", "entrar_earn", "membro",
    "vincular_firebase", "catalogo_reels", "catalogo_reels_sem_tags", "experimentos", "info_appsflyer",
    "configuracao_anuncios", "referenciador", "confirmar_experimento", "informar_risco", "indicador",
    "painel", "recompensas_app", "saldo",
]


class PostLoginTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {}, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.calls = []

    def run_flow(self, configuration=None, plan=None, user_id=USER_ID, creation_response=None):
        os.environ["MOJO_LOGIN_CONFIG_JSON"] = json.dumps(config() if configuration is None else configuration)
        calls = self.calls
        plan = plan or {}

        def connect(client, host, timeout):
            self.assertIn(host, {"api.mojoreels.com", "h5.mojoreels.com", "attr.mojoreels.com", "free-book.mojoreels.com"})
            self.assertGreater(timeout, 0)
            self.assertLessEqual(timeout, 30)
            return FakeConnection(client.steps[-1]["name"], calls, plan, user_id)

        with patch.object(LoginHttpClient, "_connect", connect):
            return continue_login(creation(user_id) if creation_response is None else creation_response)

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

    def test_observed_response_completes_login_with_the_returned_cid(self):
        value = captured_creation()
        sent_cid = value["request"]["cid"]
        server_cid = value["response"]["data"]["data"]["cid"]
        result = self.run_flow(config(cid=server_cid), creation_response=value)
        self.assertEqual(result["state"], "completed", result["error"])
        self.assertEqual([call["key"] for call in self.calls], EXPECTED)
        for call in self.calls:
            headers = {key.lower(): value for key, value in call["headers"]}
            for name in ("x-cid", "x-ccid"):
                if name in headers:
                    self.assertEqual(headers[name], server_cid)
            if "x-token" in headers:
                self.assertEqual(headers["x-token"], "Bearer " + jwt())
        self.assertEqual(value["request"]["cid"], sent_cid)
        self.assertNotEqual(sent_cid, server_cid)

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

    def test_exact_login_order_and_no_claim_or_withdrawal(self):
        result = self.run_flow()
        self.assertEqual(result["state"], "completed", result.get("error"))
        self.assertEqual([call["key"] for call in self.calls], EXPECTED)
        self.assertEqual(result["summary"]["wallet"]["cashBalance"], 12.5)
        self.assertTrue(all(step["state"] == "completed" for step in result["steps"]))
        self.assertFalse(any("claim" in route["url"].lower() or "withdraw/submit" in route["url"].lower() for route in ROTAS.values()))

    def test_current_account_replaces_all_old_tokens_users_and_cookies(self):
        result = self.run_flow()
        self.assertEqual(result["userId"], USER_ID)
        for call in self.calls:
            headers = {name.lower(): value for name, value in call["headers"]}
            self.assertNotIn("stale-token", json.dumps(headers))
            self.assertNotIn("stale-user", json.dumps(headers))
            if "x-token" in headers:
                self.assertEqual(headers["x-token"], "Bearer " + jwt())
            if "x-userid" in headers:
                self.assertEqual(headers["x-userid"], USER_ID)
            if "cookie" in headers:
                self.assertIn("uid=" + USER_ID, headers["cookie"])
                self.assertIn("accessToken=" + jwt(), headers["cookie"])
        exported = json.dumps(result)
        for private in ["test-server-secret", "test-fcm-token", "test-firebase-instance", "test-gaid"]:
            self.assertNotIn(private, exported)

    def test_headers_and_sync_body_follow_original_profile(self):
        self.run_flow()
        for call in self.calls:
            names = [name.lower() for name, _ in call["headers"]]
            if call["method"] == "GET" and call["key"] != "saldo":
                self.assertNotIn("content-type", names)
                self.assertNotIn("content-length", names)
        sync = next(call for call in self.calls if call["key"] == "entrar_earn")
        body = json.loads(sync["body"])
        self.assertEqual(body, config()["inicializacao"]["perfil"])
        self.assertNotIn("integrityToken", body)
        self.assertNotIn(b' ', sync["body"])
        app_calls = [call for call in self.calls if call["key"] not in {"saldo", "relatorio_instalacao"}]
        self.assertEqual({dict((k.lower(), v) for k, v in call["headers"]).get("x-appsflyerid") for call in app_calls if call["key"] not in {"configuracao_telas", "configuracao_global", "configuracao_web", "firebase_instancia"}}, {"1700000000000-123"})

    def test_configuration_missing_does_not_reuse_uploaded_session(self):
        with patch.object(LoginHttpClient, "_connect") as connect:
            result = continue_login(creation())
        self.assertEqual(result["state"], "configuration_required")
        self.assertEqual(result["steps"], [])
        self.assertIn("MOJO_LOGIN_CONFIG_JSON", result["error"])
        connect.assert_not_called()

    def test_incomplete_or_other_device_sdk_blocks_all_followups(self):
        for change in ["missing", "other-device"]:
            with self.subTest(change=change):
                configuration = config()
                if change == "missing":
                    del configuration["inicializacao"]
                else:
                    configuration["inicializacao"]["identidade"]["android_id"] = "ffffffffffffffff"
                result = self.run_flow(configuration)
                self.assertEqual(result["state"], "configuration_required")
                self.assertEqual(result["steps"], [])
        self.assertEqual(self.calls, [])

    def test_member_identity_mismatch_stops_immediately(self):
        result = self.run_flow(plan={"membro": (200, {"code": 200, "data": {"userId": "another-user"}})})
        self.assertEqual(result["state"], "failed")
        self.assertEqual([call["key"] for call in self.calls], EXPECTED[:3])
        self.assertEqual(result["steps"][-1]["state"], "failed")

    def test_business_error_stops_and_keeps_the_upstream_response(self):
        envelope = {"code": 500, "message": "not allowed", "data": None}
        result = self.run_flow(plan={"entrar_earn": (200, envelope)})
        self.assertEqual(result["state"], "failed")
        self.assertEqual([call["key"] for call in self.calls], EXPECTED[:9])
        self.assertEqual(result["steps"][-1]["response"]["data"], envelope)

    def test_risk_restriction_stops_before_balance(self):
        result = self.run_flow(plan={"informar_risco": (200, {"code": 200, "data": {"hit": True, "envFlag": False}})})
        self.assertEqual(result["state"], "failed")
        self.assertNotIn("saldo", [call["key"] for call in self.calls])

    def test_transport_error_is_not_retried_and_does_not_expose_config(self):
        result = self.run_flow(plan={"membro": OSError("test-server-secret")})
        self.assertEqual(result["state"], "failed")
        self.assertEqual([call["key"] for call in self.calls], EXPECTED[:3])
        self.assertNotIn("test-server-secret", result["error"])
        self.assertIsNone(result["steps"][-1]["upstream"]["status"])

    def test_html_errors_remain_visible(self):
        result = self.run_flow(plan={"membro": (403, b"<html>Denied</html>")})
        step = result["steps"][-1]
        self.assertEqual(result["state"], "failed")
        self.assertEqual(step["upstream"]["status"], 403)
        self.assertEqual(step["response"]["raw"], "<html>Denied</html>")

    def test_expired_referrer_continues_exactly_as_script(self):
        result = self.run_flow(plan={"referenciador": (400, {"code": 400, "msg": "request expired", "data": None})})
        self.assertEqual(result["state"], "completed", result["error"])
        self.assertEqual(next(step for step in result["steps"] if step["name"] == "referenciador")["state"], "warning")
        self.assertEqual([call["key"] for call in self.calls], EXPECTED)

    def test_optional_firebase_and_assignment_are_not_fabricated(self):
        configuration = config()
        configuration["inicializacao"]["fcm_token"] = ""
        configuration["inicializacao"]["firebase_app_instance"]["app_instance_id"] = ""
        result = self.run_flow(configuration, plan={"experimentos": (200, {"code": 200, "data": {"list": []}})})
        self.assertEqual(result["state"], "completed", result["error"])
        self.assertFalse({"vincular_firebase", "firebase_instancia", "confirmar_experimento"} & {call["key"] for call in self.calls})

    def test_conflicting_creation_identity_never_reaches_authenticated_api(self):
        value = creation()
        value["response"]["data"]["data"]["userId"] = "wrong-user"
        with patch.object(LoginHttpClient, "_connect") as connect:
            result = continue_login(value)
        self.assertEqual(result["state"], "failed")
        connect.assert_not_called()

    def test_invalid_wallet_amount_is_not_reported_as_completed(self):
        result = self.run_flow(plan={"saldo": (200, {"code": 200, "data": {"cashBalance": "NaN"}})})
        self.assertEqual(result["state"], "failed")
        self.assertEqual(result["steps"][-1]["state"], "failed")

    def test_current_sessions_do_not_share_tokens_between_executions(self):
        first = self.run_flow(user_id="first-current-user")
        first_end = len(self.calls)
        second = self.run_flow(user_id="second-current-user")
        self.assertEqual(first["state"], "completed")
        self.assertEqual(second["state"], "completed")
        for call in self.calls[:first_end]:
            self.assertNotIn(jwt("second-current-user"), str(call))
        for call in self.calls[first_end:]:
            self.assertNotIn(jwt("first-current-user"), str(call))

    def test_http_endpoint_preserves_creation_when_followups_need_configuration(self):
        original = captured_creation()
        with patch("backend.app.anonymous_login", return_value=original), patch.object(LoginHttpClient, "_connect") as connect:
            result = create_app().test_client().post('/api/anonymous-login', json={"androidId": original["request"]["androidId"]})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json["response"]["raw"], original["response"]["raw"])
        self.assertEqual(result.json["login"]["state"], "configuration_required")
        self.assertEqual(result.json["login"]["userId"], USER_ID)
        connect.assert_not_called()


if __name__ == "__main__":
    unittest.main()
