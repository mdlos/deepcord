<img width="100%" src="https://capsule-render.vercel.app/api?type=waving&color=02A6F4&height=120&section=header"/>
<h1 align="center">Projeto de Engenharia de Software | DEEPCORD</h1>

<div align="center">
  <img src="https://img.shields.io/static/v1?label=STATUS&message=EM%20DESENVOLVIMENTO&color=02A6F4&style=for-the-badge" alt="Status: Em Desenvolvimento"/>
  <img src="https://img.shields.io/badge/Python-3.10+-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python"/>
  <img src="https://img.shields.io/badge/aiohttp-WebSockets-2C5BB4?style=for-the-badge&logo=aiohttp&logoColor=white" alt="aiohttp"/>
  <img src="https://img.shields.io/badge/MySQL-8.4-4479A1?style=for-the-badge&logo=mysql&logoColor=white" alt="MySQL"/>
  <img src="https://img.shields.io/badge/Ollama-IA%20Local-000000?style=for-the-badge" alt="Ollama"/>
</div>

<p align="center">
  <a href="#objetivo">Objetivo</a> •
  <a href="#arquitetura">Arquitetura</a> •
  <a href="#funcionalidades">Funcionalidades</a> •
  <a href="#requisitos">Requisitos</a> •
  <a href="#tecnologias">Tecnologias</a> •
  <a href="#variantes">Servidores</a> •
  <a href="#estrutura">Estrutura</a> •
  <a href="#banco-de-dados">Banco de Dados</a> •
  <a href="#api-protocolo">API &amp; WebSocket</a> •
  <a href="#execucao">Como Executar</a> •
  <a href="#comandos-ia">Comandos de IA</a>
</p>

---

<a id="objetivo"></a>
## Objetivo do Projeto

O **DeepCord** é uma plataforma web de comunicação em tempo real e produtividade acadêmica desenvolvida em Python (`aiohttp` + WebSockets) com suporte a **persistência em MySQL** (ou JSON para uso local simplificado) e **inteligência artificial local integrada via Ollama**.

O sistema reúne, em uma única interface responsiva (com tema claro e escuro), recursos de mensageria instantânea em salas públicas e privadas, chat privado, compartilhamento de arquivos, organização de agenda e disciplinas, biblioteca de materiais e um **orquestrador multi-agente com RAG** capaz de consultar documentos, analisar código, interpretar imagens e transcrever áudios.

### Visão Geral das Interfaces Web

| Rota | Arquivo (`server/public/`) | Finalidade |
| :--- | :--- | :--- |
| `/` | `index.html` | Página inicial / dashboard com visão de salas disponíveis e busca rápida |
| `/login` | `login.html` | Autenticação, cadastro de novos usuários e opção de lembrar usuário |
| `/chat` | `chat.html` | Workspace principal com 5 abas: **Salas**, **Agenda**, **Disciplinas**, **Materiais** e **Usuários**, além do modal de IA/Orquestrador, perfil e configurações |
| `/admin/login` | `admin_login.html` | Tela de autenticação restrita para administradores |
| `/admin` | `admin.html` | Painel administrativo para gestão de usuários, redefinição de senhas e administração de salas |

---

<a id="arquitetura"></a>
## Arquitetura do Sistema

O DeepCord adota uma arquitetura assíncrona baseada em `aiohttp` (`asyncio`), onde um único servidor Python serve os arquivos estáticos do frontend, a API REST HTTP e o canal bidirecional WebSocket (`/ws`) autenticado por cookie de sessão na porta configurável via `DEEPCORD_PORT` (padrão `8081`).

```mermaid
flowchart LR
    CLIENT["Navegador Web (HTML5, tokens.css, js/common.js)"]
    SERVER["Servidor aiohttp - src/deepcord/ ou server/server_admin*.py"]
    MYSQL[("MySQL 8.4 (database.py - 9 tabelas)")]
    JSON[("JSON Local atomico (server/user_data.json)")]
    DISK[("Disco Local (uploads/ e conhecimento/)")]
    OLLAMA["Ollama Local API (DEEPCORD_OLLAMA_HOST)"]
    ORQ["Orquestrador Multi-Agente (orchestrator.py)"]
    WHISPER["faster-whisper singleton (CPU int8 - PT)"]

    CLIENT -->|"HTTP REST + Headers de Seguranca"| SERVER
    CLIENT <-->|"WebSocket /ws (cookie session_token)"| SERVER
    SERVER -->|"DEEPCORD_STORAGE=mysql"| MYSQL
    SERVER -->|"DEEPCORD_STORAGE=json"| JSON
    SERVER -->|"Anexos e Materiais"| DISK
    SERVER -->|"/ia -> /api/generate (phi3)"| OLLAMA
    SERVER -->|"/orq e /api/orq/upload"| ORQ
    ORQ -->|"Tool Calling /api/chat e /api/generate"| OLLAMA
    ORQ -->|"Busca RAG"| DISK
    SERVER -->|"Transcrição assincrona to_thread"| WHISPER
```

