# MojoReels Terminal

Terminal estilo Termux para informar somente o **Android ID** e ler as respostas da API. O login usa automaticamente o token, usuário e CID retornados na execução atual. Não é preciso preencher variáveis `MOJO_*` no Railway ou editar uma sessão JSON.

## Fluxo automático

| Etapa | Chamada | Comportamento |
| --- | --- | --- |
| 1 | `POST /api/v2/userapp/user/anonymouslogin` | Deriva o CID do Android ID e obtém a sessão. |
| 2 | `GET /api/v1/userapp/user/memberinfo` | Envia o token atual e confirma que a API autenticou o mesmo usuário. |
| 3 | `POST /api/v1/cashapp/userprofile/sync` | Solicita a abertura de Earn e exige `entered: true` no retorno. |
| 4 | `GET /api/v1/userapp/user/memberinfo` | Confere novamente o usuário autenticado. |
| 5 | `GET /api/v1/cashapp/wallet/balance` | Consulta o saldo após a confirmação de abertura de Earn. |

`acessToken` é o nome observado no retorno da API; `accessToken` também é aceito. `refreshToken` não é usado como token de acesso. E-mail e senha da conta MojoReels não são solicitados.

O token é aplicado em `x-token` e no cookie `accessToken`; o usuário é aplicado em `x-userid`, `x-d` e `uid`; o CID retornado é aplicado em `x-cid` e `x-ccid`. O Android ID vem do campo informado. Horários são atualizados por chamada e o AppsFlyer ID da execução acompanha o pós-login. A requisição anônima sempre começa com `x-token` vazio.

Este fluxo valida a sessão retornada pelo login anônimo e tenta abrir Earn antes da consulta de saldo, resolvendo a etapa ausente indicada por “Conta Earn não encontrada”. A chamada inicial de `userprofile/sync` envia JSON vazio (`{}`), sem inventar medições de root, VPN ou integridade do dispositivo. Só continua se a API confirmar `entered: true`. A aceitação desse corpo mínimo precisa ser verificada na API real; caso ela exija dados adicionais do aparelho, sua resposta completa é exibida no terminal e a consulta de saldo não é enviada. Não há repetição automática do POST.

Não é executada a preparação completa de Firebase e dos demais SDKs do script anterior. Nenhum GAID, token Firebase ou sinal de integridade é inventado a partir do Android ID. O GAID fica vazio quando não foi fornecido pelo dispositivo.

## Configuração no Git

Os valores fixos do cliente — modelo, versão, idioma, fuso, perfil WebView e timeouts — ficam em **`backend/config.py`**. Eles podem ser atualizados no GitHub. Credenciais de sessão e identificadores de conta são obtidos pela API a cada execução e não são gravados no Git.

As variáveis antigas `MOJO_TOKEN`, `MOJO_GAID` e `MOJO_LOGIN_CONFIG_JSON` não são mais lidas pelo código. Podem ser removidas do Railway. Não há segredo de assinatura nem JSON de inicialização obrigatório para este fluxo de login.

`SITE_USERNAME` e `SITE_PASSWORD` servem apenas à proteção opcional do acesso ao próprio terminal. Não são credenciais MojoReels e não são necessárias para o login automático. Se essa proteção já estiver configurada, ela continua funcionando; seus valores ficam fora do repositório público.

## Railway

1. Conecte este repositório e a branch `main`.
2. O `railway.json` seleciona o `Dockerfile`, que compila o React e inicia o backend com Gunicorn.
3. Gere um domínio público em Settings → Networking.

Nenhuma variável manual é necessária. O Railway fornece `PORT` automaticamente. O health check é `/healthz`.

## Usar o terminal

Informe o Android ID e pressione Enter ou Executar. As respostas aparecem em sequência com método, endpoint, status HTTP e JSON colorido. Copiar e Salvar exportam todo o histórico visível; Limpar apaga a saída. O histórico fica apenas na memória da página.

Uma recusa de API ou uma divergência de usuário interrompe o fluxo e preserva as respostas recebidas. HTTP 200 não é suficiente: o código de retorno e o usuário são conferidos. Não há repetição automática. Uma falha na consulta de saldo é mostrada como falha da etapa; nenhum saldo é inventado.

## Executar localmente

Requer Python 3.12+ e Node.js 24.

```bash
python -m pip install -r requirements.txt
npm ci
npm run build
python -m gunicorn --config gunicorn.conf.py backend.app:app
```

Abra `http://localhost:8000`. No Windows, use WSL ou o servidor de desenvolvimento `python -m flask --app backend.app run --port 8000`. Para desenvolver o React, execute `npm run dev` em outro terminal com o backend na porta 8000.

## Verificações

```bash
python -m unittest discover -s tests -p 'test_*.py' -v
npm test
npm run build
```

Os testes usam respostas controladas e verificam login sem variáveis, leitura de `acessToken`, uso do CID retornado, cookies por conta, bloqueio de troca de usuário, erros de API/rede e preservação da saída. Não criam contas reais nem garantem que a API aceitará determinado IP ou dispositivo.

## API do site

```http
POST /api/anonymous-login
Content-Type: application/json

{"androidId":"<ANDROID_ID_REAL>"}
```

A resposta contém `request`, `upstream` e `response` do login anônimo, além de `login` com estado (`completed` ou `failed`), usuário, respostas das etapas, resumo e eventual erro. O pós-login tem orçamento de 60 s e timeout de até 30 s por chamada. Respostas e tokens não são persistidos no servidor, localStorage ou logs de corpos das requisições.
