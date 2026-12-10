from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

import server_admin
from tests.conftest import RecordingWS


def _make_server_with_mock_db():
    srv = object.__new__(server_admin.ChatServer)
    srv.clients = {"alice": RecordingWS(), "bob": RecordingWS()}
    srv.sessions = {}
    srv.ollama_host = "http://localhost:11434"
    srv.ollama_model = "phi3"
    srv.ai_username = "🤖 IA DeepCord"
    srv.orchestrator_username = "🧠 Orquestrador"
    srv.ollama_available = True

    db = MagicMock()
    db.get_room_details.return_value = {"id": 1, "name": "geral", "created_by": "admin", "is_private": False}
    db.is_room_member.return_value = True
    db.add_event.return_value = True
    db.get_events.return_value = []
    db.create_room.return_value = True
    db.get_all_rooms.return_value = []
    db.get_room_members.return_value = ["alice", "bob"]
    db.user_exists.return_value = True
    db.save_message.return_value = 42
    srv.db = db

    srv.handle_ai_request = AsyncMock()
    srv.send_room_list = AsyncMock()
    srv.send_error = AsyncMock()
    return srv, db


@pytest.mark.asyncio
async def test_add_event_executes_once() -> None:
    srv, db = _make_server_with_mock_db()
    await srv.process_message("alice", {"type": "add_event", "title": "Prova", "date": "2026-12-20"})
    assert db.add_event.call_count == 1


@pytest.mark.asyncio
async def test_toggle_event_executes_once() -> None:
    srv, db = _make_server_with_mock_db()
    await srv.process_message("alice", {"type": "toggle_event", "id": "ev123"})
    assert db.toggle_event.call_count == 1


@pytest.mark.asyncio
async def test_create_room_executes_once_without_false_error() -> None:
    srv, db = _make_server_with_mock_db()
    created = set()

    def _get_details(name):
        return {"id": 2, "name": name} if name in created else None

    def _create_room(name, username, is_private=False):
        created.add(name)
        return True

    db.get_room_details.side_effect = _get_details
    db.create_room.side_effect = _create_room

    await srv.process_message("alice", {"type": "create_room", "name": "estudos"})
    assert db.create_room.call_count == 1
    srv.send_error.assert_not_awaited()


@pytest.mark.asyncio
async def test_private_message_executes_once() -> None:
    srv, db = _make_server_with_mock_db()
    await srv.process_message("alice", {"type": "private", "to": "bob", "content": "oi"})
    assert db.save_message.call_count == 1
    assert len(srv.clients["bob"].sent_json) == 1


@pytest.mark.asyncio
async def test_ai_request_executes_once() -> None:
    srv, _ = _make_server_with_mock_db()
    await srv.process_message("alice", {"type": "ai_request", "prompt": "explique TCP", "room": "geral"})
    assert srv.handle_ai_request.await_count == 1
