"""Login protocol extracted from the supplied r12 script.

Only authentication/startup is included. Runtime credentials and SDK measurements
stay on the server. Upstream responses are kept in memory for the active request.
"""
from __future__ import annotations
import base64
import copy
import gzip
import hashlib
import json
import re
import time
import zlib
from urllib.parse import urlsplit
from decimal import Decimal, InvalidOperation

VERSAO = '2026.12.13-r12'


API_HOSTS = {'h5.mojoreels.com', 'api.mojoreels.com', 'attr.mojoreels.com', 'free-book.mojoreels.com'}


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
                       'host': 'api.mojoreels.com'}},
 'sdk_basico': {'order': ['user-agent', 'accept-encoding', 'content-type', 'content-length', 'host'],
                'overrides': {'user-agent': 'Dart/3.13 (dart:io)',
                              'accept-encoding': 'gzip',
                              'content-type': 'application/json',
                              'content-length': '0',
                              'host': 'attr.mojoreels.com'}}}


ROTAS = {'configuracao_global': {'method': 'GET',
                         'url': 'https://api.mojoreels.com/api/v1/configcenterapp/config/nocache/dictionary?code=GLOBAL_CONFIG',
                         'header_profile': 'app',
                         'headers': {'x-token': None,
                                     'x-userid': None,
                                     'x-d': None,
                                     'x-appsflyerid': None,
                                     'x-tags': '2'}},
 'configuracao_web': {'method': 'GET',
                      'url': 'https://api.mojoreels.com/api/v1/configcenterapp/config/nocache/dictionary?code=oss_web',
                      'header_profile': 'app',
                      'headers': {'x-token': None,
                                  'x-userid': None,
                                  'x-d': None,
                                  'x-appsflyerid': None,
                                  'x-tags': '2'}},
 'firebase_instancia': {'method': 'POST',
                        'url': 'https://attr.mojoreels.com/api/v1/attributionplatformapp/attribution/ReportFirebaseAppInstance',
                        'header_profile': 'app',
                        'headers': {'Host': 'attr.mojoreels.com',
                                    'x-token': None,
                                    'x-userid': None,
                                    'x-d': None,
                                    'x-appsflyerid': None,
                                    'x-tags': '2'}},
 'relatorio_instalacao': {'method': 'POST',
                          'url': 'https://attr.mojoreels.com/api/v1/attributionplatformapp/attribution/appreport',
                          'header_profile': 'sdk_basico'},
 'regras_risco': {'method': 'GET',
                  'url': 'https://api.mojoreels.com/api/v2/userapp/user/riskrule',
                  'header_profile': 'app'},
 'vincular_firebase': {'method': 'POST',
                       'url': 'https://api.mojoreels.com/api/v2/userapp/user/modifyfirebase',
                       'header_profile': 'app',
                       'headers': {'x-tags': '2'}},
 'catalogo_reels': {'method': 'GET',
                    'url': 'https://free-book.mojoreels.com/api/v1/mediaapp/reels?pageIndex=1&pageSize=20',
                    'header_profile': 'app',
                    'headers': {'Host': 'free-book.mojoreels.com', 'x-tags': '2'}},
 'catalogo_reels_sem_tags': {'method': 'GET',
                             'url': 'https://free-book.mojoreels.com/api/v1/mediaapp/reels?pageIndex=1&pageSize=20',
                             'header_profile': 'app',
                             'headers': {'Host': 'free-book.mojoreels.com'}},
 'info_appsflyer': {'method': 'GET',
                    'url': 'https://api.mojoreels.com/api/v1/attributionapp/attribution/appsflyerinfo',
                    'header_profile': 'app'},
 'configuracao_anuncios': {'method': 'GET',
                           'url': 'https://api.mojoreels.com/api/v1/adsapp/ads/adstrategys',
                           'header_profile': 'app'},
 'configuracao_telas': {'method': 'GET',
                        'url': 'https://api.mojoreels.com/api/v1/configcenterapp/config/nocache/dictionary?code=welfareConfig',
                        'header_profile': 'app',
                        'headers': {'x-token': None,
                                    'x-userid': None,
                                    'x-d': None,
                                    'x-appsflyerid': None,
                                    'x-tags': '2'}},
 'membro': {'method': 'GET',
            'url': 'https://api.mojoreels.com/api/v1/userapp/user/memberinfo',
            'header_profile': 'app'},
 'experimentos': {'method': 'POST',
                  'url': 'https://api.mojoreels.com/api/v1/novelflowmiddlegroundapp/experimentgrouping/configs',
                  'header_profile': 'app'},
 'experimentos_inicio': {'method': 'POST',
                         'url': 'https://api.mojoreels.com/api/v1/novelflowmiddlegroundapp/experimentgrouping/configs',
                         'header_profile': 'app',
                         'headers': {'x-tags': '2'}},
 'confirmar_experimento': {'method': 'POST',
                           'url': 'https://api.mojoreels.com/api/v1/novelflowmiddlegroundapp/experimentgrouping/assignment',
                           'header_profile': 'app'},
 'entrar_earn': {'method': 'POST',
                 'url': 'https://api.mojoreels.com/api/v1/cashapp/userprofile/sync',
                 'header_profile': 'app',
                 'headers': {'x-tags': '2'}},
 'referenciador': {'method': 'POST',
                   'url': 'https://api.mojoreels.com/api/v1/cashapp/attribution/reportreferrer',
                   'header_profile': 'app'},
 'painel': {'method': 'GET',
            'url': 'https://api.mojoreels.com/api/v1/cashapp/activity/panel?activeReached=false',
            'header_profile': 'app'},
 'recompensas_app': {'method': 'GET',
                     'url': 'https://api.mojoreels.com/api/v1/cashapp/rewards/home',
                     'header_profile': 'app'},
 'informar_risco': {'method': 'POST',
                    'url': 'https://api.mojoreels.com/api/v1/cashapp/risk/report',
                    'header_profile': 'app'},
 'indicador': {'method': 'GET',
               'url': 'https://api.mojoreels.com/api/v1/cashapp/rewards/badge',
               'header_profile': 'app'},
 'saldo': {'method': 'GET', 'url': 'https://h5.mojoreels.com/api/v1/cashapp/wallet/balance'}}