### Fluxo de Comunicação e IA
1. **HTTP + WebSocket**: o login (`session_token` `HttpOnly`), cadastro, painel admin (`admin_token` `HttpOnly` com TTL), consulta de modelos Ollama, listagem de materiais e upload direto para o orquestrador ocorrem via HTTP REST; mensagens em sala (isoladas por membresia no `broadcast`), DMs, criação/gestão de salas, arquivos no chat, agenda, disciplinas e perfil trafegam via JSON no WebSocket `/ws`.
2. **Arquitetura Modular (`src/deepcord/`)**: o pacote `src/deepcord/` organiza configuração por ambiente (`config.py`), segurança PBKDF2 (`security.py`), modelos de domínio (`domain/`), camada de persistência unificada via *Repository Pattern* (`repositories/` para `mysql` e `json`), serviços (`sessions.py`, `files.py`), hub/dispatcher WebSocket (`ws/`), middlewares HTTP (`api/middlewares.py`) e a factory `create_app()` (`app.py`).
3. **IA Direta (`/ia`)**: o servidor consulta `/api/generate` no Ollama (modelo padrão `phi3`, selecionável por requisição sem mutar o modelo global) e publica a resposta no chat como `IA DeepCord`.
4. **Orquestrador Multi-Agente (`/orq`)**: o módulo `server/orchestrator.py` envia a solicitação ao modelo `refinedneuro/refinedtoolcallv5-3b` via `/api/chat` com *tool calling* estruturado e parser JSON balanceado, decidindo automaticamente entre `buscar_arquivos` (RAG restrito a `server/conhecimento/`), `consultar_especialista` (allowlist: `qwen2.5-coder`, `llava-phi3` ou `phi3`) ou `responder_direto`, sintetizando a resposta como `Orquestrador`.

---

<a id="funcionalidades"></a>
## Funcionalidades Implementadas

### Comunicação em Tempo Real
- **Chat via WebSocket** com entrega instantânea e emissão de eventos de digitação (*typing*) no servidor.
- **Salas Públicas e Privadas**: criação, ingresso por senha, gerenciamento de membros (adicionar/expulsar), limpeza de histórico (por janela de horas ou limpeza total) e exclusão de salas (com proteção para a sala padrão `geral`).
- **Mensagens Privadas (DM)** com envio direto entre usuários e persistência de histórico.
- **Envio e Gerenciamento de Arquivos**: upload e compartilhamento de documentos, imagens, áudios e vídeos (limite de até **50 MB** por requisição HTTP no servidor e limite de **25 MB** no envio via WebSocket no cliente), download via `/uploads/{filename}`, inserção rápida de emojis e exclusão de mensagens e arquivos.

### Inteligência Artificial e Orquestrador Multi-Agente (RAG)
- **IA Direta (`/ia <pergunta>`)**: consulta direta a modelos locais hospedados no **Ollama** (padrão `phi3`, com suporte a seleção de modelos instalados via `/api/ollama/models` e gatilhos alternativos `@ia`, `/ai`, `@ai`, `!ia`, `!ai`).
- **Orquestrador Multi-Agente (`/orq <pergunta>`)**: utiliza o modelo `refinedneuro/refinedtoolcallv5-3b` para decidir automaticamente qual ferramenta/especialista acionar:
  - **RAG em Base de Conhecimento (`server/conhecimento/`)**: busca recursiva e resposta baseada em documentos `.md`, `.txt` e `.pdf` (com seleção opcional de subpasta no modal do Orquestrador e referência a imagens na pasta).
  - **Especialista em Código**: delegação para `qwen2.5-coder`.
  - **Visão Computacional**: análise de imagens com `llava-phi3` (`llava-phi3:latest`).
  - **Análise de Upload Direto (`POST /api/orq/upload`)**: extração e síntese contextual (até 12.000 caracteres) para documentos de texto/código (`.md`, `.txt`, `.csv`, `.log`, `.json`, `.xml`, `.html`, `.py`, `.js`, `.css`), PDFs (`.pdf`), documentos Word (`.docx`, `.doc`), imagens (`.png`, `.jpg`, `.jpeg`, `.gif`, `.webp`, `.bmp`) e transcrição de áudio/vídeo (`.mp3`, `.wav`, `.m4a`, `.ogg`, `.flac`, `.aac`, `.wma`, `.mp4`, `.webm`, `.mkv`, `.mov`, `.avi`) via `faster-whisper`.

