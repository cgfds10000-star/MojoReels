"""Authentication and wallet protocol from the supplied Python script.

Public header defaults are versioned in config.py. Per-account identifiers and
tokens are populated at runtime from anonymouslogin, without SDK initialization.
"""
from __future__ import annotations
import base64
import gzip
import json
import re
import time
import zlib
from decimal import Decimal, InvalidOperation
from backend.config import APP

API_HOSTS = {'api.mojoreels.com', 'h5.mojoreels.com'}


HEADER_PROFILES = {'h5': {'order': ['Host',
                  'Connection',
                  'sec-ch-ua-platform',
                  'sec-ch-ua',
                  'x-token',
                  'sec-ch-ua-mobile',
                  'x-tags',
                  'x-model',
                  'Accept',
                  'x-deviceId',
                  'x-cCid',
                  'x-d',
                  'X-Pre-Production',
                  'X-AppVersion',
                  'country',
                  'X-CId',
                  'x-brand',
                  'X-AppIdentifier',
                  'X-AppName',
                  'User-Agent',
                  'x-country',
                  'x-userId',
                  'x-languagecode',
                  'X-OS',
                  'X-Requested-With',
                  'Sec-Fetch-Site',
                  'Sec-Fetch-Mode',
                  'Sec-Fetch-Dest',
                  'Referer',
                  'Accept-Encoding',
                  'Accept-Language',
                  'Cookie']},
 'app': {'order': ['user-agent',
                   'x-ccid',
                   'x-brand',
                   'accept-encoding',
                   'x-model',
                   'x-appidentifier',
                   'content-type',
                   'x-token',
                   'x-cid',
                   'x-appname',
                   'x-client-time-ms',
                   'x-appsflyerid',
                   'x-syslanguagecode',
                   'x-appversion',
                   'x-languagecode',
                   'content-length',
                   'host',
                   'x-client-utc-offset-minutes',
                   'x-client-timezone',
                   'x-gaid',
                   'x-userid',
                   'x-deviceid',
                   'x-d',
                   'x-os'],
         'overrides': {'user-agent': 'Dart/3.13 (dart:io)',
                       'x-ccid': '@APP_CID@',
                       'accept-encoding': 'gzip',
                       'host': 'api.mojoreels.com'}}}

HEADER_PROFILES["app"]["overrides"]["user-agent"] = APP["native_user_agent"]

ROTAS = {'membro': {'method': 'GET',
            'url': 'https://api.mojoreels.com/api/v1/userapp/user/memberinfo',
            'header_profile': 'app'},
 'entrar_earn': {'method': 'POST',
                'url': 'https://api.mojoreels.com/api/v1/cashapp/userprofile/sync',
                'header_profile': 'app', 'headers': {'x-tags': '2'}},
 'saldo': {'method': 'GET', 'url': 'https://h5.mojoreels.com/api/v1/cashapp/wallet/balance'}}

class FlowError(Exception):
    """Erro esperado de configuração, resposta de API ou regra do fluxo."""

class ApiError(FlowError):
    """Erro da API com status separado da mensagem para decisões específicas."""

    def __init__(self, message, *, http_status, api_code=None, server_message=''):
        super().__init__(message)
        self.http_status = http_status
        self.api_code = api_code
        self.server_message = server_message

def compact(value):
    """Serializa o corpo JSON no mesmo formato compacto da captura."""
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False)

def validate_session(session: dict) -> None:
    """Compara o sub quando informado; a API verifica a validade da sessão."""
    token = session.get('access_token', '')
    user_id = session.get('user_id', '')
    try:
        segment = token.split('.')[1]
        claims = json.loads(base64.urlsafe_b64decode(segment + '=' * (-len(segment) % 4)))
    except (IndexError, ValueError, TypeError):
        raise FlowError('access_token inválido na configuração da sessão.') from None
    if not isinstance(claims, dict):
        raise FlowError('O conteúdo do token deve ser um objeto JSON.')
    token_user_id = claims.get('sub')
    if token_user_id not in (None, '') and token_user_id != user_id:
        raise FlowError(
            'O token e o user_id pertencem a sessões diferentes.\n'
            f'user_id retornado pela criação: {user_id!r}\n'
            f'user_id dentro do token (sub): {token_user_id!r}'
        )

