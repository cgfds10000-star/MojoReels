"""The supplied anonymouslogin flow, with private configuration kept on the server."""

import hashlib
import json
import os
import re
import time

import requests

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
    suffix = os.getenv("MOJO_APPSFLYER_SUFFIX", "8876254528026594189")
    headers = {
        "user-agent": "Dart/3.13 (dart:io)",
        "x-ccid": cid,
        "x-brand": os.getenv("MOJO_BRAND", "Nubia"),
        "accept-encoding": "gzip",
        "x-model": os.getenv("MOJO_MODEL", "NX809J"),
        "x-tags": "2",
        "x-appidentifier": "com.reels.mojo.android",
        "content-type": "application/json",
        "x-token": os.getenv("MOJO_TOKEN", ""),
        "x-cid": cid,
        "x-appname": "MojoReels",
        "x-syslanguagecode": "pt",
        "x-appversion": os.getenv("MOJO_APP_VERSION", "1.0.4"),
        "x-languagecode": "pt",
        "x-client-utc-offset-minutes": os.getenv("MOJO_UTC_OFFSET_MINUTES", "480"),
        "x-client-timezone": os.getenv("MOJO_TIMEZONE", "Asia/Shanghai"),
        # The captured advertising ID is intentionally supplied through Railway.
        "x-gaid": os.getenv("MOJO_GAID", ""),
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