### Produtividade Acadêmica e Perfil
- **Agenda / Calendário de Eventos**: criação, marcação como concluído, exclusão e suporte a lembretes vinculados a disciplinas (com alertas no navegador via Web `Notification` API).
- **Gestão de Disciplinas**: cadastro de matérias com professor, horário e cor personalizada (padrão `#4facfe`).
- **Biblioteca de Materiais**: listagem e visualização/download de pastas e arquivos de estudo disponibilizados no diretório `server/conhecimento/` (`/api/materials` e `/api/materials/file/{path}`).
- **Perfil do Usuário**: edição de nome de exibição, foto de perfil em Base64 (redimensionada via Canvas no cliente), alteração de senha e alternância entre **tema claro e escuro** (disponível nas configurações do `/chat`).

### Painel Administrativo e Segurança
- **Autenticação e Registro**: hash de senhas com **PBKDF2-HMAC-SHA256** com salt (`server/security_utils.py` e `src/deepcord/security.py`, com rehash transparente de hashes SHA-256 legados), cookies `HttpOnly` e `SameSite=Lax` (`session_token` para usuários/WebSocket e `admin_token` para `/admin` com TTL no servidor), bloqueio de escalação `is_admin` em `/api/register` e fluxo de solicitação de redefinição de senha (`POST /api/reset-password`, com notificação aos administradores online).
- **Segurança de Transporte, Arquivos e Frontend**: isolamento de `broadcast` por membresia da sala, proteção contra Path Traversal (`safe_resolve_under` / `.is_relative_to()`), allowlist de extensões com download seguro (`Content-Disposition: attachment`, `nosniff`, `CSP: sandbox`), headers de segurança (`X-Frame-Options: DENY`, `Referrer-Policy`) e sanitização contra Stored XSS (`tokens.css` + `js/common.js`).
- **Painel Admin (`/admin` e `/admin/login`)**: gestão completa de usuários (criar, listar, redefinir senha com revogação de sessão, excluir), gestão de salas (criar, listar, excluir) e acompanhamento de status online.
- **Logs de Segurança**: registro de eventos de login, logout, falhas de autenticação, cadastros, solicitações de recuperação e alterações de senha na tabela `security_logs`.

---

<a id="requisitos"></a>
## Lista de Requisitos

### Requisitos Funcionais
- **RF01** – Permitir cadastro, login, logout e redefinição de senha de usuários.
- **RF02** – Permitir envio de mensagens em tempo real em salas de chat e em conversas privadas.
- **RF03** – Permitir criação e administração de salas públicas e privadas (com senha).
- **RF04** – Permitir envio, download e remoção de arquivos no chat.
- **RF05** – Integrar assistente de IA local (`/ia`) e orquestrador multi-agente com RAG (`/orq`).
- **RF06** – Disponibilizar gerenciamento pessoal de eventos (agenda), disciplinas e materiais de estudo.
- **RF07** – Fornecer painel administrativo restrito para gestão de usuários e salas.

### Requisitos Não Funcionais / Ambiente
- **RNF01** – Comunicação assíncrona em tempo real via WebSockets (`aiohttp`).
- **RNF02** – Persistência relacional em **MySQL 5.7+** com codificação `utf8mb4` (ou modo alternativo em JSON).
- **RNF03** – Execução de modelos de IA localmente via **Ollama**, preservando a privacidade dos dados.
- **RNF04** – Interface web responsiva compatível com navegadores modernos em desktop e mobile.

---

<a id="tecnologias"></a>
## Tecnologias Utilizadas

