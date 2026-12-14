"""Fictional credentials and controlled API responses for offline tests."""

import base64
import json
from backend.mojo import make_cid

ANDROID_ID = "a1b2c3d4e5f67890"
USER_ID = "test-created-user"


def jwt(user_id=USER_ID):
    encoded = base64.urlsafe_b64encode(json.dumps({"sub": user_id}).encode()).decode().rstrip("=")
    return "eyJhbGciOiJub25lIn0." + encoded + ".test-signature"


def creation(user_id=USER_ID):
    envelope = {"code": 200, "data": {"accessToken": jwt(user_id), "userInfo": {"id": user_id}}}
    return {
        "request": {"androidId": ANDROID_ID, "cid": make_cid(ANDROID_ID), "appsFlyerId": "1700000000000-123", "method": "POST"},
        "upstream": {"status": 200, "durationMs": 100},
        "response": {"format": "json", "data": envelope, "raw": json.dumps(envelope)},
    }


def captured_creation(user_id=USER_ID):
    """Observed response shape, without any real screenshot credentials."""
    value = creation(user_id)
    value["response"]["data"]["data"] = {
        "acessToken": jwt(user_id), "refreshToken": jwt("test-refresh-token"),
        "userId": user_id, "cid": "f" * 32, "email": "", "nickName": "Guest",
    }
    value["response"]["raw"] = json.dumps(value["response"]["data"])
    return value


def reply(key, user_id=USER_ID):
    if key == "membro":
        return {"userId": user_id}
    if key == "entrar_earn":
        return {"entered": True}
    if key == "saldo":
        return {"cashBalance": 12.5, "currency": "BRL"}
    raise AssertionError("Unexpected route in automatic login: " + key)
