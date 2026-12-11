from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

import server_admin
import server_admin2
from tests.conftest import FakeRequest

REPO_ROOT = Path(__file__).resolve().parent.parent


def _make_mysql_server():
    srv = object.__new__(server_admin.ChatServer)
    srv.clients = {}
    srv.sessions = {"admin-tok": "admin"}
    srv.ai_username = "🤖 IA DeepCord"
    srv.orchestrator_username = "🧠 Orquestrador"
    srv.db = MagicMock()
    srv.db.is_admin.side_effect = lambda u: u == "admin"
    srv.db.register_user.return_value = True
    srv.db.get_room_details.return_value = None
    srv.db.create_room.return_value = True
    srv.broadcast = AsyncMock()
    srv.send_room_list = AsyncMock()
    return srv


def _make_json_server():
    srv = object.__new__(server_admin2.ChatServer)
    srv.clients = {}
    srv.sessions = {"admin-tok": "admin"}
    srv.ai_username = "🤖 IA DeepCord"
    srv.orchestrator_username = "🧠 Orquestrador"
    srv.users = {"admin": {"password": "x", "is_admin": True, "email": "a@a.com"}}
    srv.rooms = {"geral": {"members": {"admin"}, "owner": "admin", "password": None, "is_private": False}}
    srv.room_messages = {"geral": []}
    srv.save_data = MagicMock()
    srv.broadcast = AsyncMock()
    srv.send_room_list = AsyncMock()
    return srv


@pytest.mark.asyncio
async def test_mysql_public_register_blocks_is_admin_escalation() -> None:
    srv = _make_mysql_server()
    req = FakeRequest(
        post_data={
            "username": "atacante",
            "password": "password123",
            "email": "a@evil.test",
            "is_admin": "true",
        }
    )
    resp = await srv.handle_register(req)
    body = json.loads(resp.text)
    assert body["success"] is True
    assert body["is_admin"] is False
    srv.db.register_user.assert_called_once_with("atacante", "password123", "a@evil.test", is_admin=False)


@pytest.mark.asyncio
async def test_json_public_register_blocks_is_admin_escalation() -> None:
    srv = _make_json_server()
    req = FakeRequest(
        post_data={
            "username": "atacante",
            "password": "password123",
            "email": "a@evil.test",
            "is_admin": "true",
        }
    )
    resp = await srv.handle_register(req)
    body = json.loads(resp.text)
    assert body["success"] is True
    assert body["is_admin"] is False
    assert srv.users["atacante"]["is_admin"] is False


@pytest.mark.asyncio
async def test_admin_users_endpoint_enforces_auth_and_allows_admin_creation() -> None:
    mysql_srv = _make_mysql_server()
    unauth = FakeRequest(
        post_data={"action": "create", "username": "novo_adm", "password": "password123", "is_admin": "true"}
    )
    resp_403 = await mysql_srv.handle_admin_users(unauth)
    assert resp_403.status == 403

    auth = FakeRequest(
        cookies={"admin_token": "admin-tok"},
        post_data={"action": "create", "username": "novo_adm", "password": "password123", "is_admin": "true"},
    )
    resp_ok = await mysql_srv.handle_admin_users(auth)
    assert json.loads(resp_ok.text)["success"] is True
    mysql_srv.db.register_user.assert_called_once_with("novo_adm", "password123", "", is_admin=True)

    json_srv = _make_json_server()
    resp_json_ok = await json_srv.handle_admin_users(auth)
    assert json.loads(resp_json_ok.text)["success"] is True
    assert json_srv.users["novo_adm"]["is_admin"] is True


@pytest.mark.asyncio
async def test_admin_rooms_respects_private_flag() -> None:
    mysql_srv = _make_mysql_server()
    req = FakeRequest(
        cookies={"admin_token": "admin-tok"},
        post_data={"action": "create", "name": "secreta", "private": "true"},
    )
    resp = await mysql_srv.handle_admin_rooms(req)
    assert json.loads(resp.text)["success"] is True
    mysql_srv.db.create_room.assert_called_once_with("secreta", "admin", is_private=True)

    json_srv = _make_json_server()
    resp_json = await json_srv.handle_admin_rooms(req)
    assert json.loads(resp_json.text)["success"] is True
    assert json_srv.rooms["secreta"]["is_private"] is True
    assert "admin" in json_srv.rooms["secreta"]["members"]


def test_admin_html_uses_admin_users_endpoint_and_preserves_user_stats() -> None:
    html = (REPO_ROOT / "server" / "public" / "admin.html").read_text(encoding="utf-8")
    assert "/api/register" not in html, "admin.html must create users via /api/admin/users, not /api/register"
    assert "/api/admin/users" in html
    assert "updateStats(null)" not in html, "loadRooms() must not wipe user KPI counters by passing null"