| Camada | Tecnologias e Versões |
| :--- | :--- |
| **Backend** | Python 3.10+, `aiohttp>=3.10.0` (HTTP + WebSockets), `asyncio` |
| **Banco de Dados** | MySQL 8.4 (`mysql-connector-python>=8.4.0`), MySQL Workbench (`bd/deepcord.mwb`), persistência alternativa em JSON atômico (`server/user_data.json`) |
| **IA, RAG & Mídia** | Ollama HTTP API (`/api/tags`, `/api/generate`, `/api/chat`) com `phi3`, `refinedneuro/refinedtoolcallv5-3b`, `qwen2.5-coder`, `llava-phi3`; opcionais: `pymupdf4llm` / `pypdf` (PDF), `python-docx` (Word), `faster-whisper` (`small`, CPU `int8`, transcrição em português via `asyncio.to_thread`) |
| **Frontend** | HTML5 semântico (WCAG 2.2 AA), CSS3 com Design System (`tokens.css`, tema claro/escuro funcional), JavaScript modular (`js/common.js`, WebSockets API com reconexão exponencial, Canvas API, Web `Notification` API) |
| **Qualidade & Infraestrutura** | `pytest`, `pytest-asyncio`, GitHub Actions CI (`.github/workflows/ci.yml`), Docker (`server/Dockerfile`), Docker Compose (`mysql:8.4`), Bash (`start_server.sh`) |

---

<a id="variantes"></a>
## Comparativo das Variantes do Servidor

O repositório contém diferentes pontos de entrada Python que refletem a evolução do projeto e opções de persistência:

| Ponto de Entrada | Persistência | IA (`/ia`) e Orquestrador (`/orq`) | Painel Admin & Produtividade | Indicação de Uso |
| :--- | :--- | :--- | :--- | :--- |
| `python -m deepcord` (`src/deepcord/`) | Unificado via `DEEPCORD_STORAGE` (`json` ou `mysql`) | Planejado (em integração) | Sim (completo + middlewares de segurança) | **Arquitetura modular recomendada** — Repository Pattern, WS Hub/Dispatcher e DI |
| `server/server_admin.py` | MySQL 8.4 (`database.py`) | Sim (completo) | Sim (completo) | **Servidor legado consolidado (MySQL)** — inclui suporte a IA e Orquestrador |
| `server/server_admin2.py` | JSON atômico (`server/user_data.json`) | Sim (completo) | Sim (completo) | **Servidor legado consolidado (JSON)** — testes locais rápidos com IA/Orquestrador |
| `server/server.py` (e cópia `server.py` na raiz) | MySQL (`database.py`) | Não | Não (CLI) | Servidor base com argumentos de linha de comando, usado pelo `start_server.sh` |

---

<a id="estrutura"></a>
## Estrutura do Projeto

```text
deepcord/
├── .github/workflows/ci.yml           # Pipeline de CI (compileall, pytest, Node JS check, Dockerfile)
├── bd/                                # Dumps SQL individuais das tabelas do chat e diagrama ER (deepcord.mwb)
├── server/
│   ├── public/                        # Frontend (tokens.css, js/common.js, style.css, login.css, *.html e images/)
│   ├── Dockerfile                     # Imagem Python 3.12-slim não-root para o servidor
│   ├── database.py                    # Camada de acesso MySQL (9 tabelas, PBKDF2, contagem agregada)
│   ├── security_utils.py              # Hashing PBKDF2-HMAC-SHA256 com salt e tokens seguros
│   ├── orchestrator.py                # Orquestrador multi-agente com RAG restrito e parser JSON balanceado
│   ├── server_admin.py                # Servidor completo (MySQL + Painel Admin + IA + Orquestrador)
│   ├── server_admin2.py               # Servidor completo com persistência atômica em JSON (sem MySQL)
│   ├── server.py                      # Servidor base HTTP + WebSocket com parâmetros CLI (usado pelo start_server.sh)
│   ├── websocket_handler.py           # Handler WebSocket auxiliar do servidor base
│   ├── user_data.json                 # Estado inicial sintético de persistência JSON
│   └── requirements.txt               # Dependências Python principais
├── src/
│   └── deepcord/                      # Pacote modular principal
│       ├── __main__.py                # Entrypoint CLI (`python -m deepcord`)
│       ├── app.py                     # App Factory (`create_app`) com DI e rotas HTTP/WS
│       ├── config.py                  # Configuração via variáveis de ambiente (`DeepCordConfig`)
│       ├── security.py                # Utilitários criptográficos PBKDF2
│       ├── api/middlewares.py         # Middlewares HTTP (headers de segurança)
│       ├── domain/models.py           # Modelos de domínio tipados
│       ├── repositories/              # Repository Pattern (`base.py`, `mysql.py`, `json_store.py`, `factory.py`)
│       ├── services/                  # Sessões (`sessions.py`) e validação/upload de arquivos (`files.py`)
│       └── ws/                        # `hub.py` (broadcast isolado por sala) e `dispatcher.py`
├── tests/                             # Suíte automatizada `pytest` (unitários, segurança, E2E modular e A11y)
├── server.py                          # Cópia na raiz do servidor base
├── docker-compose.yml                 # Orquestração dos containers `mysql:8.4` (healthcheck) e `chat-server`
├── init.sql                           # Script SQL completo das 9 tabelas e seeds iniciais
├── start_server.sh                    # Script Bash auxiliar para subir `server/server.py` em rede local
├── .env.example                       # Modelo de variáveis de ambiente (`DEEPCORD_*` e `MYSQL_*`)
├── pyproject.toml                     # Metadados PEP 621, extras (`[rag]`, `[audio]`, `[dev]`) e config pytest
├── .gitignore                         # Arquivos ignorados pelo Git
└── README.md                          # Documentação do projeto
```