RISK_BOOLS = ('isEmulator', 'isRooted', 'isHooked', 'isDebuggable', 'isDualApp', 'isClonedApp', 'isGpServiceAbnormal', 'isWifiProxy', 'isVpnProxy', 'isEnvMismatch')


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
            f'user_id preenchido no JSON: {user_id!r}\n'
            f'user_id dentro do token (sub): {token_user_id!r}'
        )


def js_sha256(value):
    """Reproduz o SHA-256 do assinador H5, incluindo os pares UTF-16."""
    raw = value.encode('utf-16-le', 'surrogatepass')
    units = ''.join(chr(int.from_bytes(raw[i:i + 2], 'little'))
                    for i in range(0, len(raw), 2))
    return hashlib.sha256(units.encode('utf-8', 'surrogatepass')).hexdigest()


def sign_referrer(user_id, referrer, timestamp, secret):
    """Assina o referenciador no formato do app."""
    if not isinstance(timestamp, int) or timestamp <= 0:
        raise FlowError('timestamp inválido para o referenciador.')
    seed = f'referrer_report:{user_id}:{referrer}'
    return js_sha256(seed + str(timestamp) + secret)


def validate_risk(risk):
    """Valida os tipos dos sinais capturados sem alterar seus valores."""
    if not isinstance(risk, dict):
        raise FlowError('Preencha risk com o retorno real do aplicativo.')
    for key in RISK_BOOLS:
        if type(risk.get(key)) is not bool:
            raise FlowError(f'risk.{key} deve conter a medição booleana do aplicativo.')
    for key in ('deviceLanguage', 'timezone', 'integrityToken'):
        if not isinstance(risk.get(key), str):
            raise FlowError(f'risk.{key} deve ser uma string do retorno do aplicativo.')
    return copy.deepcopy(risk)


