from __future__ import annotations

import base64
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

import orchestrator
import server_admin
import server_admin2
from tests.conftest import FakeRequest, RecordingWS


def _make_mysql_server():
    srv = object.__new__(server_admin.ChatServer)
    srv.clients = {"alice": RecordingWS()}
    srv.sessions = {}
    srv.user_sessions = {}
    srv.ollama_host = "http://localhost:11434"
    srv.ollama_model = "phi3"
    srv.ai_username = "🤖 IA DeepCord"
    srv.orchestrator_username = "🧠 Orquestrador"
    srv.ollama_available = True
    srv.db = MagicMock()
    srv.db.user_exists.return_value = True
    srv.db.is_room_member.return_value = True
    srv.db.get_room_details.return_value = {"id": 1, "name": "geral", "is_private": False}
    srv.db.save_message.return_value = 99
    srv.broadcast = AsyncMock()
    srv.send_error = AsyncMock()
    return srv


def _make_json_server():
    srv = object.__new__(server_admin2.ChatServer)
    srv.clients = {"alice": RecordingWS()}
    srv.sessions = {}
    srv.user_sessions = {}
    srv.ollama_host = "http://localhost:11434"
    srv.ollama_model = "phi3"
    srv.ai_username = "🤖 IA DeepCord"
    srv.orchestrator_username = "🧠 Orquestrador"
    srv.ollama_available = True
    srv.users = {"alice": {"password": "x", "is_admin": False}}
    srv.rooms = {"geral": {"members": {"alice"}, "owner": "admin", "password": None, "is_private": False}}
    srv.room_messages = {"geral": []}
    srv.message_ids = {}
    srv.file_messages = {}
    srv.save_data = MagicMock()
    srv.broadcast = AsyncMock()
    srv.send_error = AsyncMock()
    return srv


@pytest.mark.asyncio
async def test_static_and_upload_and_materials_block_path_traversal(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "public").mkdir()
    (tmp_path / "public" / "ok.css").write_text("body{}", encoding="utf-8")
    (tmp_path / "uploads").mkdir()
    (tmp_path / "uploads" / "doc.pdf").write_bytes(b"%PDF-1.4")
    (tmp_path / "conhecimento").mkdir()
    (tmp_path / "conhecimento" / "notas.txt").write_text("conteudo", encoding="utf-8")
    (tmp_path / "conhecimento_privado").mkdir()
    (tmp_path / "conhecimento_privado" / "segredo.txt").write_text("TOP SECRET", encoding="utf-8")
    (tmp_path / "secret.py").write_text("PASSWORD='123'", encoding="utf-8")

    for srv in (_make_mysql_server(), _make_json_server()):
        tok = srv.create_user_session("alice")

        # Traversal on handle_static
        r_static_trav = await srv.handle_static(FakeRequest(match_info={"path": "../secret.py"}))
        assert r_static_trav.status in (400, 403, 404)

        r_static_bs = await srv.handle_static(FakeRequest(match_info={"path": "..\\secret.py"}))
        assert r_static_bs.status in (400, 403, 404)

        # Traversal on handle_upload
        r_up_trav = await srv.handle_upload(
            FakeRequest(match_info={"filename": "../secret.py"}, cookies={"session_token": tok})
        )
        assert r_up_trav.status in (400, 403, 404)

        # Safe upload serves with attachment + nosniff + sandbox CSP headers
        r_up_ok = await srv.handle_upload(
            FakeRequest(match_info={"filename": "doc.pdf"}, cookies={"session_token": tok})
        )
        assert r_up_ok.status == 200
        assert "attachment" in r_up_ok.headers.get("Content-Disposition", "").lower()
        assert r_up_ok.headers.get("X-Content-Type-Options", "").lower() == "nosniff"
        assert "sandbox" in r_up_ok.headers.get("Content-Security-Policy", "").lower()

        # Sibling prefix bypass on handle_get_material_file
        r_mat_sibling = await srv.handle_get_material_file(
            FakeRequest(match_info={"path": "../conhecimento_privado/segredo.txt"}, cookies={"session_token": tok})
        )
        assert r_mat_sibling.status in (400, 403, 404)

        # Safe material file serves with nosniff + attachment
        r_mat_ok = await srv.handle_get_material_file(
            FakeRequest(match_info={"path": "notas.txt"}, cookies={"session_token": tok})
        )
        assert r_mat_ok.status == 200
        assert r_mat_ok.headers.get("X-Content-Type-Options", "").lower() == "nosniff"


@pytest.mark.asyncio
async def test_ws_file_upload_enforces_allowlist_and_sanitizes_disk_filename(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "uploads").mkdir()
    b64_payload = base64.b64encode(b"<script>alert(1)</script>").decode()

    for srv in (_make_mysql_server(), _make_json_server()):
        # Dangerous HTML / SVG uploads must be rejected
        for bad_name in ("xss.html", "xss.svg", "evil.py", "..\\..\\pwn.txt"):
            srv.send_error.reset_mock()
            await srv.handle_file_upload("alice", {"file_name": bad_name, "data": b64_payload, "room": "geral"})
            if bad_name.endswith((".html", ".svg", ".py")):
                srv.send_error.assert_awaited()
                assert not (tmp_path / "uploads" / bad_name).exists()

        # Traversal filename with allowed extension must NEVER escape uploads/
        assert not (tmp_path / "pwn.txt").exists()
        assert not (tmp_path.parent / "pwn.txt").exists()


@pytest.mark.asyncio
async def test_orchestrator_restricts_search_to_knowledge_base_and_allowlists_specialists(tmp_path) -> None:
    kb = tmp_path / "conhecimento"
    kb.mkdir()
    (kb / "ok.txt").write_text("regra oficial", encoding="utf-8")
    outside = tmp_path / "externo"
    outside.mkdir()
    (outside / "segredo.txt").write_text("chave super secreta", encoding="utf-8")

    orq = orchestrator.Orchestrator(ollama_host="http://localhost:11434", knowledge_base=str(kb))

    # Must NOT read external absolute or relative directory
    res_abs = await orq._ferramenta_buscar_arquivos(str(outside), "secreta")
    assert "chave super secreta" not in res_abs

    res_rel = await orq._ferramenta_buscar_arquivos(".", "secreta")
    assert "chave super secreta" not in res_rel

    # Unlisted specialist model must be rejected before calling Ollama
    res_model = await orq._ferramenta_consultar_especialista("modelo-arbitrario-injetado", "oi")
    assert "não permitido" in res_model.lower() or "inválido" in res_model.lower()


@pytest.mark.asyncio
async def test_ai_request_does_not_mutate_global_ollama_model() -> None:
    for srv in (_make_mysql_server(), _make_json_server()):
        srv.handle_ai_request = AsyncMock()
        await srv.process_message(
            "alice",
            {"type": "ai_request", "prompt": "teste", "model": "qwen2.5-coder", "room": "geral"},
        )
        assert srv.ollama_model == "phi3", "User ai_request must NOT mutate global self.ollama_model"
        srv.handle_ai_request.assert_awaited_once()
        # Verify requested model was forwarded per-request
        call_args = srv.handle_ai_request.await_args
        assert "qwen2.5-coder" in list(call_args.args) + list(call_args.kwargs.values())