*(As pastas `server/uploads/` e `server/conhecimento/` são criadas automaticamente na inicialização de `server_admin.py` e `server_admin2.py`.)*

---

<a id="banco-de-dados"></a>
## Modelagem do Banco de Dados

O banco de dados relacional (definido em `server/database.py` e com estrutura base em `init.sql`, codificação `utf8mb4` / engine `InnoDB`) é composto pelas **9 tabelas** abaixo:

```mermaid
erDiagram
    users ||--o{ rooms : "cria"
    users ||--o{ room_members : "participa"
    rooms ||--o{ room_members : "possui"
    users ||--o{ messages : "envia"
    users ||--o{ user_events : "agenda"
    users ||--o{ user_disciplines : "cadastra"
    users ||--o| user_profiles : "personaliza"
    users ||--o{ security_logs : "registra"

    users {
        int id PK
        varchar username UK
        varchar password_hash
        varchar email
        varchar full_name
        boolean is_online
        boolean is_admin
        varchar auto_login_token
    }
    rooms {
        int id PK
        varchar name UK
        varchar created_by
        boolean is_private
        varchar password_hash
        text description
    }
    room_members {
        int room_id PK,FK
        varchar username PK
        enum role
        timestamp joined_at
    }
    messages {
        int id PK
        varchar from_user
        varchar to_user
        varchar room_name
        text message
        enum message_type
        varchar file_path
        bigint file_size
    }
    user_events {
        varchar id PK
        varchar username
        varchar title
        date event_date
        time event_time
        varchar discipline
        int reminder
        boolean done
    }
    user_disciplines {
        varchar id PK
        varchar username
        varchar name
        varchar professor
        varchar color
        varchar schedule
    }
    user_profiles {
        varchar username PK
        varchar display_name
        longtext photo_base64
    }
    recovery_codes {
        int id PK
        varchar email
        varchar code
        timestamp expires_at
        boolean used
    }
    security_logs {
        int id PK
        varchar username
        varchar ip
        enum event_type
        text details
    }
```

### Resumo das Tabelas

| Tabela | Descrição |
| :--- | :--- |
| `users` | Cadastro de usuários, credenciais (SHA-256), status online, IP/user-agent, tokens de auto-login e flag `is_admin`. |
| `rooms` | Salas públicas e privadas, criador, descrição e senha opcional (`password_hash`). |
| `room_members` | Associação entre salas e usuários com papéis (`admin`, `moderator`, `member`). |
| `messages` | Histórico de mensagens de texto e arquivos (`text`, `file`, `image`, `video`, `audio`) em salas (`room_name`) e conversas privadas (`to_user`). |
| `user_events` | Eventos da agenda pessoal do usuário (título, data, hora, disciplina, descrição, lembrete e status `done`). |
| `user_disciplines` | Disciplinas cadastradas pelo usuário (nome, professor, horário e cor em hexadecimal). |
| `user_profiles` | Nome de exibição (`display_name`) e foto de perfil em Base64 (`photo_base64`). |
| `recovery_codes` | Códigos temporários de 6 dígitos para recuperação de conta por e-mail. |
| `security_logs` | Auditoria de eventos de segurança (`login`, `logout`, `failed_login`, `recovery_request`, `password_change`, `register`). |

