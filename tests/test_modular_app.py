from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.conftest import FakeRequest, RecordingWS


@pytest.mark.asyncio
async def test_modular_app_factory_auth_rooms_and_security_headers(tmp_path) -> None:
    from deepcord.api.middlewares import security_headers_middleware
    from deepcord.app import create_app
    from deepcord.config import DeepCordConfig
    from deepcord.repositories.json_store import JSONRepository

    (tmp_path / "public" / "js").mkdir(parents=True)
    (tmp_path / "public" / "js" / "common.js").write_text("window.DeepCord={};", encoding="utf-8")
    (tmp_path / "secret.py").write_text("SECRET=1", encoding="utf-8")

    cfg = DeepCordConfig(
        storage_backend="json",
        public_dir=tmp_path / "public",
        uploads_dir=tmp_path / "uploads",
        knowledge_dir=tmp_path / "conhecimento",
        json_data_file=tmp_path / "store.json",
    )
    repo = JSONRepository(cfg.json_data_file)
    app, dc = create_app(config=cfg, repo=repo)

    # Security middleware attaches required headers
    async def _ok_handler(req):
        from aiohttp import web
        return web.json_response({"ok": True})

    mw_resp = await security_headers_middleware(FakeRequest(), _ok_handler)
    assert mw_resp.headers["X-Content-Type-Options"] == "nosniff"
    assert mw_resp.headers["X-Frame-Options"] == "DENY"
    assert "Referrer-Policy" in mw_resp.headers

    # Register blocks is_admin escalation
    reg = await dc.handle_register(
        FakeRequest(post_data={"username": "alice", "password": "password123", "is_admin": "true"})
    )
    assert json.loads(reg.text)["is_admin"] is False
    assert repo.is_admin("alice") is False

    # Login sets HttpOnly cookie and grants /api/rooms/public access
    login = await dc.handle_login_api(FakeRequest(post_data={"username": "alice", "password": "password123"}))
    assert json.loads(login.text)["success"] is True
    tok = login.cookies["session_token"].value

    repo.create_room("vip", "admin", is_private=True, password="pin99")
    rooms_resp = await dc.handle_get_rooms_public(FakeRequest(cookies={"session_token": tok}))
    assert rooms_resp.status == 200
    names = [r["name"] for r in json.loads(rooms_resp.text)["rooms"]]
    assert "geral" in names and "vip" not in names

    # Nested safe static asset served; traversal & .py blocked
    r_js = await dc.handle_static(FakeRequest(match_info={"path": "js/common.js"}))
    assert r_js.status == 200
    r_trav = await dc.handle_static(FakeRequest(match_info={"path": "../secret.py"}))
    assert r_trav.status in (403, 404)

    # Logout revokes session
    await dc.handle_logout_api(FakeRequest(cookies={"session_token": tok}))
    after_logout = await dc.handle_get_rooms_public(FakeRequest(cookies={"session_token": tok}))
    assert after_logout.status == 401


@pytest.mark.asyncio
async def test_modular_ws_dispatcher_isolates_rooms_and_persists_profile_photo(tmp_path) -> None:
    from deepcord.app import create_app
    from deepcord.config import DeepCordConfig
    from deepcord.repositories.json_store import JSONRepository

    cfg = DeepCordConfig(
        storage_backend="json",
        public_dir=tmp_path / "public",
        uploads_dir=tmp_path / "uploads",
        knowledge_dir=tmp_path / "conhecimento",
        json_data_file=tmp_path / "store.json",
    )
    repo = JSONRepository(cfg.json_data_file)
    repo.register_user("alice", "password123")
    repo.register_user("eve", "password123")
    repo.create_room("vip", "alice", is_private=True, password="pin99")

    _, dc = create_app(config=cfg, repo=repo)
    ws_alice = RecordingWS()
    ws_eve = RecordingWS()
    dc.hub.register("alice", ws_alice)
    dc.hub.register("eve", ws_eve)

    # Message in private room goes ONLY to members (alice), NOT eve
    await dc.dispatcher.dispatch("alice", {"type": "message", "room": "vip", "content": "confidencial"})
    assert len(ws_alice.sent_str) == 1
    assert len(ws_eve.sent_str) == 0

    # Profile photo persisted in repository
    await dc.dispatcher.dispatch(
        "alice",
        {"type": "update_profile", "display_name": "Alice Silva", "photo_base64": "data:image/jpeg;base64,XYZ"},
    )
    prof = repo.get_profile("alice")
    assert prof["display_name"] == "Alice Silva"
    assert prof["photo_base64"] == "data:image/jpeg;base64,XYZ"

    # change_password requires valid current_password
    await dc.dispatcher.dispatch("alice", {"type": "change_password", "new_password": "hacked123"})
    assert repo.authenticate_user("alice", "password123") is True
    await dc.dispatcher.dispatch(
        "alice",
        {"type": "change_password", "current_password": "password123", "new_password": "novaSenha99"},
    )
    assert repo.authenticate_user("alice", "novaSenha99") is True

    # delete_room protects geral
    await dc.dispatcher.dispatch("admin", {"type": "delete_room", "room": "geral"})
    assert repo.get_room_details("geral") is not None

    # send_room_list hides private 'vip' room from 'eve' while showing it to 'alice'
    await dc.dispatcher.send_room_list()
    alice_rooms = [r["name"] for r in ws_alice.sent_json[-1]["rooms"]]
    eve_rooms = [r["name"] for r in ws_eve.sent_json[-1]["rooms"]]
    assert "vip" in alice_rooms
    assert "vip" not in eve_rooms

    # Non-numeric reminder in add_event does not raise
    await dc.dispatcher.dispatch(
        "alice",
        {"type": "add_event", "title": "Prova", "date": "2026-12-20", "reminder": "abc"},
    )
    assert repo.get_events("alice")[0]["reminder"] == 0