def validate_startup_context(value, headers, risk):
    """Valida somente dados de SDK fornecidos, vinculados à instalação atual."""
    required = ('identidade', 'perfil', 'firebase_app_instance', 'appreport',
                'riskrule', 'adstrategys', 'fcm_token')
    if not isinstance(value, dict):
        raise FlowError('inicializacao deve conter o objeto real da instalação.')
    missing = [name for name in required if name not in value or value[name] is None]
    if missing:
        raise FlowError('Dados de inicialização ausentes: ' + ', '.join(missing))
    context = copy.deepcopy(value)
    identity = context['identidade']
    if not isinstance(identity, dict):
        raise FlowError('inicializacao.identidade deve ser um objeto.')
    for name in ('cid', 'ccid', 'android_id', 'gaid', 'appsflyer_id', 'brand', 'model'):
        if not isinstance(identity.get(name), str) or not identity[name].strip():
            raise FlowError('Identificador da instalação ausente: ' + name)
    if identity['cid'] != headers['x-cid'] or identity['android_id'] != headers['x-deviceid']:
        raise FlowError('A inicialização pertence a outro CID ou Android ID; a sessão foi preservada.')
    if identity['ccid'] != identity['cid']:
        raise FlowError('O CCID da inicialização não corresponde ao CID informado.')
    if type(identity.get('utc_offset')) is not int or not -840 <= identity['utc_offset'] <= 840:
        raise FlowError('A instalação precisa informar utc_offset real em minutos.')
    profile = context['perfil']
    profile_names = set(RISK_BOOLS) | {'deviceLanguage', 'timezone'}
    if not isinstance(profile, dict) or set(profile) != profile_names:
        raise FlowError('inicializacao.perfil precisa conter os 12 sinais reais de userprofile/sync.')
    merged_risk = validate_risk({**risk, **profile})
    instance = context['firebase_app_instance']
    if not isinstance(instance, dict) or not isinstance(instance.get('app_instance_id'), str):
        raise FlowError('Falta o app_instance_id real emitido pelo Firebase.')
    if not isinstance(context['fcm_token'], str):
        raise FlowError('Falta o token FCM real da instalação.')
    report = context['appreport']
    report_names = {'app_visit_id', 'clip_id', 'event_type', 'channel_type', 'deep_link',
                    'o_referrer', 'ua', 'ccid', 'appsflyerId', 'install_time', 'click_time', 'app_info', 'dev_info'}
    if not isinstance(report, dict) or report_names - report.keys():
        raise FlowError('appreport está incompleto; forneça o corpo real do SDK.')
    if not isinstance(report['dev_info'], dict) or not isinstance(report['app_info'], dict):
        raise FlowError('appreport deve conter dev_info e app_info reais.')
    divergences = []
    for field, actual, expected in (
        ('appreport.ccid', report['ccid'], identity['ccid']),
        ('appreport.dev_info.dev_id', report['dev_info'].get('dev_id'), identity['android_id']),
        ('appreport.dev_info.gaid', report['dev_info'].get('gaid'), identity['gaid']),
    ):
        if actual != expected:
            divergences.append(field)
    if report['appsflyerId'] not in ('', identity['appsflyer_id']):
        divergences.append('appreport.appsflyerId')
    if divergences:
        raise FlowError(
            'Os identificadores de appreport não correspondem à instalação atual: '
            + ', '.join(divergences)
            + '. Forneça uma captura genuína da mesma instalação da sessão.'
        )
    query_fields = {
        'riskrule': {'mediaSource', 'region', 'language', 'isAbnormalAppInstall', 'isVpn',
                     'isRoot', 'hasSim', 'isUsbDebug', 'Gaid'},
        'adstrategys': {'deviceModel', 'osVersion', 'networkType', 'isVpn', 'ramSize', 'region',
                       'language', 'isRoot', 'screenResolution', 'deliveryChannel', 'bookId',
                       'channelSource', 'mediaSource'},
    }
    for name, fields in query_fields.items():
        query = context[name]
        if not isinstance(query, dict) or fields - query.keys() or any(not isinstance(v, str) for v in query.values()):
            raise FlowError('Forneça os parâmetros reais completos de ' + name + '.')
    if context['riskrule']['Gaid'] != identity['gaid']:
        raise FlowError('O Gaid de riskrule não corresponde à instalação.')
    updated_headers = dict(headers)
    updated_headers.update({
        'x-gaid': identity['gaid'], 'x-appsflyerid': identity['appsflyer_id'],
        'x-brand': identity['brand'], 'x-model': identity['model'],
        'x-client-timezone': profile['timezone'],
        'x-client-utc-offset-minutes': str(identity['utc_offset']),
    })
    return context, updated_headers, merged_risk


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

    def welfare_config(self) -> dict:
        result = self.client.request('configuracao_telas')
        if not isinstance(result, dict):
            raise FlowError('A API não retornou a configuração das telas de recompensas.')
        for name in ('taskCenter', 'rewardsCashOut'):
            value = result.get(name)
            if not isinstance(value, str) or urlsplit(value).scheme != 'https' or urlsplit(value).hostname != 'h5.mojoreels.com':
                raise FlowError('A configuração retornou um endereço inválido para ' + name + '.')
        return result

    def report_risk(self, risk: dict) -> dict:
        signals = validate_risk(risk)
        payload = {name: signals[name] for name in RISK_BOOLS if name != 'isClonedApp'}
        result = self.client.request('informar_risco', payload)
        if not isinstance(result, dict) or type(result.get('hit')) is not bool or type(result.get('envFlag')) is not bool:
            raise FlowError('risk/report não retornou um estado de ambiente válido.')
        if result['hit'] is True or result['envFlag'] is False:
            raise FlowError('A API informou uma restrição em risk/report. Confira a resposta da etapa no site.')
        return result

    def rewards_badge(self) -> dict:
        result = self.client.request('indicador')
        if not isinstance(result, dict):
            raise FlowError('A API retornou um indicador de recompensas inválido.')
        return result

    def global_config(self):
        return self.client.request('configuracao_global')

    def web_config(self, risk):
        return self.client.request('configuracao_web', params={'isVpn': str(int(risk['isVpnProxy']))})

    def initialize_sdk(self, context):
        if str((context.get('firebase_app_instance') or {}).get('app_instance_id', '')).strip():
            self.client.request('firebase_instancia', context['firebase_app_instance'])
        report = self.client.request('relatorio_instalacao', context['appreport'])
        if not isinstance(report, dict):
            raise FlowError('appreport não retornou dados válidos.')
        rules = self.client.request('regras_risco', params=context['riskrule'])
        if not isinstance(rules, dict):
            raise FlowError('riskrule não retornou dados válidos.')
        return {'firebase_enviado': bool(str((context.get('firebase_app_instance') or {}).get('app_instance_id', '')).strip()), 'appreport_enviado': True, 'appreport': report, 'riskrule': rules}

    def firebase_binding(self, token):
        return self.client.request('vincular_firebase', {'fcmToken': token})

    def content_catalogs(self):
        self.client.request('catalogo_reels')
        self.client.request('catalogo_reels_sem_tags')

    def attribution_queries(self, appsflyer_id, context=None):
        info = self.client.request('info_appsflyer', params={'appsflyerid': appsflyer_id})
        if context is not None:
            self.client.request('configuracao_anuncios', params=context['adstrategys'])
        return info

    def member_info(self, expected_user_id: str) -> dict:
        member = self.client.request('membro')
        if not isinstance(member, dict) or not isinstance(member.get('userId'), str):
            raise FlowError('memberinfo não retornou um userId válido para verificar a sessão.')
        if member['userId'] != expected_user_id:
            raise FlowError(f"A API autenticou uma conta diferente do user_id preenchido.\nuser_id no JSON: {expected_user_id!r}\nuserId retornado por memberinfo: {member['userId']!r}")
        return member

    def experiment_configs(self, with_tags=False) -> dict:
        result = self.client.request('experimentos_inicio' if with_tags else 'experimentos', {'experimentCodes': ['mojoreels_rewards_experiment']})
        if not isinstance(result, dict) or not isinstance(result.get('list'), list):
            raise FlowError('A API não retornou a lista de configurações do experimento.')
        return result

    def confirm_rewards_experiment(self, configs: dict) -> dict:
        experiments = [item for item in configs['list'] if isinstance(item, dict) and item.get('experimentCode') == 'mojoreels_rewards_experiment']
        if not experiments:
            return {'estado': 'nao_listado', 'confirmacao': None}
        if len(experiments) != 1:
            raise FlowError('O servidor retornou configurações duplicadas para o experimento.')
        experiment = experiments[0]
        if experiment.get('isAssignmentConfirmed') is True:
            return {'estado': 'ja_confirmado', 'configuracao': experiment, 'confirmacao': None}
        if experiment.get('isAssignmentConfirmed') is not False:
            raise FlowError('A configuração não informou se o grupo já está confirmado.')
        payload = {}
        for field, source in (('experimentId', 'experimentId'), ('experimentCode', 'experimentCode'), ('groupName', 'assignedGroupName'), ('sceneId', 'sceneId')):
            value = experiment.get(source)
            if not isinstance(value, str) or not value.strip():
                raise FlowError(f'O servidor não informou {source} na configuração do experimento.')
            payload[field] = value
        if type(experiment.get('isFullRollout')) is not bool:
            raise FlowError('O servidor não informou isFullRollout na configuração do experimento.')
        payload['isFullRollout'] = experiment['isFullRollout']
        result = self.client.request('confirmar_experimento', payload)
        if not isinstance(result, dict) or result.get('confirmed') is not True:
            raise FlowError('A API não confirmou a atribuição do experimento. Confira a resposta da etapa no site.')
        for field in ('experimentId', 'experimentCode', 'groupName'):
            if result.get(field) != payload[field]:
                raise FlowError('A confirmação do experimento diverge da configuração recebida.')
        return {'estado': 'confirmado', 'configuracao': experiment, 'confirmacao': result}

    def enter_earn(self, risk: dict) -> dict:
        """Abre o perfil Earn da sessão, conforme o userprofile/sync do HAR."""
        payload = validate_risk(risk)
        payload.pop('integrityToken', None)
        result = self.client.request('entrar_earn', payload)
        if not isinstance(result, dict) or result.get('entered') is not True:
            raise FlowError('A API não confirmou a abertura da seção Earn. Confira a resposta da etapa entrar_earn.')
        return result

    def report_referrer(self, payload: dict) -> dict:
        result = self.client.request('referenciador', payload)
        if not isinstance(result, dict) or type(result.get('recorded')) is not bool:
            raise FlowError('A API não informou o estado do referenciador. Confira a resposta da etapa no site.')
        return result

    def activity_panel(self) -> dict:
        result = self.client.request('painel')
        if not isinstance(result, dict):
            raise FlowError('A API retornou um painel de atividades inválido.')
        return result

    def wallet(self) -> dict:
        wallet = self.client.request('saldo')
        if not isinstance(wallet, dict) or 'cashBalance' not in wallet:
            raise FlowError('A API não retornou cashBalance.')
        return wallet

    def home(self, app: bool=False) -> dict:
        home = self.client.request('recompensas_app' if app else 'recompensas')
        if not isinstance(home, dict) or not isinstance(home.get('cashRewards'), dict):
            raise FlowError('A API não retornou cashRewards.')
        return home


