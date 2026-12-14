"""Fictional installation and controlled responses for offline protocol tests only."""

import base64
import json

from backend.login_protocol import HEADER_PROFILES, RISK_BOOLS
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
    """Observed service shape, using fictional credentials instead of the screenshot's tokens."""
    value = creation(user_id)
    value["response"]["data"]["data"] = {
        "acessToken": jwt(user_id), "refreshToken": jwt("test-refresh-token"),
        "userId": user_id, "cid": "f" * 32, "email": "", "nickName": "Guest",
    }
    value["response"]["raw"] = json.dumps(value["response"]["data"])
    return value


def config(cid=None):
    cid = make_cid(ANDROID_ID) if cid is None else cid
    profile = {key: False for key in RISK_BOOLS}
    profile.update(deviceLanguage="pt-BR", timezone="America/Sao_Paulo")
    headers = {name.lower(): "" for profile_ in HEADER_PROFILES.values() for name in profile_["order"]}
    headers.update({
        "referer": "https://h5.mojoreels.com/cashOutRedesign.html",
        "x-appsflyerid": "1700000000000-123", "x-cid": "stale-cid", "x-deviceid": "stale-id",
        "x-token": "stale-token", "x-userid": "stale-user", "x-d": "stale-user",
        "cookie": "uid=stale-user; accessToken=stale-token; preference=ok",
        "host": "h5.mojoreels.com", "user-agent": "test-browser",
        "accept-encoding": "gzip", "content-type": "application/json",
    })
    identity = {
        "cid": cid, "ccid": cid, "android_id": ANDROID_ID, "gaid": "test-gaid",
        "appsflyer_id": "1700000000000-123", "brand": "test-brand", "model": "test-model", "utc_offset": -180,
    }
    return {
        "bearer": "stale-token", "user_id": "stale-user",
        "headers": headers, "assinatura_secret": "test-server-secret",
        "inicializacao": {
            "identidade": identity, "perfil": profile,
            "firebase_app_instance": {"app_instance_id": "test-firebase-instance"},
            "fcm_token": "test-fcm-token",
            "appreport": {
                "app_visit_id": "test-visit", "clip_id": "", "event_type": "test", "channel_type": "test",
                "deep_link": "", "o_referrer": "utm_source=google-play&utm_medium=organic", "ua": "test-sdk",
                "ccid": cid, "appsflyerId": "1700000000000-123", "install_time": 1700000000000,
                "click_time": 0, "app_info": {}, "dev_info": {"dev_id": ANDROID_ID, "gaid": "test-gaid"},
            },
            "riskrule": dict.fromkeys(["mediaSource", "region", "language", "isAbnormalAppInstall", "isVpn", "isRoot", "hasSim", "isUsbDebug"], "test") | {"Gaid": "test-gaid"},
            "adstrategys": dict.fromkeys(["deviceModel", "osVersion", "networkType", "isVpn", "ramSize", "region", "language", "isRoot", "screenResolution", "deliveryChannel", "bookId", "channelSource", "mediaSource"], "test"),
        },
    }


def reply(key, user_id=USER_ID):
    if key == "configuracao_telas":
        return {"taskCenter": "https://h5.mojoreels.com/taskCenter.html", "rewardsCashOut": "https://h5.mojoreels.com/cashOutRedesign.html"}
    if key == "membro":
        return {"userId": user_id}
    if key == "entrar_earn":
        return {"entered": True}
    if key in {"experimentos", "experimentos_inicio"}:
        return {"list": [{"experimentCode": "mojoreels_rewards_experiment", "isAssignmentConfirmed": False, "experimentId": "test-experiment", "assignedGroupName": "test-group", "sceneId": "test-scene", "isFullRollout": False}]}
    if key == "confirmar_experimento":
        return {"confirmed": True, "experimentId": "test-experiment", "experimentCode": "mojoreels_rewards_experiment", "groupName": "test-group"}
    if key == "referenciador":
        return {"recorded": True}
    if key == "informar_risco":
        return {"hit": False, "envFlag": True}
    if key == "recompensas_app":
        return {"cashRewards": {"welcome": {"claimed": False, "available": True}}}
    if key == "saldo":
        return {"cashBalance": 12.5, "currency": "BRL"}
    return {}
