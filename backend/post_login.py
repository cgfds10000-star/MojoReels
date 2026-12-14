"""Validate the current anonymous session and read its wallet automatically."""

import base64
import http.client
import json
import re
import ssl
import time
from urllib.parse import urlencode, urlsplit
from backend.config import APP, H5_HEADERS, LOGIN_BUDGET_SECONDS, REQUEST_TIMEOUT_SECONDS

from backend.login_protocol import (
    API_HOSTS, ROTAS, ApiError, FlowError,
    MojoReelsApi, build_headers, compact, decode_response,
    money, validate_session,
)

LABELS = {"membro": "Validar usuário autenticado", "entrar_earn": "Abrir seção Earn", "saldo": "Consultar saldo"}


def extract_session(creation):
    """Use only the token/user returned together; never substitute the uploaded account."""
    if not 200 <= creation["upstream"]["status"] < 300:
        raise FlowError("O login anônimo retornou um erro HTTP; o pós-criação não foi iniciado.")
    envelope = creation["response"]["data"]
    if not isinstance(envelope, dict) or envelope.get("code") not in (200, "200"):
        raise FlowError("A API não confirmou o login anônimo com code=200.")
    data = envelope.get("data")
    if not isinstance(data, dict):
        raise FlowError("A resposta da criação não contém os dados da sessão.")
    candidates = [data]
    candidates.extend(value for key in ("user", "userInfo", "session") if isinstance(value := data.get(key), dict))
    tokens = []
    for obj in candidates:
        # anonymouslogin spells this field "acessToken" in the observed response.
        for key in ("acessToken", "accessToken", "access_token", "token", "bearer"):
            value = obj.get(key)
            if isinstance(value, str) and value.strip():
                value = value.strip()
                if value.lower().startswith("bearer "):
                    value = value[7:].strip()
                tokens.append(value)
    if not tokens:
        raise FlowError("A API não retornou um token de acesso em acessToken/accessToken.")
    if len(set(tokens)) != 1:
        raise FlowError("A resposta da API contém tokens de acesso divergentes.")
    token = tokens[0]
    if not re.fullmatch(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", token):
        raise FlowError("O token retornado pela criação não tem o formato JWT esperado pelo script.")
    try:
        encoded = token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)))
    except (ValueError, TypeError):
        raise FlowError("Não foi possível ler a identidade do token retornado.") from None
    user_ids = []
    for obj in candidates:
        for key in ("userId", "user_id", "uid"):
            value = obj.get(key)
            if isinstance(value, str) and value.strip():
                user_ids.append(value.strip())
    for key in ("userInfo", "user"):
        obj = data.get(key)
        if isinstance(obj, dict) and isinstance(obj.get("id"), str) and obj["id"].strip():
            user_ids.append(obj["id"].strip())
    if isinstance(claims, dict) and isinstance(claims.get("sub"), str) and claims["sub"]:
        user_ids.append(claims["sub"])
    if not user_ids or len(set(user_ids)) != 1:
        raise FlowError("O usuário e o token retornados pela criação não identificam uma única conta.")
    session = {"access_token": token, "user_id": user_ids[0]}
    if any(char in session["user_id"] for char in ("\r", "\n")):
        raise FlowError("A criação retornou um identificador de usuário inválido.")
    validate_session(session)
    returned_cids = [obj[key] for obj in candidates for key in ("cid", "cId") if key in obj]
    if not returned_cids:
        returned_cids = [creation["request"].get("cid")]
    if any(not isinstance(value, str) or not re.fullmatch(r"[0-9a-fA-F]{32,33}", value.strip()) for value in returned_cids):
        raise FlowError("A API retornou um CID inválido para continuar o login.")
    returned_cids = {value.strip() for value in returned_cids}
    if len(returned_cids) != 1:
        raise FlowError("A resposta da API contém CIDs divergentes para a sessão.")
    session["cid"] = returned_cids.pop()
    return session


def build_login_config(creation, session):
    """Build the current account's headers without env vars or captured credentials."""
    headers = {
        **H5_HEADERS,
        "x-brand": APP["brand"], "x-model": APP["model"],
        "x-appidentifier": APP["identifier"], "x-appname": APP["name"],
        "x-appversion": APP["version"], "x-syslanguagecode": APP["language"],
        "x-languagecode": APP["language"], "x-os": "Android",
        "x-client-timezone": APP["timezone"],
        "x-client-utc-offset-minutes": APP["utc_offset_minutes"],
        "x-cid": session["cid"], "x-ccid": session["cid"],
        "x-deviceid": creation["request"]["androidId"],
        "x-appsflyerid": creation["request"]["appsFlyerId"],
        "x-client-time-ms": "", "x-gaid": "",
        "content-type": "application/json", "content-length": "0",
        "x-token": "@BEARER_TOKEN@", "x-userid": "@USER_ID@", "x-d": "@USER_ID@",
        "cookie": "uid=@USER_ID@; accessToken=@RAW_TOKEN@",
    }
    return {"sessao": session, "headers": headers}


