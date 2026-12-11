from __future__ import annotations

import hashlib
import json
from pathlib import Path
import time
from unittest.mock import AsyncMock, MagicMock

import pytest

import server_admin
import server_admin2
from tests.conftest import FakeRequest, RecordingWS

REPO_ROOT = Path(__file__).resolve().parent.parent


class _PortableFakeWS(RecordingWS):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__()
        self.init_kwargs = kwargs

    async def prepare(self, request):
        return self

    def __aiter__(self):
        return self._empty()

    async def _empty(self):
        if False:
            yield None


def _make_mysql_server():
    srv = object.__new__(server_admin.ChatServer)
    srv.clients = {}
    srv.sessions = {}
    srv.user_sessions = {}
    srv.ollama_host = "http://localhost:11434"
    srv.ollama_model = "phi3"
    srv.ai_username = "🤖 IA DeepCord"
    srv.orchestrator_username = "🧠 Orquestrador"
    srv.ollama_available = False
    srv.orchestrator = MagicMock()
    srv.db = MagicMock()
    srv.db.user_exists.side_effect = lambda u: u in {"alice", "admin"}
    srv.db.is_admin.side_effect = lambda u: u == "admin"
    srv.db.authenticate_user.side_effect = lambda u, p: (u, p) in {("alice", "secret123"), ("admin", "admin123")}
    srv.db.authenticate_user_ex.side_effect = lambda u, p: (
        (True, u == "admin") if (u, p) in {("alice", "secret123"), ("admin", "admin123")} else (False, False)
    )
    srv.db.get_room_details.return_value = {"id": 1, "name": "geral", "created_by": "admin", "is_private": False}
    srv.db.is_room_member.side_effect = lambda room, u: room == "geral" or u == "admin"
    srv.db.get_all_rooms.return_value = [
        {"id": 1, "name": "geral", "created_by": "admin", "is_private": False},
        {"id": 2, "name": "vip", "created_by": "admin", "is_private": True},
    ]
    srv.db.get_room_members.side_effect = lambda r: ["admin"] if r == "vip" else ["admin", "alice"]
    srv.db.get_room_messages.return_value = []
    srv.db.get_events.return_value = []
    srv.db.get_disciplines.return_value = []
    srv.db.get_profile.return_value = {"display_name": "Alice"}
    srv.send_error = AsyncMock()
    srv.send_history = AsyncMock()
    srv.send_user_events = AsyncMock()
    srv.send_user_disciplines = AsyncMock()
    srv.send_user_list = AsyncMock()
    srv.send_room_list = AsyncMock()
    srv.broadcast = AsyncMock()
    return srv


def _make_json_server():
    srv = object.__new__(server_admin2.ChatServer)
    srv.clients = {}
    srv.sessions = {}
    srv.user_sessions = {}
    srv.ollama_host = "http://localhost:11434"
    srv.ollama_model = "phi3"
    srv.ai_username = "🤖 IA DeepCord"
    srv.orchestrator_username = "🧠 Orquestrador"
    srv.ollama_available = False
    srv.orchestrator = MagicMock()
    srv.users = {
        "alice": {"password": hashlib.sha256(b"secret123").hexdigest(), "is_admin": False, "email": "a@a.test"},
        "admin": {"password": hashlib.sha256(b"admin123").hexdigest(), "is_admin": True, "email": "adm@a.test"},
    }
    srv.rooms = {
        "geral": {"members": {"admin", "alice"}, "owner": "admin", "password": None, "is_private": False},
        "vip": {"members": {"admin"}, "owner": "admin", "password": "pwd", "is_private": True},
    }
    srv.room_messages = {"geral": [], "vip": []}
    srv.display_names = {}
    srv.user_events = {}
    srv.user_disciplines = {}
    srv.save_data = MagicMock()
    srv.send_error = AsyncMock()
    srv.send_history = AsyncMock()
    srv.send_user_events = AsyncMock()
    srv.send_user_disciplines = AsyncMock()
    srv.send_user_list = AsyncMock()
    srv.send_room_list = AsyncMock()
    srv.broadcast = AsyncMock()
    return srv


@pytest.mark.asyncio
async def test_login_sets_httponly_session_cookie_and_avoids_enumeration() -> None:
    for srv in (_make_mysql_server(), _make_json_server()):
        resp_ok = await srv.handle_login_api(FakeRequest(post_data={"username": "alice", "password": "secret123"}))
        assert json.loads(resp_ok.text)["success"] is True
        assert "session_token" in resp_ok.cookies
        assert resp_ok.cookies["session_token"]["httponly"] is True
        assert resp_ok.cookies["session_token"]["samesite"] == "Lax"

        r_unknown = await srv.handle_login_api(FakeRequest(post_data={"username": "ghost", "password": "wrong"}))
        r_wrong = await srv.handle_login_api(FakeRequest(post_data={"username": "alice", "password": "wrong"}))
        assert json.loads(r_unknown.text)["message"] == json.loads(r_wrong.text)["message"]


