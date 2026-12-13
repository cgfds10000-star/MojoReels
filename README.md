# MojoReels Console

Site React para informar um Android ID e executar o fluxo de login anônimo do arquivo `mojoreels_request(10).py`. A resposta aparece organizada em campos, objetos e listas, com uma aba para o corpo original, cópia e download.

## Fluxo implementado

O arquivo fornecido contém **um endpoint**:

```text
POST https://api.mojoreels.com/api/v2/userapp/user/anonymouslogin
```

1. Valida e normaliza o Android ID: 16 caracteres hexadecimais, sem os três identificadores inválidos rejeitados pelo script.
2. Calcula `h1 = MD5(androidId)` e `CID = h1 + último caractere de MD5(h1)`.
3. Preenche `x-cid`, `x-ccid` e `deviceId` com o CID, e `x-deviceid` com o Android ID.
4. Atualiza `x-client-time-ms` e `x-appsflyerid` a cada execução.
5. Envia os mesmos campos do JSON compacto em UTF-8, com `requests`, timeout de conexão de 10 s e leitura de 30 s, sem redirecionamentos nem repetição automática.
6. Exibe o status HTTP e o corpo retornados pela API, inclusive erros e respostas em texto/HTML.

Os cabeçalhos e o corpo estão em `backend/mojo.py`. O token e o identificador de publicidade podem ser configurados no Railway. O Android ID e o GAID pessoais do arquivo fornecido **não foram incluídos no repositório público**. Para reproduzir também o valor específico do cabeçalho `x-gaid`, configure `MOJO_GAID` com o valor do seu ambiente; ele fica vazio por padrão. Os demais padrões de versão, modelo, idioma, fuso e sufixo AppsFlyer seguem o arquivo.

O endpoint de login anônimo pode iniciar uma sessão ou criar uma conta. Não há chamadas extras de saldo, tarefas, saque ou cadastro além desse fluxo, pois não constam no arquivo enviado. HTTP 200 não significa necessariamente sucesso do login: consulte os campos retornados pela API.

## Publicar no Railway

1. No Railway, crie um serviço usando este repositório do GitHub e a branch `main`.
2. O `railway.json` seleciona o `Dockerfile`. Ele compila o React e executa o backend com Gunicorn no mesmo serviço e domínio.
3. Na aba **Variables**, configure os valores desejados da tabela abaixo. Não use prefixo `VITE_` para valores privados.
4. Gere um domínio público em **Settings → Networking → Generate Domain**.

O processo lê a variável `PORT` injetada pelo Railway e escuta em `0.0.0.0`. O health check é `GET /healthz`. Não é necessário configurar um comando de start nem adicionar banco de dados. O health check verifica o servidor local, sem consultar a MojoReels.

| Variável | Padrão | Uso |
| --- | --- | --- |
| `SITE_USERNAME` | vazio | Usuário para proteger o acesso ao site; opcional, junto com `SITE_PASSWORD`. |
| `SITE_PASSWORD` | vazio | Senha de acesso; o navegador pede as credenciais antes de abrir o console. |
| `MOJO_TOKEN` | vazio | Cabeçalho `x-token`; o login anônimo do script também utiliza token vazio. |
| `MOJO_GAID` | vazio | Cabeçalho `x-gaid` do seu ambiente. |
| `MOJO_BRAND` | `Nubia` | Cabeçalho `x-brand`. |
| `MOJO_MODEL` | `NX809J` | Cabeçalho `x-model`. |
| `MOJO_APP_VERSION` | `1.0.4` | Cabeçalho `x-appversion`. |
| `MOJO_APPSFLYER_SUFFIX` | `8876254528026594189` | Parte após o timestamp no `x-appsflyerid`. |
| `MOJO_TIMEZONE` | `Asia/Shanghai` | Cabeçalho `x-client-timezone`, mantido como no script. |
| `MOJO_UTC_OFFSET_MINUTES` | `480` | Cabeçalho `x-client-utc-offset-minutes`. |
| `PORT` | `8000` | Porta do servidor; fornecida automaticamente pelo Railway. |

O formulário do console tem somente o campo Android ID. Credenciais configuradas no servidor não são enviadas pelo formulário nem incluídas nos detalhes da requisição. O corpo retornado pela própria API é mostrado integralmente, inclusive tokens que ela retornar. Não há persistência de respostas no servidor, cookies de sessão, localStorage ou logs de corpos das requisições.

## Executar localmente

Requer Python 3.12+ e Node.js 24.

```bash
python -m pip install -r requirements.txt
npm ci
npm run build
python -m gunicorn --config gunicorn.conf.py backend.app:app
```

Abra `http://localhost:8000`. Em Windows, use WSL para executar Gunicorn, ou rode o backend de desenvolvimento com `python -m flask --app backend.app run --port 8000`.

Durante o desenvolvimento do React, mantenha o backend na porta 8000 e execute `npm run dev` em outro terminal. O Vite encaminha `/api` e `/healthz` para o backend. O `.env.example` documenta as variáveis; arquivos `.env` não são carregados automaticamente pelo Gunicorn e nunca devem ser enviados ao GitHub.

## Verificações

```bash
python -m unittest discover -s tests -p 'test_*.py' -v
npm test
npm run build
```

Os testes substituem a API externa por respostas controladas: verificam o protocolo de envio, a validação, os erros HTTP e de rede, autenticação opcional, proteção de configurações privadas, exibição de objetos/listas, IDs numéricos longos, cópia do corpo original e bloqueio de envio duplicado. Eles não criam contas reais nem garantem que a API externa aceitará uma requisição de determinado IP ou dispositivo.

## API do próprio site

```http
POST /api/anonymous-login
Content-Type: application/json

{"androidId":"<ANDROID_ID_REAL>"}
```

A resposta do site contém `request` (metadados sem os cabeçalhos privados), `upstream` (status HTTP e duração) e `response` (formato, dados JSON e corpo original). Um HTTP de erro da MojoReels continua disponível em `upstream.status`; falhas de transporte do próprio site retornam 502 ou 504. Os campos organizados são lidos do corpo original com `lossless-json`, preservando todos os dígitos dos IDs e números.
