"""Public client settings. Session credentials are always returned by the API."""

APP = {
    "brand": "Nubia",
    "model": "NX809J",
    "identifier": "com.reels.mojo.android",
    "name": "MojoReels",
    "version": "1.0.4",
    "language": "pt",
    "timezone": "Asia/Shanghai",
    "utc_offset_minutes": "480",
    "appsflyer_suffix": "8876254528026594189",
    "native_user_agent": "Dart/3.13 (dart:io)",
}

# Non-secret WebView profile from the supplied session file.
H5_HEADERS = {
    "host": "h5.mojoreels.com",
    "connection": "keep-alive",
    "sec-ch-ua-platform": '"Android"',
    "sec-ch-ua": '"Android WebView";v="129", "Not=A?Brand";v="8", "Chromium";v="129"',
    "sec-ch-ua-mobile": "?0",
    "x-tags": "",
    "accept": "application/json, text/plain, */*",
    "x-pre-production": "false",
    "country": "BR",
    "x-country": "BR",
    "user-agent": "Mozilla/5.0 (Linux; Android 9; SM-S908E Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/129.0.6668.70 Safari/537.36",
    "x-requested-with": APP["identifier"],
    "sec-fetch-site": "same-origin",
    "sec-fetch-mode": "cors",
    "sec-fetch-dest": "empty",
    "referer": "https://h5.mojoreels.com/cashOutRedesign.html",
    "accept-encoding": "gzip, deflate, br, zstd",
    "accept-language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
}

REQUEST_TIMEOUT_SECONDS = 30
LOGIN_BUDGET_SECONDS = 60
