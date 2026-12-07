<img width="100%" src="https://capsule-render.vercel.app/api?type=waving&color=02A6F4&height=120&section=header"/>
<h1 align="center">Projeto de Engenharia de Software | DEEPCORD</h1>

<div align="center">
  <img src="http://img.shields.io/static/v1?label=STATUS&message=EM%20DESENVOLVIMENTO&color=02A6F4&style=for-the-badge" alt="Status: Em Desenvolvimento"/>
  <img src="https://img.shields.io/badge/Python-3.10+-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python"/>
  <img src="https://img.shields.io/badge/aiohttp-WebSockets-2C5BB4?style=for-the-badge" alt="aiohttp"/>
  <img src="https://img.shields.io/badge/MySQL-5.7+-4479A1?style=for-the-badge&logo=mysql&logoColor=white" alt="MySQL"/>
  <img src="https://img.shields.io/badge/Ollama-IA%20Local-000000?style=for-the-badge" alt="Ollama"/>
</div>

---

## 🎯 Objetivo do Projeto

O **DeepCord** é uma plataforma web de comunicação em tempo real e produtividade acadêmica desenvolvida em Python (`aiohttp` + WebSockets) com suporte a **persistência em MySQL** (ou JSON para uso local simplificado) e **inteligência artificial local integrada via Ollama**.

O sistema reúne, em uma única interface responsiva (com tema claro e escuro), recursos de mensageria instantânea em salas públicas e privadas, chat privado, compartilhamento de arquivos, organização de agenda e disciplinas, biblioteca de materiais e um **orquestrador multi-agente com RAG** capaz de consultar documentos, analisar código, interpretar imagens e transcrever áudios.

---

## 🔧 Funcionalidades Implementadas

### 💬 Comunicação em Tempo Real
- **Chat via WebSocket** com entrega instantânea e indicador de digitação (*typing*).
- **Salas Públicas e Privadas**: criação, ingresso por senha, gerenciamento de membros (adicionar/expulsar), limpeza de histórico e exclusão de salas.
- **Mensagens Privadas (DM)** com histórico persistido entre usuários.
- **Envio e Gerenciamento de Arquivos**: upload e compartilhamento de documentos, imagens, áudios e vídeos (limite de até 50 MB por requisição), além de exclusão de mensagens e arquivos.

### 🤖 Inteligência Artificial e Orquestrador Multi-Agente (RAG)
- **IA Direta (`/ia <pergunta>`)**: consulta direta a modelos locais hospedados no **Ollama** (ex.: `phi3`).
- **Orquestrador Multi-Agente (`/orq <pergunta>`)**: utiliza o modelo `refinedneuro/refinedtoolcallv5-3b` para decidir automaticamente qual ferramenta/especialista acionar:
  - **RAG em Base de Conhecimento (`./conhecimento/`)**: busca e resposta baseada em arquivos `.md`, `.txt`, `.pdf` e `.docx`.
  - **Especialista em Código**: delegação para `qwen2.5-coder`.
  - **Visão Computacional**: análise de imagens com `llava-phi3`.
  - **Análise de Upload Direto (`/api/orq/upload`)**: suporte a envio de PDFs, documentos Word, imagens e transcrição de áudio (via `faster-whisper`).

### 📚 Produtividade Acadêmica e Perfil
- **Agenda / Calendário de Eventos**: criação, marcação como concluído, exclusão e suporte a lembretes vinculados a disciplinas.
- **Gestão de Disciplinas**: cadastro de matérias com professor, horário e cor personalizada.
- **Biblioteca de Materiais**: listagem e visualização de pastas e arquivos de estudo disponibilizados no servidor.
- **Perfil do Usuário**: edição de nome de exibição, foto de perfil em Base64, alteração de senha e alternância entre **tema claro e escuro**.

### 🛡️ Painel Administrativo e Segurança
- **Autenticação e Registro**: hash de senhas com SHA-256, tokens de login automático e fluxo de recuperação/redefinição de senha.
- **Painel Admin (`/admin` e `/admin/login`)**: gestão completa de usuários (criar, listar, redefinir senha, excluir), gestão de salas e monitoramento de clientes conectados.
- **Logs de Segurança**: registro de eventos de login, logout, falhas de autenticação, cadastros e alterações de senha na tabela `security_logs`.

---

## 🗒️ Lista de Requisitos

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

## 🛠️ Tecnologias Utilizadas

| Camada | Tecnologias |
| :--- | :--- |
| **Backend** | Python 3, `aiohttp` (HTTP + WebSockets), `asyncio` |
| **Banco de Dados** | MySQL 5.7+ (`mysql-connector-python`), MySQL Workbench (`deepcord.mwb`), persistência alternativa em JSON |
| **IA & RAG** | Ollama (`phi3`, `refinedneuro/refinedtoolcallv5-3b`, `qwen2.5-coder`, `llava-phi3`), `pymupdf4llm` / `pypdf`, `python-docx`, `faster-whisper` (opcionais) |
| **Frontend** | HTML5, CSS3 (temas claro/escuro), JavaScript Vanilla (WebSockets API) |
| **Infraestrutura & Ferramentas** | Docker, Docker Compose, Git e GitHub, VS Code |

---

## 📂 Estrutura do Projeto