> **Inicialização automática (`database.py`) vs. `init.sql`:** ao conectar-se a um banco vazio, `server/database.py` cria automaticamente todas as **9 tabelas** (incluindo `users.is_admin`, `user_events`, `user_disciplines` e `user_profiles`) e insere os dados iniciais (`admin`, `demo`, `IA DeepCord` e a sala `geral`) com hashes SHA-256 válidos para `admin123` e `demo123`; já o usuário `Orquestrador` é garantido na inicialização de `server_admin.py` e `server_admin2.py`. O script `init.sql` contém o esquema inicial de 6 tabelas para o banco `chat_system`. O diagrama ER completo está disponível em `bd/deepcord.mwb` e os dumps individuais das tabelas na pasta `bd/`.

---

<a id="api-protocolo"></a>
## Referência da API HTTP e Protocolo WebSocket

### API REST (`src/deepcord/` e `server/server_admin*.py`)

| Categoria | Método | Rota | Autenticação | Descrição |
| :--- | :--- | :--- | :--- | :--- |
| **Autenticação** | `POST` | `/api/login` | Pública | Autentica usuário e define cookie `HttpOnly` `session_token` |
| **Autenticação** | `POST` | `/api/logout` | Cookie sessão | Encerra sessão do usuário (`src/deepcord/`) |
| **Autenticação** | `POST` | `/api/register` | Pública | Cadastra novo usuário comum (`is_admin` sempre `false`) |
| **Autenticação** | `POST` | `/api/reset-password` | Pública | Notifica administradores online via WebSocket sobre pedido de redefinição de senha |
| **Salas & Status** | `GET` | `/api/status` | Pública | Retorna status do servidor e disponibilidade do Ollama |
| **Salas & Status** | `GET` | `/api/rooms/public` | Cookie sessão | Lista salas visíveis ao usuário autenticado (oculta privadas de não-membros) |
| **IA & RAG** | `GET` | `/api/ollama/models` | Pública | Lista modelos disponíveis no Ollama local |
| **IA & RAG** | `GET` | `/api/folders` | Cookie sessão | Lista subpastas disponíveis em `server/conhecimento/` |
| **IA & RAG** | `POST` | `/api/orq/upload` | Cookie sessão | Envia documento, imagem, áudio ou vídeo para análise pelo Orquestrador (exige membresia na sala) |
| **Materiais & Arquivos** | `GET` | `/api/materials` | Cookie sessão | Lista a estrutura de arquivos de estudo em `server/conhecimento/` |
| **Materiais & Arquivos** | `GET` | `/api/materials/file/{path}` | Cookie sessão | Faz download seguro (`attachment` + `nosniff`) de um material específico |
| **Materiais & Arquivos** | `GET` | `/uploads/{filename}` | Cookie sessão | Faz download seguro (`attachment` + `nosniff` + `CSP: sandbox`) de arquivo enviado no chat |
| **Painel Admin** | `POST` | `/admin/api/login` | Credenciais admin | Inicia sessão administrativa (cookie `HttpOnly` `admin_token` com TTL) |
| **Painel Admin** | `POST` | `/admin/api/logout` | Cookie admin | Encerra sessão administrativa |
| **Painel Admin** | `GET` | `/admin/api/verify` | Cookie admin | Verifica se a sessão administrativa atual é válida |
| **Painel Admin** | `GET` | `/api/users` | Cookie admin | Lista todos os usuários cadastrados |
| **Painel Admin** | `GET` | `/api/rooms` | Cookie admin | Lista todas as salas com contagem de mensagens |
| **Painel Admin** | `POST` | `/api/admin/users` | Cookie admin | Cria usuário (comum ou admin) via painel administrativo |
| **Painel Admin** | `POST` | `/api/admin/password` | Cookie admin | Redefine a senha de um usuário e revoga suas sessões ativas |
| **Painel Admin** | `POST` | `/api/admin/delete` | Cookie admin | Exclui um usuário e revoga suas sessões ativas |
| **Painel Admin** | `POST` | `/api/admin/rooms` | Cookie admin | Cria uma sala (pública ou privada) via painel administrativo |
| **Painel Admin** | `POST` | `/api/admin/rooms/delete` | Cookie admin | Exclui uma sala (exceto `geral`) |

### Eventos WebSocket (`/ws`, autenticado via cookie `session_token`)

