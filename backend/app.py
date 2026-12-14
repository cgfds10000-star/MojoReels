import hmac
import os
from pathlib import Path
from urllib.parse import urlsplit

import requests
from flask import Flask, Response, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

from backend.mojo import anonymous_login, normalize_android_id
from backend.post_login import continue_login

DIST = Path(__file__).resolve().parent.parent / "dist"


def create_app():
    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = 4096
    app.json.ensure_ascii = False
    username = os.getenv("SITE_USERNAME", "")
    password = os.getenv("SITE_PASSWORD", "")
    if bool(username) != bool(password):
        raise RuntimeError("Configure SITE_USERNAME e SITE_PASSWORD juntos, ou deixe ambos vazios.")

    @app.before_request
    def protect_site():
        if request.path == "/healthz":
            return None
        if username and password:
            auth = request.authorization
            valid = (
                auth is not None
                and auth.type.lower() == "basic"
                and hmac.compare_digest((auth.username or "").encode(), username.encode())
                and hmac.compare_digest((auth.password or "").encode(), password.encode())
            )
            if not valid:
                return Response(
                    "Autenticação necessária.", 401,
                    {"WWW-Authenticate": 'Basic realm="MojoReels", charset="UTF-8"'},
                )
        if request.method == "POST":
            origin = request.headers.get("Origin")
            if origin and urlsplit(origin).netloc != request.host:
                return jsonify(error="Origem da requisição não autorizada."), 403

    @app.after_request
    def response_headers(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data:; font-src 'self'; connect-src 'self'; "
            "frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        )
        return response

    @app.get("/healthz")
    def health():
        return jsonify(status="ok")

    @app.post("/api/anonymous-login")
    def login():
        if not request.is_json:
            return jsonify(error="Envie um corpo JSON com androidId."), 415
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict) or set(payload) != {"androidId"}:
            return jsonify(error="Envie somente o campo androidId."), 400
        try:
            android_id = normalize_android_id(payload["androidId"])
        except ValueError as exc:
            return jsonify(error=str(exc)), 400
        try:
            # Upstream HTTP errors are data: keep the exact status and body in the envelope.
            result = anonymous_login(android_id)
            result["login"] = continue_login(result)
            return jsonify(result)
        except requests.Timeout:
            return jsonify(error="A API demorou demais para responder. Confira antes de executar novamente."), 504
        except requests.RequestException:
            return jsonify(error="Não foi possível conectar à API MojoReels. Verifique a rede do servidor."), 502

    @app.get("/")
    def index():
        return send_from_directory(DIST, "index.html")

    @app.get("/<path:path>")
    def assets(path):
        return send_from_directory(DIST, path)

    @app.errorhandler(HTTPException)
    def http_error(exc):
        return jsonify(error=exc.description), exc.code

    return app


app = create_app()