```text
deepcord/
├── bd/                                # Backups SQL das tabelas e diagrama MySQL Workbench (deepcord.mwb)
├── server/
│   ├── public/                        # Frontend (index.html, login.html, chat.html, admin.html, CSS/JS)
│   ├── database.py                    # Camada de acesso e inicialização automática do banco MySQL
│   ├── orchestrator.py                # Orquestrador multi-agente com RAG, visão e delegação de modelos
│   ├── server_admin.py                # Servidor completo (MySQL + Painel Admin + IA + Orquestrador)
│   ├── server_admin2.py               # Servidor completo com persistência em JSON (sem MySQL)
│   ├── server_admin_comentado.py      # Versão comentada do server_admin.py
│   ├── server_admin2_comentado.py     # Versão comentada do server_admin2.py
│   ├── server_ollama.py               # Versão simplificada focada na integração com Ollama
│   ├── server.py                      # Servidor base HTTP + WebSocket (usado pelo start_server.sh)
│   ├── websocket_handler.py           # Handler WebSocket auxiliar
│   └── requirements.txt               # Dependências Python principais
├── docker-compose.yml                 # Orquestração dos containers MySQL e servidor de chat
├── init.sql                           # Script SQL de criação do banco `chat_system` e dados iniciais
├── start_server.sh                    # Script auxiliar de inicialização em rede local
├── pyproject.toml                     # Metadados do projeto Python
└── README.md                          # Documentação do projeto
```

---

## 🗄️ Modelagem do Banco de Dados

O banco de dados relacional (`chat_system` / configurado em `database.py` e `init.sql`) é composto pelas seguintes tabelas principais:

- `users` – Cadastro de usuários, credenciais (SHA-256), status online, tokens de auto-login e flag `is_admin`.
- `rooms` e `room_members` – Salas públicas/privadas, senhas e papéis dos membros (`admin`, `moderator`, `member`).
- `messages` – Histórico de mensagens de texto e arquivos (salas e mensagens privadas).
- `user_events` – Eventos da agenda pessoal do usuário (data, hora, disciplina, lembrete, status).
- `user_disciplines` – Disciplinas cadastradas pelo usuário (professor, horário, cor).
- `user_profiles` – Nome de exibição e foto de perfil em Base64.
- `recovery_codes` – Códigos temporários para recuperação de conta.
- `security_logs` – Auditoria de eventos de segurança e autenticação.

O diagrama ER completo está disponível em `bd/deepcord.mwb` e os dumps individuais das tabelas na pasta `bd/`.

---

## 🚀 Como Executar o Projeto

### Pré-requisitos
- **Python 3.10+** instalado
- **MySQL 5.7+** (local ou via Docker) — *opcional se utilizar o modo JSON (`server_admin2.py`)*
- **Ollama** instalado e em execução em `http://localhost:11434` — *necessário apenas para os recursos de IA (`/ia` e `/orq`)*

### 1. Instalar dependências Python

```bash
cd server
pip install -r requirements.txt
```

Para habilitar leitura de PDFs, documentos Word e transcrição de áudio no orquestrador, instale também as dependências opcionais:

```bash
pip install pymupdf4llm pypdf python-docx faster-whisper
```

### 2. Configurar os modelos do Ollama (opcional, para IA)

```bash
ollama pull phi3
ollama pull refinedneuro/refinedtoolcallv5-3b
ollama pull qwen2.5-coder
ollama pull llava-phi3
```

### 3. Iniciar o servidor

#### Opção A — Versão completa com MySQL (`server_admin.py`)
1. Certifique-se de que o MySQL está rodando e importe `init.sql` (ou deixe `database.py` criar as tabelas automaticamente).
2. Ajuste as credenciais de conexão em `server/database.py` (`host`, `port`, `user`, `password`, `database`) conforme seu ambiente.
3. Execute:

```bash
cd server
python3 server_admin.py
```

#### Opção B — Versão rápida sem MySQL, usando JSON (`server_admin2.py`)
Ideal para testes rápidos sem configurar banco de dados:

```bash
cd server
python3 server_admin2.py
```

#### Opção C — Subindo o MySQL com Docker Compose

```bash
docker compose up -d mysql-server
```

*(Também é possível utilizar o script `./start_server.sh` para iniciar o `server/server.py` em rede local.)*

### 4. Acessar a aplicação

- **Aplicação Web:** `http://localhost:8081`
- **Painel Administrativo:** `http://localhost:8081/admin/login`

#### Credenciais padrão
| Perfil | Usuário | Senha |
| :--- | :--- | :--- |
| **Administrador** | `admin` | `admin123` |
| **Usuário Demo** | `demo` | `demo123` |

---

## 🤖 Comandos de IA no Chat

Dentro de qualquer sala de chat, utilize:

- `/ia <sua pergunta>` — Envia a pergunta diretamente ao modelo configurado no Ollama.
- `/orq <sua pergunta>` — Aciona o orquestrador multi-agente, que decide automaticamente entre consultar os arquivos da pasta `server/conhecimento/`, delegar para o modelo de código (`qwen2.5-coder`), analisar imagens (`llava-phi3`) ou responder diretamente.

---

## 👥 Contribuições

- **Marcio:** Responsável pela criação da branch `"main.c"` e inicialização do código.
- **Bruno:** Revisão e comentários no código.

## 💻 Desenvolvedores

<table>
  <tr>
    <td align="center">
      <img src="https://avatars.githubusercontent.com/u/72825281?v=4" width="100px;" alt="Marcio Fonseca"/><br />
      <sub><b>Marcio Fonseca</b></sub><br />👨‍💻
    </td>
    <td align="center">
      <img src="https://avatars.githubusercontent.com/u/191687774?v=4" width="100px;" alt="Alessandro Brito"/><br />
      <sub><b>Alessandro Brito</b></sub><br />👨‍💻
    </td>
  </tr>
</table>