def money(value):
    """Converte valores monetários sem aceitar valores negativos ou não finitos."""
    try:
        amount = Decimal(str(value))
        if not amount.is_finite() or amount < 0:
            raise InvalidOperation
        return amount
    except (ValueError, InvalidOperation):
        raise FlowError('A API retornou um valor monetário ausente ou inválido.') from None


class LoginFlow:

    def _prepare_earn(self) -> dict:
        """Usa a sessão retornada pela criação, sem recuperar nem gravar outro usuário."""
        if self.startup is None:
            raise FlowError('Configuração SDK ausente. Informe a instalação antes de preparar Earn.')
        screen_config = self.api.welfare_config()
        self.api.global_config()
        member = self.api.member_info(self.config['sessao']['user_id'])
        self.api.web_config(self.config['risk'])
        sdk_state = {'fornecido': self.startup is not None, 'firebase_enviado': False, 'appreport_enviado': False, 'fcm_enviado': False, 'anuncios_consultados': False}
        sdk_state.update(self.api.initialize_sdk(self.startup))
        configs = self.api.experiment_configs(with_tags=True)
        profile = self.api.enter_earn(self.config['risk'])
        member = self.api.member_info(self.config['sessao']['user_id'])
        if self.startup is not None and str(self.startup.get('fcm_token', '')).strip():
            self.api.firebase_binding(self.startup['fcm_token'])
            sdk_state['fcm_enviado'] = True
        self.api.content_catalogs()
        configs = self.api.experiment_configs()
        sdk_state['appsflyer'] = self.api.attribution_queries(self.config['headers']['x-appsflyerid'], self.startup)
        sdk_state['anuncios_consultados'] = self.startup is not None
        referrer = self.config['referrer']
        timestamp = time.time_ns() // 1000000
        try:
            attribution = self.api.report_referrer({'referrer': referrer, 'timestamp': timestamp, 'signature': sign_referrer(self.config['sessao']['user_id'], referrer, timestamp, self.config['assinatura_secret'])})
        except ApiError as error:
            if error.http_status != 400 or 'request expired' not in error.server_message.casefold():
                raise
            attribution = {'recorded': False, 'aviso': error.server_message, 'http_status': 400}
        experiment = self.api.confirm_rewards_experiment(configs)
        risk_result = self.api.report_risk(self.config['risk'])
        badge = self.api.rewards_badge()
        panel = self.api.activity_panel()
        home = self.api.home(app=True)
        self.store.write('earn_preparacao.json', {
            'versao_script': VERSAO,
            'origem_sessao': str(self.session_path),
            'configuracao_telas': screen_config,
            'user_id_verificado': member['userId'],
            'experimento': experiment,
            'inicializacao_sdk': sdk_state,
            'identificacao_completa': (
                sdk_state['firebase_enviado'] and sdk_state['appreport_enviado']
                and attribution['recorded'] is True
            ),
            'risco': risk_result, 'indicador': badge,
            'perfil': profile, 'referenciador': attribution,
            'painel': panel, 'recompensas': home, 'consulta': 1,
        })
        return home
