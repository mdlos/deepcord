from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

import server_admin
import server_admin2
from tests.conftest import FakeRequest, RecordingWS

REPO_ROOT = Path(__file__).resolve().parent.parent


class _PortableFakeWS(RecordingWS):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__()

    async def prepare(self, request):
        return self

    def __aiter__(self):
        return self._empty()

    async def _empty(self):
        if False:
            yield None


def _make_mysql_server():
    srv = object.__new__(server_admin.ChatServer)
    srv.clients = {"admin": RecordingWS(), "alice": RecordingWS(), "eve": RecordingWS()}
    srv.sessions = {}
    srv.user_sessions = {}
    srv.db = MagicMock()
    srv.db.get_room_members.side_effect = lambda r: ["admin", "alice"] if r == "vip" else ["admin", "alice", "eve"]
    srv.db.get_room_details.return_value = {"id": 1, "name": "geral", "created_by": "admin", "is_private": False}
    srv.db.is_room_member.return_value = True
    srv.db.get_room_owner.return_value = "admin"
    srv.send_error = AsyncMock()
    srv.send_room_list = AsyncMock()
    return srv


def _make_json_server():
    srv = object.__new__(server_admin2.ChatServer)
    srv.clients = {"admin": RecordingWS(), "alice": RecordingWS(), "eve": RecordingWS()}
    srv.sessions = {}
    srv.user_sessions = {}
    srv.ai_username = "🤖 IA DeepCord"
    srv.orchestrator_username = "🧠 Orquestrador"
    srv.ollama_available = False
    srv.orchestrator = None
    srv.users = {
        "admin": {"password": "x", "is_admin": True},
        "alice": {"password": "x", "is_admin": False},
        "eve": {"password": "x", "is_admin": False},
        "a_b": {"password": "x", "is_admin": False},
        "c": {"password": "x", "is_admin": False},
        "a": {"password": "x", "is_admin": False},
        "b_c": {"password": "x", "is_admin": False},
    }
    srv.rooms = {
        "geral": {"members": {"admin", "alice", "eve", "a_b", "c", "a", "b_c"}, "owner": "admin", "password": None, "is_private": False},
        "vip": {"members": {"admin", "alice"}, "owner": "admin", "password": "pwd", "is_private": True},
    }
    srv.room_messages = {"geral": [], "vip": []}
    srv.private_messages = {}
    srv.display_names = {}
    srv.user_events = {}
    srv.user_disciplines = {}
    srv.save_data = MagicMock()
    srv.send_error = AsyncMock()
    srv.send_room_list = AsyncMock()
    srv.send_user_list = AsyncMock()
    srv.send_history = AsyncMock()
    srv.send_user_events = AsyncMock()
    srv.send_user_disciplines = AsyncMock()
    return srv


@pytest.mark.asyncio
async def test_broadcast_filters_by_room_members_in_both_servers() -> None:
    payload = {"type": "message", "from": "alice", "content": "segredo vip", "room": "vip"}

    for srv in (_make_mysql_server(), _make_json_server()):
        await srv.broadcast(payload, room="vip")
        assert len(srv.clients["admin"].sent_str) == 1
        assert len(srv.clients["alice"].sent_str) == 1
        assert len(srv.clients["eve"].sent_str) == 0, "Non-member must NOT receive private room broadcasts"


@pytest.mark.asyncio
async def test_delete_room_via_ws_blocks_geral_in_both_servers() -> None:
    mysql_srv = _make_mysql_server()
    await mysql_srv.process_message("admin", {"type": "delete_room", "room": "geral"})
    mysql_srv.db.delete_room.assert_not_called()
    mysql_srv.send_error.assert_awaited()

    json_srv = _make_json_server()
    await json_srv.process_message("admin", {"type": "delete_room", "room": "geral"})
    assert "geral" in json_srv.rooms
    json_srv.send_error.assert_awaited()


@pytest.mark.asyncio
async def test_json_dm_keys_do_not_collide_across_underscores() -> None:
    srv = _make_json_server()
    srv.clients.update({"a_b": RecordingWS(), "c": RecordingWS(), "a": RecordingWS(), "b_c": RecordingWS()})

    await srv.process_message("a_b", {"type": "private", "to": "c", "content": "segredo-ab-c", "room": "geral"})
    await srv.process_message("a", {"type": "private", "to": "b_c", "content": "segredo-a-bc", "room": "geral"})

    await srv.process_message("a_b", {"type": "get_private_history", "other": "c", "room": "geral"})
    hist_ab_c = srv.clients["a_b"].sent_json[-1]["messages"]
    assert [m["content"] for m in hist_ab_c] == ["segredo-ab-c"]

    await srv.process_message("a", {"type": "get_private_history", "other": "b_c", "room": "geral"})
    hist_a_bc = srv.clients["a"].sent_json[-1]["messages"]
    assert [m["content"] for m in hist_a_bc] == ["segredo-a-bc"]


@pytest.mark.asyncio
async def test_json_server_exposes_authenticated_rooms_public_endpoint() -> None:
    srv = _make_json_server()
    assert hasattr(srv, "handle_get_rooms_public"), "server_admin2 must expose handle_get_rooms_public"

    unauth = await srv.handle_get_rooms_public(FakeRequest())
    assert unauth.status == 401

    tok = srv.create_user_session("eve")
    resp = await srv.handle_get_rooms_public(FakeRequest(cookies={"session_token": tok}))
    assert resp.status == 200
    names = [r["name"] for r in json.loads(resp.text)["rooms"]]
    assert "geral" in names
    assert "vip" not in names


@pytest.mark.asyncio
async def test_json_ws_disconnect_preserves_private_room_membership(monkeypatch) -> None:
    monkeypatch.setattr(server_admin2.web, "WebSocketResponse", _PortableFakeWS)
    srv = _make_json_server()
    tok = srv.create_user_session("alice")

    await srv.handle_websocket(FakeRequest(cookies={"session_token": tok}))
    assert "alice" in srv.rooms["vip"]["members"], "Disconnecting WS must NOT strip user from private rooms"


def test_chat_html_filters_incoming_messages_by_active_room() -> None:
    html = (REPO_ROOT / "server" / "public" / "chat.html").read_text(encoding="utf-8")
    assert "data.room && data.room !== currentRoom" in html