| Grupo | Tipos de Mensagem (`type`) |
| :--- | :--- |
| **Mensagens & Arquivos** | `message`, `file`, `private`, `get_private_history`, `delete`, `delete_file`, `clear_room`, `typing`, `get_history` |
| **Salas & Membros** | `get_rooms`, `create_room`, `join_room`, `create_private_room`, `join_private_room`, `add_room_member`, `kick_member`, `delete_room`, `get_users` |
| **Inteligência Artificial** | `ai_request` (e comandos de texto `/ia`, `/orq` enviados em `message`) |
| **Agenda & Disciplinas** | `get_events`, `add_event`, `toggle_event`, `delete_event`, `get_disciplines`, `add_discipline`, `delete_discipline` |
| **Perfil & Sessão** | `update_profile`, `change_password`, `logout` |

---

<a id="execucao"></a>
## Como Executar o Projeto

### Pré-requisitos
- **Python 3.10+** instalado
- **MySQL 8.4** (local ou via Docker) — *opcional se utilizar o modo JSON (`DEEPCORD_STORAGE=json` ou `server_admin2.py`)*
- **Ollama** instalado e em execução em `http://localhost:11434` — *necessário apenas para os recursos de IA (`/ia` e `/orq`)*

### 1. Clonar o repositório, configurar ambiente e instalar dependências

```bash
git clone https://github.com/mdlos/deepcord.git
cd deepcord
cp .env.example .env
pip install -e ".[dev]"
```

Para instalar apenas as dependências principais ou habilitar extras de RAG, áudio e desenvolvimento:

```bash
pip install -r server/requirements.txt
# Opcionais para PDF/Word/Áudio:
pip install pymupdf4llm pypdf python-docx faster-whisper
```

### 2. Configurar os modelos do Ollama (opcional, para IA)

```bash
ollama pull phi3
ollama pull refinedneuro/refinedtoolcallv5-3b
ollama pull qwen2.5-coder
ollama pull llava-phi3
```

Para usar a busca RAG e a aba **Materiais**, adicione seus arquivos de estudo (`.md`, `.txt`, `.pdf`, etc.) dentro da pasta `server/conhecimento/` (podendo organizá-los em subpastas por disciplina ou assunto).

### 3. Iniciar o servidor

#### Opção A — Pacote modular (`src/deepcord/`)
Selecione o backend de persistência via `DEEPCORD_STORAGE` (`json` ou `mysql`) e demais variáveis do `.env.example`:

```bash
DEEPCORD_STORAGE=json PYTHONPATH=src:server python3 -m deepcord
```

*(No Windows PowerShell: `$env:DEEPCORD_STORAGE="json"; $env:PYTHONPATH="src;server"; python -m deepcord`.)*

#### Opção B — Docker Compose completo (`mysql:8.4` + `server/Dockerfile`)
Com o `.env` configurado a partir de `.env.example`:

```bash
docker compose up -d --build
```

*(O `docker-compose.yml` sobe o `mysql:8.4` com `healthcheck` e inicialização automática via `init.sql`, seguido pelo serviço `chat-server` construído com `server/Dockerfile`.)*

#### Opção C — Servidores diretos em `server/` (`server_admin.py` e `server_admin2.py`)
> **Importante:** ao executar diretamente os scripts dentro de `server/`, rode os comandos **a partir da pasta `server/`**, pois os caminhos para `public/`, `uploads/`, `conhecimento/` e `user_data.json` são resolvidos de forma relativa ao diretório atual.

- **Com MySQL (`server_admin.py`):** configure `DEEPCORD_DB_HOST`, `DEEPCORD_DB_PORT`, `DEEPCORD_DB_USER`, `DEEPCORD_DB_PASSWORD` e `DEEPCORD_DB_NAME` (padrão `chat_system`) e execute:
  ```bash
  cd server
  python3 database.py   # teste opcional de conexão
  python3 server_admin.py
  ```
- **Sem MySQL, usando JSON atômico (`server_admin2.py`):**
  ```bash
  cd server
  python3 server_admin2.py
  ```

#### Opção D — Inicialização em rede local com `start_server.sh` (`server/server.py`)
Para iniciar o servidor base em rede local com detecção automática do IP:

```bash
./start_server.sh [PORTA] [DB_HOST] [DB_USER] [DB_PASS] [DB_NAME]
# Exemplo:
./start_server.sh 8081 127.0.0.1 usuario senha chat_system
```

O `server/server.py` também aceita argumentos diretamente via CLI: `-p/--port`, `--host`, `--db-host`, `-u/--db-user`, `-P/--db-password` e `-d/--db-name`.

### 4. Executar testes automatizados e CI

```bash
python -m pytest -v
```

