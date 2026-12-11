from __future__ import annotations

import asyncio
import json
import sys
import types
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

import database
import orchestrator
import server_admin
import server_admin2
from tests.conftest import FakeRequest


def test_database_get_room_message_counts_uses_sql_count() -> None:
    db = database.Database()
    db.connection = MagicMock()
    db.cursor = MagicMock()
    db.cursor.fetchall.return_value = [
        {"room_name": "geral", "cnt": 12},
        {"room_name": "estudos", "cnt": 5},
    ]

    assert hasattr(db, "get_room_message_counts"), "Database.get_room_message_counts must exist"
    counts = db.get_room_message_counts()
    sql = db.cursor.execute.call_args[0][0].upper()
    assert "COUNT(*)" in sql and "GROUP BY" in sql
    assert counts == {"geral": 12, "estudos": 5}


@pytest.mark.asyncio
async def test_handle_get_rooms_public_avoids_n_plus_1_10k_message_fetch() -> None:
    srv = object.__new__(server_admin.ChatServer)
    srv.sessions = {}
    srv.user_sessions = {}
    srv.db = MagicMock()
    srv.db.user_exists.return_value = True
    srv.db.is_admin.return_value = False
    srv.db.get_all_rooms.return_value = [
        {"id": 1, "name": "geral", "created_by": "admin", "is_private": False},
        {"id": 2, "name": "lab", "created_by": "admin", "is_private": False},
    ]
    srv.db.get_room_members.return_value = ["alice"]
    srv.db.get_room_message_counts.return_value = {"geral": 7, "lab": 3}

    tok = srv.create_user_session("alice")
    resp = await srv.handle_get_rooms_public(FakeRequest(cookies={"session_token": tok}))
    assert resp.status == 200
    rooms = json.loads(resp.text)["rooms"]
    assert {r["name"]: r["message_count"] for r in rooms} == {"geral": 7, "lab": 3}
    srv.db.get_room_message_counts.assert_called_once()
    srv.db.get_room_messages.assert_not_called()


def test_orchestrator_parses_nested_braces_in_tool_call_text(tmp_path) -> None:
    orq = orchestrator.Orchestrator(ollama_host="http://localhost:11434", knowledge_base=str(tmp_path))
    raw = (
        '<think>preciso delegar codigo</think>\n'
        '<tool_call>{"name": "consultar_especialista", '
        '"arguments": {"agente": "qwen2.5-coder", "pergunta": "corrija dict {a: {b: 1}}"}}</tool_call>'
    )
    parsed = orq._extrair_tool_call_do_texto(raw)
    assert parsed is not None
    assert parsed["name"] == "consultar_especialista"
    assert parsed["arguments"]["agente"] == "qwen2.5-coder"
    assert "{a: {b: 1}}" in parsed["arguments"]["pergunta"]

    raw_bare = (
        'Chamando ferramenta: {"name": "consultar_especialista", '
        '"arguments": {"agente": "qwen2.5-coder", "pergunta": "explique {\"k\": {\"v\": 2}}"}}'
    )
    parsed_bare = orq._extrair_tool_call_do_texto(raw_bare)
    assert parsed_bare is not None
    assert parsed_bare["name"] == "consultar_especialista"
    assert parsed_bare["arguments"]["agente"] == "qwen2.5-coder"


@pytest.mark.asyncio
async def test_orchestrator_strips_think_tags_and_reuses_http_session(tmp_path) -> None:
    orq = orchestrator.Orchestrator(ollama_host="http://localhost:11434", knowledge_base=str(tmp_path))
    orq._chamar_ollama = AsyncMock(
        return_value={"name": "responder_direto", "arguments": {"resposta": "<think>segredo</think>Olá!"}}
    )
    out = await orq.processar("oi")
    assert "<think>" not in out
    assert out == "Olá!"

    assert hasattr(orq, "_get_http_session"), "Orchestrator must expose shared _get_http_session()"
    s1 = orq._get_http_session()
    s2 = orq._get_http_session()
    assert s1 is s2
    await orq.close()


@pytest.mark.asyncio
async def test_whisper_model_reused_as_singleton_and_offloaded_to_thread(tmp_path, monkeypatch) -> None:
    created = []
    used_to_thread = []

    class FakeSegment:
        def __init__(self, text: str) -> None:
            self.text = text

    class FakeWhisperModel:
        def __init__(self, *args, **kwargs) -> None:
            created.append((args, kwargs))

        def transcribe(self, path, **kwargs):
            return ([FakeSegment("ola mundo")], None)

    fake_fw = types.ModuleType("faster_whisper")
    fake_fw.WhisperModel = FakeWhisperModel  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "faster_whisper", fake_fw)

    real_to_thread = asyncio.to_thread

    async def spy_to_thread(func, /, *args, **kwargs):
        used_to_thread.append(func.__name__)
        return await real_to_thread(func, *args, **kwargs)

    monkeypatch.setattr(asyncio, "to_thread", spy_to_thread)

    audio = tmp_path / "voz.wav"
    audio.write_bytes(b"RIFF")

    srv = object.__new__(server_admin.ChatServer)
    srv._whisper_model = None
    t1 = await srv._transcribe_audio_video(audio)
    t2 = await srv._transcribe_audio_video(audio)

    assert t1 == "ola mundo" and t2 == "ola mundo"
    assert len(created) == 1, "WhisperModel must be instantiated once as a singleton, not per request"
    assert len(used_to_thread) >= 2, "Transcription must be offloaded via asyncio.to_thread"


def test_json_save_data_uses_atomic_replace(tmp_path, monkeypatch) -> None:
    replaced = []
    real_replace = server_admin2.os.replace

    def spy_replace(src, dst):
        replaced.append((Path(src), Path(dst)))
        return real_replace(src, dst)

    monkeypatch.setattr(server_admin2.os, "replace", spy_replace)

    target = tmp_path / "user_data.json"
    srv = object.__new__(server_admin2.ChatServer)
    srv.data_file = str(target)
    srv.users = {"admin": {"is_admin": True}}
    srv.rooms = {"geral": {"members": {"admin"}, "owner": "admin", "password": None, "is_private": False}}
    srv.room_messages = {"geral": []}
    srv.message_ids = {}
    srv.file_messages = {}
    srv.user_events = {}
    srv.user_disciplines = {}
    srv.display_names = {}
    srv.profile_photos = {}
    srv.private_messages = {}

    srv.save_data()
    assert len(replaced) == 1, "save_data() must atomically swap temp file via os.replace()"
    assert target.exists()
    loaded = json.loads(target.read_text(encoding="utf-8"))
    assert "admin" in loaded["users"]
