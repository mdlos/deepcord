from __future__ import annotations

import hashlib
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

import database
import server_admin2
from tests.conftest import RecordingWS

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_security_utils_pbkdf2_hashing_and_legacy_migration() -> None:
    import security_utils

    h1 = security_utils.hash_password("minha_senha_123")
    h2 = security_utils.hash_password("minha_senha_123")
    assert h1.startswith("pbkdf2_sha256$")
    assert h1 != h2, "Salted hashes of identical passwords must differ"

    ok, needs_rehash = security_utils.verify_password("minha_senha_123", h1)
    assert (ok, needs_rehash) == (True, False)
    assert security_utils.verify_password("errada", h1) == (False, False)

    # Legacy SHA-256 must verify and flag needs_rehash=True
    legacy = hashlib.sha256(b"admin123").hexdigest()
    assert security_utils.verify_password("admin123", legacy) == (True, True)
    assert security_utils.verify_password("outra", legacy) == (False, False)

    # Plaintext password must never verify
    assert security_utils.verify_password("admin123", "admin123") == (False, False)


def test_database_reads_env_vars_and_uses_pbkdf2(monkeypatch) -> None:
    monkeypatch.setenv("DEEPCORD_DB_HOST", "db.internal")
    monkeypatch.setenv("DEEPCORD_DB_PORT", "3307")
    monkeypatch.setenv("DEEPCORD_DB_USER", "deepuser")
    monkeypatch.setenv("DEEPCORD_DB_PASSWORD", "s3cr3t")
    monkeypatch.setenv("DEEPCORD_DB_NAME", "deepcord_prod")

    db = database.Database()
    assert db.host == "db.internal"
    assert db.port == 3307
    assert db.user == "deepuser"
    assert db.password == "s3cr3t"
    assert db.database == "deepcord_prod"

    # Default database name aligns with chat_system
    monkeypatch.delenv("DEEPCORD_DB_NAME", raising=False)
    assert database.Database().database == "chat_system"

    # register_user must store PBKDF2 hash
    db.connection = MagicMock()
    db.cursor = MagicMock()
    db.cursor.fetchone.return_value = None
    assert db.register_user("alice", "senha123", "a@a.test") is True
    insert_params = db.cursor.execute.call_args_list[1][0][1]
    assert insert_params[1].startswith("pbkdf2_sha256$")


@pytest.mark.asyncio
async def test_json_private_room_passwords_are_hashed_not_plaintext() -> None:
    srv = object.__new__(server_admin2.ChatServer)
    srv.clients = {"alice": RecordingWS(), "bob": RecordingWS()}
    srv.users = {"alice": {"password": "x", "is_admin": False}, "bob": {"password": "x", "is_admin": False}}
    srv.rooms = {"geral": {"members": {"alice", "bob"}, "owner": "admin", "password": None, "is_private": False}}
    srv.room_messages = {"geral": []}
    srv.save_data = MagicMock()
    srv.send_room_list = AsyncMock()
    srv.send_history = AsyncMock()
    srv.send_error = AsyncMock()

    await srv.process_message("alice", {"type": "create_private_room", "name": "sigilo", "password": "segredo99"})
    stored_pwd = srv.rooms["sigilo"]["password"]
    assert stored_pwd != "segredo99", "Private room password must NOT be stored in plaintext"
    assert stored_pwd.startswith("pbkdf2_sha256$")

    # Wrong password rejected
    await srv.process_message("bob", {"type": "join_private_room", "name": "sigilo", "password": "errada"})
    assert "bob" not in srv.rooms["sigilo"]["members"]

    # Correct password accepted
    await srv.process_message("bob", {"type": "join_private_room", "name": "sigilo", "password": "segredo99"})
    assert "bob" in srv.rooms["sigilo"]["members"]


def test_env_example_dockerfile_compose_and_init_sql() -> None:
    env_example = REPO_ROOT / ".env.example"
    assert env_example.exists(), ".env.example must exist"
    env_text = env_example.read_text(encoding="utf-8")
    for var in ("DEEPCORD_DB_HOST", "DEEPCORD_DB_NAME", "DEEPCORD_OLLAMA_HOST", "DEEPCORD_PORT"):
        assert var in env_text

    dockerfile = REPO_ROOT / "server" / "Dockerfile"
    assert dockerfile.exists(), "server/Dockerfile must exist"
    df_text = dockerfile.read_text(encoding="utf-8")
    assert "EXPOSE 8081" in df_text
    assert "USER " in df_text

    compose = (REPO_ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "mysql:5.7" not in compose
    assert "mysql:8.4" in compose
    assert "healthcheck:" in compose
    assert "init.sql:/docker-entrypoint-initdb.d/init.sql" in compose
    assert "MYSQL_ROOT_HOST: '%'" not in compose

    init_sql = (REPO_ROOT / "init.sql").read_text(encoding="utf-8")
    for table in ("user_events", "user_disciplines", "user_profiles", "is_admin"):
        assert table in init_sql
    assert hashlib.sha256(b"admin123").hexdigest() in init_sql
    assert hashlib.sha256(b"demo123").hexdigest() in init_sql