O workflow `.github/workflows/ci.yml` executa automaticamente `compileall`, verificação de sintaxe JS com Node, validação do `server/Dockerfile` e toda a suíte `pytest` em pushes e pull requests para `main` e `dev`.

### 5. Acessar a aplicação

- **Dashboard Inicial:** `http://localhost:8081`
- **Login / Cadastro:** `http://localhost:8081/login`
- **Chat e Produtividade:** `http://localhost:8081/chat`
- **Painel Administrativo:** `http://localhost:8081/admin/login`

#### Credenciais padrão

| Perfil | Usuário | Senha |
| :--- | :--- | :--- |
| **Administrador** | `admin` | `admin123` |
| **Usuário Demo** | `demo` | `demo123` |

---

<a id="comandos-ia"></a>
## Comandos de IA no Chat

Dentro de qualquer sala de chat, utilize:

- **`/ia <sua pergunta>`** — Envia a pergunta diretamente ao modelo configurado no Ollama (padrão `phi3`; também aceita os prefixos `@ia`, `/ai`, `@ai`, `!ia` e `!ai` no servidor ou o modal de IA na interface).
- **`/orq <sua pergunta>`** — Aciona o orquestrador multi-agente (`refinedneuro/refinedtoolcallv5-3b`), que escolhe automaticamente a ferramenta adequada.
- **Filtro por subpasta no RAG** — No modal do Orquestrador em `/chat`, é possível selecionar uma subpasta específica de `server/conhecimento/` (enviada no campo JSON `pasta`, compatível com `server_admin.py` e `server_admin2.py`). *(No modo de fallback em texto puro do `server_admin.py`, também há suporte à sintaxe `/orq pasta:<subpasta> <sua pergunta>`.)*

### Ferramentas do Orquestrador (`server/orchestrator.py`)

| Ferramenta | Modelo / Ação | Quando é acionada |
| :--- | :--- | :--- |
| `buscar_arquivos` | Busca local em `server/conhecimento/` + síntese | Perguntas sobre documentos, políticas, apostilas ou manuais |
| `consultar_especialista` | `qwen2.5-coder`, `llava-phi3` ou `phi3` | Dúvidas de programação (`qwen2.5-coder`), análise de imagens (`llava-phi3`) ou apoio geral (`phi3`) |
| `responder_direto` | `refinedneuro/refinedtoolcallv5-3b` | Saudações e conversas triviais sem necessidade de busca externa |

### Formatos Suportados no RAG e no Upload Direto

| Modo | Formatos Suportados | Dependências Opcionais |
| :--- | :--- | :--- |
| **Base de Conhecimento (`server/conhecimento/`)** | `.md`, `.txt`, `.pdf` (e referência a `.png`, `.jpg`, `.jpeg`, `.gif`, `.webp`) | `pymupdf4llm` ou `pypdf` para PDF |
| **Upload Direto (`POST /api/orq/upload`) — Texto/Docs** | `.md`, `.txt`, `.csv`, `.log`, `.json`, `.xml`, `.html`, `.py`, `.js`, `.css`, `.pdf`, `.docx`, `.doc` | `pymupdf4llm`/`pypdf` (PDF), `python-docx` (Word) |
| **Upload Direto (`POST /api/orq/upload`) — Imagens** | `.png`, `.jpg`, `.jpeg`, `.gif`, `.webp`, `.bmp` | Modelo `llava-phi3:latest` no Ollama |
| **Upload Direto (`POST /api/orq/upload`) — Áudio/Vídeo** | `.mp3`, `.wav`, `.m4a`, `.ogg`, `.flac`, `.aac`, `.wma`, `.mp4`, `.webm`, `.mkv`, `.mov`, `.avi` | `faster-whisper` (`small`, CPU `int8`, `language="pt"`) |

---

## Contribuições

- **Marcio:** Responsável pela criação da branch `"main.c"` e inicialização do código.
- **Bruno:** Revisão e comentários no código.

## Desenvolvedores

<table>
  <tr>
    <td align="center">
      <img src="https://avatars.githubusercontent.com/u/72825281?v=4" width="100px;" alt="Marcio Fonseca"/><br />
      <sub><b>Marcio Fonseca</b></sub><br />
    </td>
    <td align="center">
      <img src="https://avatars.githubusercontent.com/u/191687774?v=4" width="100px;" alt="Alessandro Brito"/><br />
      <sub><b>Alessandro Brito</b></sub><br />
    </td>
  </tr>
</table>
