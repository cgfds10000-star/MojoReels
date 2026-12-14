"""Continue the supplied login command using the account just returned by anonymouslogin."""

import base64
import copy
import http.client
import json
import os
import re
import ssl
import time
from urllib.parse import urlencode, urlsplit

from backend.login_protocol import (
    API_HOSTS, HEADER_PROFILES, ROTAS, ApiError, FlowError, LoginFlow,
    MojoReelsApi, build_headers, compact, decode_response,
    money, validate_session, validate_startup_context,
)

LABELS = {
    "configuracao_telas": "Configuração das telas",
    "configuracao_global": "Configuração global",
    "membro": "Validar usuário autenticado",
    "configuracao_web": "Configuração web",
    "firebase_instancia": "Instância Firebase",
    "relatorio_instalacao": "Inicialização da instalação",
    "regras_risco": "Regras da instalação",
    "experimentos_inicio": "Configuração inicial do login",
    "entrar_earn": "Sincronizar perfil",
    "vincular_firebase": "Vincular Firebase",
    "catalogo_reels": "Catálogo inicial",
    "catalogo_reels_sem_tags": "Catálogo do aplicativo",
    "experimentos": "Configuração da sessão",
    "info_appsflyer": "Informações da instalação",
    "configuracao_anuncios": "Configuração do aplicativo",
    "referenciador": "Referenciador da instalação",
    "confirmar_experimento": "Confirmar configuração recebida",
    "informar_risco": "Validar ambiente informado",
    "indicador": "Indicadores da sessão",
    "painel": "Painel da conta",
    "recompensas_app": "Estado da conta",
    "saldo": "Consultar saldo",
}


class LoginConfigurationError(FlowError):
    pass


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


def load_login_config(creation, session):
    raw = os.getenv("MOJO_LOGIN_CONFIG_JSON", "").strip()
    if not raw:
        raise LoginConfigurationError(
            "Configure MOJO_LOGIN_CONFIG_JSON no Railway com headers, assinatura_secret e "
            "inicializacao da mesma instalação. O JSON de sessão enviado não contém os dados de SDK."
        )
    try:
        source = json.loads(raw)
    except ValueError:
        raise LoginConfigurationError("MOJO_LOGIN_CONFIG_JSON precisa conter um objeto JSON válido.") from None
    if not isinstance(source, dict):
        raise LoginConfigurationError("MOJO_LOGIN_CONFIG_JSON precisa conter um objeto JSON.")
    startup = source.get("inicializacao")
    if not isinstance(startup, dict):
        raise LoginConfigurationError("Adicione inicializacao com os dados reais dos SDKs em MOJO_LOGIN_CONFIG_JSON.")
    secret = source.get("assinatura_secret")
    if not isinstance(secret, str) or not secret.strip():
        raise LoginConfigurationError("Preencha assinatura_secret em MOJO_LOGIN_CONFIG_JSON.")
    base_headers = source.get("headers")
    if not isinstance(base_headers, dict) or any(not isinstance(k, str) or not isinstance(v, str) for k, v in base_headers.items()):
        raise LoginConfigurationError("Preencha headers com nomes e valores de texto em MOJO_LOGIN_CONFIG_JSON.")
    headers = {key.lower(): value for key, value in base_headers.items()}
    if any("\r" in value or "\n" in value for value in headers.values()):
        raise LoginConfigurationError("Os cabeçalhos configurados não podem conter quebras de linha.")
    headers.update({
        "x-cid": session["cid"],
        "x-ccid": session["cid"],
        "x-deviceid": creation["request"]["androidId"],
        "x-token": "@BEARER_TOKEN@", "x-userid": "@USER_ID@", "x-d": "@USER_ID@",
    })
    if "authorization" in headers:
        headers["authorization"] = "@BEARER_TOKEN@"
    cookies = [part.strip() for part in headers.get("cookie", "").split(";") if part.strip()]
    cookies = [part for part in cookies if part.split("=", 1)[0].strip().lower() not in {"uid", "accesstoken"}]
    headers["cookie"] = "; ".join(cookies + ["uid=@USER_ID@", "accessToken=@RAW_TOKEN@"])
    required = {"referer"} | {name.lower() for profile in HEADER_PROFILES.values() for name in profile["order"]}
    missing = sorted(required - headers.keys())
    if missing:
        raise LoginConfigurationError("Cabeçalho ausente em MOJO_LOGIN_CONFIG_JSON.headers: " + missing[0])
    profile = startup.get("perfil")
    if not isinstance(profile, dict):
        raise LoginConfigurationError("Preencha inicializacao.perfil com as medições reais da instalação.")
    supplied_risk = source.get("risk", {})
    if not isinstance(supplied_risk, dict):
        raise LoginConfigurationError("O campo risk precisa ser um objeto JSON.")
    risk = {**profile, "integrityToken": supplied_risk.get("integrityToken", "")}
    try:
        startup, headers, risk = validate_startup_context(startup, headers, risk)
    except (FlowError, KeyError, TypeError, ValueError) as exc:
        message = str(exc) if isinstance(exc, FlowError) else "Formato inválido na inicialização configurada."
        raise LoginConfigurationError(message) from None
    referrer = startup["appreport"].get("o_referrer") or source.get("referrer") or "utm_source=google-play&utm_medium=organic"
    if not isinstance(referrer, str):
        raise LoginConfigurationError("O referenciador configurado precisa ser texto.")
    return {
        "sessao": session, "headers": headers, "risk": risk, "inicializacao": startup,
        "referrer": referrer, "assinatura_secret": secret.strip(),
    }


class MemoryStore:
    def __init__(self):
        self.preparation = None

    def write(self, filename, value):
        if filename == "earn_preparacao.json":
            self.preparation = value


class LoginHttpClient:
    """Same ordered headers/compact bodies as the script; no disk logs or retries."""

    def __init__(self, config, steps):
        self.session = config["sessao"]
        self.base_headers = config["headers"]
        self.steps = steps
        self.deadline = time.monotonic() + 90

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
        # SDK query strings can contain installation identifiers; keep them server-side.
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
            connection = self._connect(url.hostname, min(30, remaining))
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
        config = load_login_config(creation, session)
        flow = LoginFlow()
        flow.config = config
        flow.startup = config["inicializacao"]
        flow.session_path = "Railway environment"
        flow.store = MemoryStore()
        flow.client = LoginHttpClient(config, result["steps"])
        flow.api = MojoReelsApi(flow.client)
        flow._prepare_earn()
        wallet = flow.api.wallet()
        money(wallet["cashBalance"])
        for step in result["steps"]:
            if step["name"] == "referenciador" and step["state"] == "failed":
                step["state"] = "warning"
        result["summary"] = {
            "userId": session["user_id"], "wallet": wallet,
            "experiment": flow.store.preparation["experimento"],
        }
        result["state"] = "completed"
    except LoginConfigurationError as exc:
        result["state"] = "configuration_required"
        result["error"] = str(exc)
    except FlowError as exc:
        result["error"] = str(exc)
        if result["steps"] and result["steps"][-1]["state"] == "completed":
            result["steps"][-1]["state"] = "failed"
    except (KeyError, TypeError, ValueError):
        result["error"] = "O pós-criação parou porque a configuração ou uma resposta não tem o formato esperado."
    return result