class LoginHttpClient:
    """Same ordered headers/compact bodies as the script; no disk logs or retries."""

    def __init__(self, config, steps):
        self.session = config["sessao"]
        self.base_headers = config["headers"]
        self.steps = steps
        self.deadline = time.monotonic() + LOGIN_BUDGET_SECONDS

    def _connect(self, host, timeout):
        return http.client.HTTPSConnection(host, timeout=timeout, context=ssl.create_default_context())

    def request(self, key, payload=None, *, params=None):
        if key not in ROTAS:
            raise FlowError("Rota fora do fluxo de login.")
        route = ROTAS[key]
        endpoint = route["url"]
        if params:
            endpoint += ("&" if "?" in endpoint else "?") + urlencode(params)
        url = urlsplit(endpoint)
        if url.scheme != "https" or url.hostname not in API_HOSTS:
            raise FlowError("Destino de API inesperado.")
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise FlowError("O tempo total do pós-criação foi esgotado. Nenhuma chamada foi repetida.")
        body = compact(payload).encode("utf-8") if payload is not None else b""
        headers = build_headers(route, self.session, body, self.base_headers)
        # Keep per-account query values out of the visible request metadata.
        visible_endpoint = f"https://{url.hostname}{url.path}"
        step = {
            "name": key, "label": LABELS[key], "state": "pending",
            "request": {"method": route["method"], "endpoint": visible_endpoint},
            "upstream": {"status": None, "durationMs": 0, "contentType": ""},
            "response": {"format": "text", "data": None, "raw": ""},
        }
        self.steps.append(step)
        connection = None
        started = time.monotonic()
        try:
            connection = self._connect(url.hostname, min(REQUEST_TIMEOUT_SECONDS, remaining))
            target = url.path + ("?" + url.query if url.query else "")
            connection.putrequest(route["method"], target, skip_host=True, skip_accept_encoding=True)
            for name, value in headers:
                connection.putheader(name, value)
            connection.endheaders(body if body else None)
            response = connection.getresponse()
            raw = response.read(4 * 1024 * 1024 + 1)
            if len(raw) > 4 * 1024 * 1024:
                raise FlowError("A resposta da API excedeu o tamanho permitido para esta etapa.")
            status = response.status
            step["upstream"].update(status=status, contentType=response.getheader("Content-Type", ""))
            try:
                decoded = decode_response(raw, response.getheader("Content-Encoding", ""))
            except FlowError:
                raise
            except Exception:
                raise FlowError(f"Não foi possível descompactar a resposta de {LABELS[key]}.") from None
            text = decoded.decode("utf-8-sig", errors="replace")
            step["response"]["raw"] = text
            try:
                envelope = json.loads(text)
            except ValueError:
                raise FlowError(f"A etapa {LABELS[key]} retornou HTTP {status} com conteúdo fora do formato JSON.") from None
            step["response"].update(format="json", data=envelope)
            code = envelope.get("code") if isinstance(envelope, dict) else None
            detail = ""
            if isinstance(envelope, dict):
                for field in ("msg", "message"):
                    value = envelope.get(field)
                    if isinstance(value, str) and value.strip():
                        detail = value.strip()
                        break
            if not 200 <= status < 300 or not isinstance(envelope, dict) or code not in (200, "200"):
                raise ApiError(f"A API recusou {LABELS[key]} (HTTP {status}, code={code}).", http_status=status, api_code=code, server_message=detail)
            step["state"] = "completed"
            return envelope.get("data")
        except (OSError, http.client.HTTPException, ssl.SSLError):
            step["state"] = "failed"
            raise FlowError(f"Falha de conexão em {LABELS[key]}. A chamada não foi repetida.") from None
        except FlowError:
            step["state"] = "failed"
            raise
        finally:
            step["upstream"]["durationMs"] = round((time.monotonic() - started) * 1000)
            if connection is not None:
                connection.close()


def continue_login(creation):
    result = {"state": "failed", "steps": [], "userId": None, "summary": None, "error": None}
    try:
        session = extract_session(creation)
        result["userId"] = session["user_id"]
        config = build_login_config(creation, session)
        client = LoginHttpClient(config, result["steps"])
        api = MojoReelsApi(client)
        api.member_info(session["user_id"])
        api.enter_earn()
        api.member_info(session["user_id"])
        wallet = api.wallet()
        money(wallet["cashBalance"])
        result["summary"] = {"userId": session["user_id"], "wallet": wallet}
        result["state"] = "completed"
    except FlowError as exc:
        result["error"] = str(exc)
        if result["steps"] and result["steps"][-1]["state"] == "completed":
            result["steps"][-1]["state"] = "failed"
    except (KeyError, TypeError, ValueError):
        result["error"] = "O login parou porque uma resposta da API não tem o formato esperado."
    return result