@pytest.mark.asyncio
async def test_websocket_rejects_unauthenticated_and_ignores_spoofed_query_username(monkeypatch) -> None:
    monkeypatch.setattr(server_admin.web, "WebSocketResponse", _PortableFakeWS)
    monkeypatch.setattr(server_admin2.web, "WebSocketResponse", _PortableFakeWS)

    for srv in (_make_mysql_server(), _make_json_server()):
        # Unauthenticated spoofed ?username=admin must be rejected
        ws_spoof = await srv.handle_websocket(FakeRequest(query={"username": "admin"}))
        assert ws_spoof.closed is True
        assert ws_spoof.close_code == 1008
        assert "admin" not in srv.clients

        # Authenticated as alice, even passing ?username=admin must bind as alice (not admin)
        login_resp = await srv.handle_login_api(FakeRequest(post_data={"username": "alice", "password": "secret123"}))
        token = login_resp.cookies["session_token"].value
        ws_authed = await srv.handle_websocket(
            FakeRequest(query={"username": "admin"}, cookies={"session_token": token})
        )
        assert ws_authed.closed is False
        assert "admin" not in srv.clients
        # Ensure max_msg_size is bounded (not 0)
        assert ws_authed.init_kwargs.get("max_msg_size", 1) > 0


def test_admin_session_ttl_expires_and_purges_token() -> None:
    for srv in (_make_mysql_server(), _make_json_server()):
        srv.sessions["expired-tok"] = {"username": "admin", "expires_at": time.monotonic() - 10}
        assert srv.get_session_user(FakeRequest(cookies={"admin_token": "expired-tok"})) is None
        assert "expired-tok" not in srv.sessions


@pytest.mark.asyncio
async def test_change_password_requires_current_password() -> None:
    mysql_srv = _make_mysql_server()
    mysql_srv.clients["alice"] = RecordingWS()
    await mysql_srv.process_message("alice", {"type": "change_password", "new_password": "newpassword123"})
    mysql_srv.db.update_password_by_username.assert_not_called()
    mysql_srv.send_error.assert_awaited()

    mysql_srv.send_error.reset_mock()
    await mysql_srv.process_message(
        "alice",
        {"type": "change_password", "current_password": "secret123", "new_password": "newpassword123"},
    )
    mysql_srv.db.update_password_by_username.assert_called_once_with("alice", "newpassword123")

    json_srv = _make_json_server()
    json_srv.clients["alice"] = RecordingWS()
    old_hash = json_srv.users["alice"]["password"]
    await json_srv.process_message("alice", {"type": "change_password", "new_password": "newpassword123"})
    assert json_srv.users["alice"]["password"] == old_hash

    await json_srv.process_message(
        "alice",
        {"type": "change_password", "current_password": "secret123", "new_password": "newpassword123"},
    )
    assert json_srv.users["alice"]["password"] != old_hash


def test_debug_clients_route_removed_from_both_servers() -> None:
    for mod in (server_admin, server_admin2):
        srv = object.__new__(mod.ChatServer)
        srv.app = mod.web.Application()
        srv.setup_routes()
        raw_routes = srv.app.router.routes() if callable(srv.app.router.routes) else srv.app.router.routes
        paths = [
            r[1] if isinstance(r, tuple) else getattr(getattr(r, "resource", None), "canonical", "")
            for r in raw_routes
        ]
        assert "/api/debug/clients" not in paths


@pytest.mark.asyncio
async def test_deleted_or_logged_out_user_session_is_revoked() -> None:
    json_srv = _make_json_server()
    login_resp = await json_srv.handle_login_api(FakeRequest(post_data={"username": "alice", "password": "secret123"}))
    token = login_resp.cookies["session_token"].value
    assert json_srv.get_authenticated_user(FakeRequest(cookies={"session_token": token})) == "alice"

    json_srv.clients["alice"] = RecordingWS()
    await json_srv.process_message("alice", {"type": "logout"})
    assert json_srv.get_authenticated_user(FakeRequest(cookies={"session_token": token})) is None


@pytest.mark.asyncio
async def test_sensitive_endpoints_require_auth_and_filter_private_rooms() -> None:
    mysql_srv = _make_mysql_server()
    unauth = FakeRequest()

    assert (await mysql_srv.handle_get_rooms_public(unauth)).status == 401
    assert (await mysql_srv.handle_get_folders(unauth)).status == 401
    assert (await mysql_srv.handle_get_materials(unauth)).status == 401
    assert (await mysql_srv.handle_get_material_file(FakeRequest(match_info={"path": "a.txt"}))).status == 401
    assert (await mysql_srv.handle_upload(FakeRequest(match_info={"filename": "a.txt"}))).status == 401
    assert (await mysql_srv.handle_orq_upload(unauth)).status == 401

    login_resp = await mysql_srv.handle_login_api(FakeRequest(post_data={"username": "alice", "password": "secret123"}))
    token = login_resp.cookies["session_token"].value
    resp_rooms = await mysql_srv.handle_get_rooms_public(FakeRequest(cookies={"session_token": token}))
    assert resp_rooms.status == 200
    room_names = [r["name"] for r in json.loads(resp_rooms.text)["rooms"]]
    assert "geral" in room_names
    assert "vip" not in room_names


def test_chat_html_requests_current_password_for_password_change() -> None:
    html = (REPO_ROOT / "server" / "public" / "chat.html").read_text(encoding="utf-8")
    assert "profile-current-password-input" in html
    assert "current_password" in html
