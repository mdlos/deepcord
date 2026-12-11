from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest


def test_config_from_env_and_paths(tmp_path, monkeypatch) -> None:
    from deepcord.config import DeepCordConfig

    monkeypatch.setenv("DEEPCORD_STORAGE", "json")
    monkeypatch.setenv("DEEPCORD_HOST", "127.0.0.1")
    monkeypatch.setenv("DEEPCORD_PORT", "9090")
    monkeypatch.setenv("DEEPCORD_DB_HOST", "db.local")
    monkeypatch.setenv("DEEPCORD_DB_PORT", "3308")
    monkeypatch.setenv("DEEPCORD_DB_NAME", "deep_test")
    monkeypatch.setenv("DEEPCORD_OLLAMA_HOST", "http://ollama.local:11434")

    cfg = DeepCordConfig.from_env(base_dir=tmp_path)
    assert cfg.storage_backend == "json"
    assert cfg.host == "127.0.0.1"
    assert cfg.port == 9090
    assert cfg.db_host == "db.local"
    assert cfg.db_port == 3308
    assert cfg.db_name == "deep_test"
    assert cfg.ollama_host == "http://ollama.local:11434"
    assert cfg.public_dir == tmp_path / "public"
    assert cfg.uploads_dir == tmp_path / "uploads"
    assert cfg.knowledge_dir == tmp_path / "conhecimento"


def test_repository_factory_selects_backend(tmp_path) -> None:
    from deepcord.config import DeepCordConfig
    from deepcord.repositories.factory import create_repository
    from deepcord.repositories.json_store import JSONRepository
    from deepcord.repositories.mysql import MySQLRepository

    cfg_json = DeepCordConfig(storage_backend="json", json_data_file=tmp_path / "store.json")
    repo_json = create_repository(cfg_json)
    assert isinstance(repo_json, JSONRepository)

    cfg_mysql = DeepCordConfig(storage_backend="mysql")
    repo_mysql = create_repository(cfg_mysql, mysql_db=MagicMock())
    assert isinstance(repo_mysql, MySQLRepository)

    with pytest.raises(ValueError):
        create_repository(DeepCordConfig(storage_backend="sqlite_invalid"))


def test_json_repository_full_lifecycle_and_persistence(tmp_path) -> None:
    from deepcord.repositories.json_store import JSONRepository

    data_file = tmp_path / "deepcord_data.json"
    repo = JSONRepository(data_file)

    # Defaults exist
    assert repo.user_exists("admin") is True
    assert repo.is_admin("admin") is True
    assert repo.authenticate_user_ex("admin", "admin123") == (True, True)
    assert repo.authenticate_user("demo", "demo123") is True
    assert repo.get_room_details("geral") is not None

    # Register + case-insensitive duplicate guard + password update
    assert repo.register_user("Alice", "senha123", "alice@test.local") is True
    assert repo.register_user("alice", "outra123", "dup@test.local") is False
    assert repo.authenticate_user("Alice", "senha123") is True
    assert repo.update_password_by_username("Alice", "novaSenha99") is True
    assert repo.authenticate_user("Alice", "senha123") is False
    assert repo.authenticate_user("Alice", "novaSenha99") is True

    # Rooms + hashed private room password + geral protection
    assert repo.create_room("sigilo", "Alice", is_private=True, password="pin99") is True
    room = repo.get_room_details("sigilo")
    assert room is not None and room["is_private"] is True
    assert room["password"] != "pin99" and room["password"].startswith("pbkdf2_sha256$")
    assert repo.verify_room_password("sigilo", "errada") is False
    assert repo.verify_room_password("sigilo", "pin99") is True
    assert repo.delete_room("geral") is False

    # Messages, newest ordering, counts, and collision-free DMs
    m1 = repo.save_message("Alice", None, "sigilo", "primeira")
    m2 = repo.save_message("Alice", None, "sigilo", "segunda")
    m3 = repo.save_message("Alice", None, "sigilo", "terceira")
    assert m1 and m2 and m3
    latest = repo.get_room_messages("sigilo", limit=2)
    assert [m["content"] for m in latest] == ["segunda", "terceira"]
    assert repo.get_room_messages("sigilo", limit=0) == []
    assert repo.get_room_message_counts()["sigilo"] == 3

    repo.register_user("a_b", "senha123")
    repo.register_user("c", "senha123")
    repo.register_user("a", "senha123")
    repo.register_user("b_c", "senha123")
    repo.save_message("a_b", "c", None, "dm-ab-c")
    repo.save_message("a", "b_c", None, "dm-a-bc")
    assert [m["content"] for m in repo.get_private_messages("a_b", "c")] == ["dm-ab-c"]
    assert [m["content"] for m in repo.get_private_messages("a", "b_c")] == ["dm-a-bc"]

    # Agenda, disciplines & profile (including photo_base64)
    assert repo.add_event("Alice", "ev1", "Prova", "2026-12-20", "09:30", "ES", "Cap 1-5", 15) is True
    assert repo.get_events("Alice")[0]["done"] is False
    assert repo.toggle_event("Alice", "ev1") is True
    assert repo.get_events("Alice")[0]["done"] is True
    assert repo.add_discipline("Alice", "d1", "Engenharia", "Prof X", "#007a60", "Seg 08h") is True
    assert len(repo.get_disciplines("Alice")) == 1
    assert repo.update_profile("Alice", display_name="Alice M.", photo_base64="data:image/png;base64,AAA") is True
    prof = repo.get_profile("Alice")
    assert prof["display_name"] == "Alice M."
    assert prof["photo_base64"] == "data:image/png;base64,AAA"

    # Reload from disk confirms atomic durability
    reloaded = JSONRepository(data_file)
    assert reloaded.authenticate_user("Alice", "novaSenha99") is True
    assert reloaded.get_room_message_counts()["sigilo"] == 3
    assert reloaded.get_profile("Alice")["display_name"] == "Alice M."


def test_mysql_repository_delegates_to_database_adapter() -> None:
    from deepcord.repositories.mysql import MySQLRepository

    mock_db = MagicMock()
    mock_db.user_exists.return_value = True
    mock_db.authenticate_user_ex.return_value = (True, True)
    mock_db.get_room_message_counts.return_value = {"geral": 4}
    mock_db.get_private_messages.return_value = [{"id": "1", "content": "oi"}]

    repo = MySQLRepository(db=mock_db)
    assert repo.user_exists("admin") is True
    assert repo.authenticate_user_ex("admin", "admin123") == (True, True)
    assert repo.get_room_message_counts() == {"geral": 4}
    assert repo.get_private_messages("alice", "bob", limit=50) == [{"id": "1", "content": "oi"}]
    mock_db.get_private_messages.assert_called_once_with("alice", "bob", 50)


def test_mysql_repository_auto_connects_and_raises_on_failure(monkeypatch) -> None:
    import database
    from deepcord.config import DeepCordConfig
    from deepcord.repositories.mysql import MySQLRepository

    fake_db = MagicMock()
    fake_db.host = "127.0.0.1"
    fake_db.port = 3306
    fake_db.database = "chat_system"
    fake_db.connect.return_value = False
    monkeypatch.setattr(database, "Database", lambda **kwargs: fake_db)

    with pytest.raises(RuntimeError, match="Falha ao conectar ao MySQL"):
        MySQLRepository(config=DeepCordConfig(storage_backend="mysql"))
    fake_db.connect.assert_called_once()

    fake_db.connect.reset_mock()
    fake_db.connect.return_value = True
    repo = MySQLRepository(config=DeepCordConfig(storage_backend="mysql"))
    assert repo.db is fake_db
    fake_db.connect.assert_called_once()
