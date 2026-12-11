from __future__ import annotations

import base64
import json

import pytest

from tests.conftest import FakeRequest, RecordingWS


@pytest.mark.asyncio
async def test_modular_app_end_to_end_user_room_upload_agenda_and_admin_flow(tmp_path) -> None:
    from deepcord.api.middlewares import security_headers_middleware
    from deepcord.app import create_app
    from deepcord.config import DeepCordConfig
    from deepcord.repositories.json_store import JSONRepository

    (tmp_path / "public").mkdir()
    (tmp_path / "public" / "tokens.css").write_text(":root{}", encoding="utf-8")

    cfg = DeepCordConfig(
        storage_backend="json",
        public_dir=tmp_path / "public",
        uploads_dir=tmp_path / "uploads",
        knowledge_dir=tmp_path / "conhecimento",
        json_data_file=tmp_path / "e2e_store.json",
    )
    repo = JSONRepository(cfg.json_data_file)
    _, dc = create_app(config=cfg, repo=repo)

    # 1. Public registration (blocks is_admin escalation) + login
    reg = await dc.handle_register(
        FakeRequest(post_data={"username": "alice", "password": "password123", "email": "alice@test.local", "is_admin": "true"})
    )
    assert json.loads(reg.text)["is_admin"] is False

    reg_bob = await dc.handle_register(
        FakeRequest(post_data={"username": "bob", "password": "password123", "email": "bob@test.local"})
    )
    assert json.loads(reg_bob.text)["success"] is True

    login_alice = await dc.handle_login_api(FakeRequest(post_data={"username": "alice", "password": "password123"}))
    tok_alice = login_alice.cookies["session_token"].value

    # 2. Register WS clients & create private room
    ws_alice = RecordingWS()
    ws_bob = RecordingWS()
    dc.hub.register("alice", ws_alice)
    dc.hub.register("bob", ws_bob)

    await dc.dispatcher.dispatch("alice", {"type": "create_private_room", "name": "estudo_es", "password": "pin99"})
    assert repo.get_room_details("estudo_es") is not None

    # Wrong password does NOT join
    await dc.dispatcher.dispatch("bob", {"type": "join_private_room", "name": "estudo_es", "password": "errada"})
    assert not repo.is_room_member("estudo_es", "bob")

    # Right password joins
    await dc.dispatcher.dispatch("bob", {"type": "join_private_room", "name": "estudo_es", "password": "pin99"})
    assert repo.is_room_member("estudo_es", "bob")

    # 3. Text message & file upload in private room -> safe download headers
    await dc.dispatcher.dispatch("alice", {"type": "message", "room": "estudo_es", "content": "material pronto"})
    assert any(json.loads(s).get("content") == "material pronto" for s in ws_bob.sent_str)

    b64_txt = base64.b64encode(b"resumo de engenharia").decode()
    await dc.dispatcher.dispatch(
        "alice",
        {"type": "file", "room": "estudo_es", "file_name": "resumo.txt", "data": b64_txt},
    )
    file_events = [json.loads(s) for s in ws_bob.sent_str if json.loads(s).get("type") == "file"]
    assert len(file_events) == 1
    disk_filename = file_events[0]["file_path"].rsplit("/", 1)[-1]

    dl_resp = await dc.handle_upload(
        FakeRequest(match_info={"filename": disk_filename}, cookies={"session_token": tok_alice})
    )
    assert dl_resp.status == 200
    assert "attachment" in dl_resp.headers["Content-Disposition"].lower()
    assert dl_resp.headers["X-Content-Type-Options"] == "nosniff"
    assert "sandbox" in dl_resp.headers["Content-Security-Policy"].lower()

    # 4. Agenda & discipline CRUD via WS dispatcher
    await dc.dispatcher.dispatch(
        "alice",
        {"type": "add_event", "title": "Entrega P2", "date": "2026-12-15", "time": "14:00", "reminder": "15"},
    )
    events = repo.get_events("alice")
    assert len(events) == 1 and events[0]["reminder"] == 15

    await dc.dispatcher.dispatch(
        "alice",
        {"type": "add_discipline", "name": "Engenharia de Software", "color": "#007a60"},
    )
    assert len(repo.get_disciplines("alice")) == 1

    # 5. Admin login + admin room creation + user password reset revokes user session
    adm_login = await dc.handle_admin_api_login(FakeRequest(post_data={"username": "admin", "password": "admin123"}))
    adm_tok = adm_login.cookies["admin_token"].value

    adm_room = await dc.handle_admin_rooms(
        FakeRequest(cookies={"admin_token": adm_tok}, post_data={"action": "create", "name": "avisos", "private": "false"})
    )
    assert json.loads(adm_room.text)["success"] is True

    pwd_reset = await dc.handle_admin_password(
        FakeRequest(cookies={"admin_token": adm_tok}, post_data={"username": "alice", "new_password": "novaSenha99"})
    )
    assert json.loads(pwd_reset.text)["success"] is True
    assert dc.sessions.get_authenticated_user({"session_token": tok_alice}, repo=repo) is None

    # 6. Security middleware applies headers to responses
    mw_resp = await security_headers_middleware(
        FakeRequest(),
        lambda _req: dc.handle_status(FakeRequest()),
    )
    assert mw_resp.headers["X-Content-Type-Options"] == "nosniff"
    assert mw_resp.headers["X-Frame-Options"] == "DENY"
