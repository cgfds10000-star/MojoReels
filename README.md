# MojoReels Console

Terminal React no estilo Termux: fundo preto, fonte monoespaçada e respostas JSON coloridas em sequência. Informe o Android ID na linha de comando inferior e pressione Enter ou Executar. O pós-criação usa sempre o token e o usuário retornados pela execução atual e continua com o comando `login` do script r12 fornecido.

O terminal mostra método, endpoint, status HTTP e corpo de cada resposta. O JSON recebe indentação sem arredondar IDs ou números; respostas em texto e JSON não padrão são preservados. Copiar e Salvar exportam a saída completa em texto. Limpar apaga a saída da tela. O histórico fica somente na memória da página.

## Fluxo implementado

O início do fluxo mantém o endpoint do primeiro arquivo fornecido:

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

O endpoint anônimo pode iniciar uma sessão ou criar uma conta. Depois dele, o servidor segue a lógica do comando `login` de `mojoreels(20261213-234953).py`: configurações → validação de `memberinfo` → inicialização SDK → sincronização do perfil → validação da mesma conta → configuração do aplicativo → referenciador → configuração recebida do servidor → validação de ambiente → estado da conta → saldo. As chamadas condicionais de Firebase e confirmação de configuração são mantidas como no script.

O protocolo original foi extraído em `backend/login_protocol.py`; o transporte e a integração com o site estão em `backend/post_login.py`. O pós-criação não expõe comandos de resgate de boas-vindas, saques, tarefas ou navegador.

O token e o usuário fixos do JSON enviado não são reutilizados. O token é lido de `data.acessToken` (grafia observada na API), com suporte também a `accessToken`, e o usuário vem de `userId` / identidade do JWT. O campo `email` pode estar vazio ou ausente; ele não é solicitado nem usado para autenticar. `refreshToken` não substitui o token de acesso.

Os cabeçalhos de autenticação e os cookies `uid` / `accessToken` são reconstruídos a partir da resposta atual. O CID retornado pela API é usado em `x-cid` e `x-ccid` no pós-criação; o CID enviado na primeira requisição permanece preservado nos metadados. Cada `memberinfo` precisa retornar o mesmo usuário antes de continuar. O status HTTP e o `code` do corpo são conferidos; uma recusa interrompe a execução e preserva as respostas já recebidas. A exceção de referenciador expirado continua como aviso, exatamente como no script.

## Configuração do login após a criação

No Railway, adicione **`MOJO_LOGIN_CONFIG_JSON`** com um objeto JSON privado contendo:

| Campo | Conteúdo |
| --- | --- |
| `headers` | Bloco de cabeçalhos do JSON de sessão fornecido. Token, usuário e CID vêm da resposta atual; Android ID vem do campo informado no site. Os cookies de autenticação também são reconstruídos. |
| `assinatura_secret` | Segredo do referenciador do seu ambiente. |
| `inicializacao` | Contexto real dos SDKs, com `identidade`, `perfil`, `firebase_app_instance`, `appreport`, `riskrule`, `adstrategys` e `fcm_token`. |
| `risk` | Opcional: campo `integrityToken` real, quando houver; os demais sinais vêm de `inicializacao.perfil`. |
| `referrer` | Opcional: usado quando o `appreport` não fornece `o_referrer`. |

**O JSON de sessão anexado não contém `inicializacao`.** O comando `login` do script exige esses dados. O contexto precisa pertencer ao mesmo CID e Android ID informados; Firebase, AppsFlyer, GAID e sinais de dispositivo não são inventados nem copiados de outra instalação. Se a configuração estiver ausente ou divergente, o site continua exibindo a resposta da criação e mostra **Login aguardando configuração**, sem afirmar que o pós-criação foi concluído.

A tela continua tendo somente o campo Android ID. Os dados privados são configurados no Railway, nunca no React ou em arquivos enviados ao repositório público. Todas as respostas aparecem em sequência no terminal. O saldo só aparece após a conclusão das validações do fluxo.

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
| `MOJO_LOGIN_CONFIG_JSON` | vazio | Configuração privada do pós-criação descrita acima; obrigatória para concluir o comando `login`. |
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

Os testes substituem a API externa por respostas controladas: verificam o protocolo de envio, a ordem completa do comando `login`, o uso do token retornado pela criação, bloqueio de troca de usuário, condições de Firebase e experimento, interrupção em erros de rede/API/ambiente, proteção de configurações privadas e leitura/cópia do histórico do terminal. Eles não criam contas reais nem garantem que a API externa aceitará uma requisição de determinado IP ou dispositivo.

## API do próprio site

```http
POST /api/anonymous-login
Content-Type: application/json

{"androidId":"<ANDROID_ID_REAL>"}
```

A resposta do site mantém `request`, `upstream` e `response` do login anônimo e acrescenta `login`: estado (`completed`, `failed` ou `configuration_required`), usuário atual, respostas das etapas, resumo e eventual erro. Uma falha posterior não apaga a resposta da criação. Os dados organizados são lidos do corpo original com `lossless-json`, preservando todos os dígitos dos IDs e números. O pós-criação tem orçamento de 90 s, timeout de até 30 s por chamada e nenhuma repetição automática.
