"""The supplied anonymouslogin flow, with private configuration kept on the server."""

import hashlib
import json
import re
import time

import requests
from backend.config import APP

URL = "https://api.mojoreels.com/api/v2/userapp/user/anonymouslogin"
INVALID_IDS = {"0123456789abcdef", "0000000000000000", "9774d56d682e549c"}


def normalize_android_id(value):
    if not isinstance(value, str):
        raise ValueError("Informe um Android ID válido com 16 caracteres hexadecimais.")
    value = value.strip().lower()
    if not re.fullmatch(r"[0-9a-f]{16}", value) or value in INVALID_IDS:
        raise ValueError("Informe um Android ID válido com 16 caracteres hexadecimais.")
    return value


def make_cid(android_id):
    seed = normalize_android_id(android_id)
    h1 = hashlib.md5(seed.encode("utf-8")).hexdigest()
    h2 = hashlib.md5(h1.encode("utf-8")).hexdigest()
    return h1 + h2[-1]


def build_request(android_id):
    android_id = normalize_android_id(android_id)
    cid = make_cid(android_id)
    timestamp_ms = str(time.time_ns() // 1_000_000)
    suffix = APP["appsflyer_suffix"]
    headers = {
        "user-agent": APP["native_user_agent"],
        "x-ccid": cid,
        "x-brand": APP["brand"],
        "accept-encoding": "gzip",
        "x-model": APP["model"],
        "x-tags": "2",
        "x-appidentifier": APP["identifier"],
        "content-type": "application/json",
        "x-token": "",
        "x-cid": cid,
        "x-appname": APP["name"],
        "x-syslanguagecode": APP["language"],
        "x-appversion": APP["version"],
        "x-languagecode": APP["language"],
        "x-client-utc-offset-minutes": APP["utc_offset_minutes"],
        "x-client-timezone": APP["timezone"],
        # Android ID does not reveal an advertising ID; do not invent one.
        "x-gaid": "",
        "x-deviceid": android_id,
        "x-os": "Android",
        "x-client-time-ms": timestamp_ms,
        "x-appsflyerid": f"{timestamp_ms}-{suffix}",
    }
    payload = {
        "deviceId": cid,
        "inviteCode": "",
        "appsflyerId": "",
        "fcmToken": "",
        "source": "",
    }
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return headers, body


def anonymous_login(android_id):
    headers, body = build_request(android_id)
    started = time.monotonic()
    # One request, no redirects and no automatic retry, just like the Python source.
    response = requests.post(URL, headers=headers, data=body, timeout=(10, 30), allow_redirects=False)
    elapsed = round((time.monotonic() - started) * 1000)
    raw = response.text
    try:
        data = response.json()
        response_format = "json"
    except ValueError:
        data = None
        response_format = "text"
    return {
        "request": {
            "method": "POST",
            "endpoint": URL,
            "androidId": normalize_android_id(android_id),
            "cid": headers["x-cid"],
            "appsFlyerId": headers["x-appsflyerid"],
            "timestampMs": headers["x-client-time-ms"],
        },
        "upstream": {
            "status": response.status_code,
            "durationMs": elapsed,
            "contentType": response.headers.get("Content-Type", ""),
        },
        "response": {"format": response_format, "data": data, "raw": raw},
    }