def build_headers(route: dict, session: dict, body: bytes,
                  base_headers: dict) -> list[tuple[str, str]]:
    """Combina a base, o perfil e os ajustes da rota com a sessão atual."""
    profile = HEADER_PROFILES[route.get('header_profile', 'h5')]
    values = {**base_headers, **profile.get('overrides', {})}
    order = list(profile['order'])
    if route.get('method') == 'GET' and route.get('header_profile') == 'app':
        # Os GETs nativos capturados não enviam headers de corpo vazio.
        order = [name for name in order if name.lower() not in {'content-type', 'content-length'}]
    for name, value in route.get('headers', {}).items():
        if value is None:
            order = [key for key in order if key.lower() != name.lower()]
        else:
            values[name.lower()] = value
            if not any(key.lower() == name.lower() for key in order):
                order.append(name)
    for name, previous in route.get('after', {}).items():
        order.remove(name)
        order.insert(order.index(previous) + 1, name)
    replacements = {'@BEARER_TOKEN@': 'Bearer ' + session['access_token'],
                    '@RAW_TOKEN@': session['access_token'],
                    '@USER_ID@': session['user_id'],
                    '@APP_CID@': base_headers['x-cid']}
    timestamp_ms = str(time.time_ns() // 1_000_000)
    result = []
    for key in order:
        value = values[key.lower()]
        for marker, replacement in replacements.items():
            value = value.replace(marker, replacement)
        if key.lower() == 'content-length':
            value = str(len(body))
        elif key.lower() == 'x-client-time-ms':
            value = timestamp_ms
        elif key.lower() == 'x-appsflyerid':
            if not re.fullmatch(r'\d+-\d+', value):
                raise FlowError('Use x-appsflyerid no formato timestamp-sufixo numérico.')
            # Identificador da instalação: o app mantém o valor fixo entre chamadas.
            # Apenas x-client-time-ms acompanha o horário de cada requisição.
        result.append((key, value))
    return result

def decode_response(raw, encoding):
    """Descompacta a resposta conforme Content-Encoding, inclusive combinações."""
    for codec in reversed([item.strip().lower() for item in encoding.split(',') if item.strip()]):
        if codec in ('gzip', 'x-gzip'):
            raw = gzip.decompress(raw)
        elif codec == 'deflate':
            try:
                raw = zlib.decompress(raw)
            except zlib.error:
                raw = zlib.decompress(raw, -zlib.MAX_WBITS)
        elif codec == 'br':
            try:
                import brotli
            except ImportError:
                raise FlowError('Instale o descompactador: python -m pip install brotli zstandard') from None
            raw = brotli.decompress(raw)
        elif codec == 'zstd':
            try:
                import zstandard
            except ImportError:
                raise FlowError('Instale o descompactador: python -m pip install brotli zstandard') from None
            import io
            with zstandard.ZstdDecompressor().stream_reader(io.BytesIO(raw)) as reader:
                raw = reader.read()
        elif codec != 'identity':
            raise FlowError('Content-Encoding sem suporte: ' + codec)
    return raw

class MojoReelsApi:
    """Mapeia as rotas e valida o formato dos dados retornados."""

    def __init__(self, client: HttpClient):
        self.client = client

    def member_info(self, expected_user_id: str) -> dict:
        member = self.client.request('membro')
        if not isinstance(member, dict) or not isinstance(member.get('userId'), str):
            raise FlowError('memberinfo não retornou um userId válido para verificar a sessão.')
        if member['userId'] != expected_user_id:
            raise FlowError(f"A API autenticou uma conta diferente do user_id retornado pela criação.\nuser_id no JSON: {expected_user_id!r}\nuserId retornado por memberinfo: {member['userId']!r}")
        return member

    def wallet(self) -> dict:
        wallet = self.client.request('saldo')
        if not isinstance(wallet, dict) or 'cashBalance' not in wallet:
            raise FlowError('A API não retornou cashBalance.')
        return wallet

    def enter_earn(self) -> dict:
        # No device security measurements can be derived from an Android ID.
        # Ask the server to open Earn without asserting root/VPN/integrity values.
        result = self.client.request('entrar_earn', {})
        if not isinstance(result, dict) or result.get('entered') is not True:
            raise FlowError('A API não confirmou a abertura da seção Earn (entered=true). Confira a resposta da etapa userprofile/sync.')
        return result

def money(value):
    """Converte valores monetários sem aceitar valores negativos ou não finitos."""
    try:
        amount = Decimal(str(value))
        if not amount.is_finite() or amount < 0:
            raise InvalidOperation
        return amount
    except (ValueError, InvalidOperation):
        raise FlowError('A API retornou um valor monetário ausente ou inválido.') from None
