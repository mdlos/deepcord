from __future__ import annotations

from datetime import date, datetime, timedelta
from unittest.mock import MagicMock

import pytest

import database
import server_admin
import server_admin2
import websocket_handler
from tests.conftest import FakeRequest, RecordingWS


def _make_db_with_mock_cursor():
    db = database.Database()
    db.connection = MagicMock()
    db.cursor = MagicMock()
    return db


def test_database_get_private_messages_exists_and_returns_chronological_dms() -> None:
    db = _make_db_with_mock_cursor()
    # DB returns DESC order; method must return chronological ASC order
    db.cursor.fetchall.return_value = [
        {
            "id": 20,
            "from_user": "bob",
            "to_user": "alice",
            "message": "segunda",
            "timestamp": datetime(2026, 12, 10, 10, 2, 0),
        },
        {
            "id": 10,
            "from_user": "alice",
            "to_user": "bob",
            "message": "primeira",
            "timestamp": datetime(2026, 12, 10, 10, 1, 0),
        },
    ]

    assert hasattr(db, "get_private_messages"), "Database.get_private_messages must exist"
    msgs = db.get_private_messages("alice", "bob", limit=50)

    sql, params = db.cursor.execute.call_args[0]
    assert "ORDER BY id DESC LIMIT %s" in sql
    assert params == ("alice", "bob", "bob", "alice", 50)
    assert [m["id"] for m in msgs] == ["10", "20"]
    assert msgs[0]["type"] == "private"
    assert msgs[0]["from"] == "alice"
    assert msgs[0]["to"] == "bob"
    assert msgs[0]["content"] == "primeira"


def test_database_get_room_messages_returns_newest_messages_in_chronological_order() -> None:
    db = _make_db_with_mock_cursor()
    db.cursor.fetchall.return_value = [
        {
            "id": 102,
            "from_user": "bob",
            "message": "mais nova",
            "timestamp": datetime(2026, 12, 10, 11, 0, 0),
            "file_path": None,
            "file_name": None,
            "file_size": 0,
            "message_type": "text",
        },
        {
            "id": 101,
            "from_user": "alice",
            "message": "anterior",
            "timestamp": datetime(2026, 12, 10, 10, 59, 0),
            "file_path": None,
            "file_name": None,
            "file_size": 0,
            "message_type": "text",
        },
    ]

    msgs = db.get_room_messages("geral", limit=50)
    sql = db.cursor.execute.call_args[0][0]
    assert "ORDER BY id DESC LIMIT %s" in sql
    assert [m["id"] for m in msgs] == ["101", "102"]


def test_database_get_events_formats_pre_10am_timedelta_with_leading_zero() -> None:
    db = _make_db_with_mock_cursor()
    db.cursor.fetchall.return_value = [
        {
            "id": "e1",
            "title": "Aula matinal",
            "event_date": date(2026, 12, 11),
            "event_time": timedelta(hours=9, minutes=5),
            "discipline": "ES",
            "description": "",
            "reminder": 15,
            "done": False,
            "created_at": datetime(2026, 12, 10, 8, 0, 0),
        }
    ]

    events = db.get_events("alice")
    assert events[0]["time"] == "09:05"


class _PortableFakeWS(RecordingWS):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__()

    async def prepare(self, request):
        return self


@pytest.mark.asyncio
async def test_server_admin_ws_close_uses_keyword_code_and_bytes_message(monkeypatch) -> None:
    monkeypatch.setattr(server_admin.web, "WebSocketResponse", _PortableFakeWS)
    srv = object.__new__(server_admin.ChatServer)
    srv.clients = {}
    srv.db = MagicMock()
    srv.db.user_exists.return_value = False

    ws = await srv.handle_websocket(FakeRequest(query={"username": "desconhecido"}))
    assert ws.closed is True
    assert ws.close_code == 1008
    assert isinstance(ws.close_message, bytes)


@pytest.mark.asyncio
async def test_server_admin2_ws_close_uses_keyword_code_and_bytes_message(monkeypatch) -> None:
    monkeypatch.setattr(server_admin2.web, "WebSocketResponse", _PortableFakeWS)
    srv = object.__new__(server_admin2.ChatServer)
    srv.users = {}
    srv.clients = {}

    ws = await srv.handle_websocket(FakeRequest(query={"username": "desconhecido"}))
    assert ws.closed is True
    assert ws.close_code == 1008
    assert isinstance(ws.close_message, bytes)


@pytest.mark.asyncio
async def test_websocket_handler_uses_send_str_and_keyword_close() -> None:
    handler = websocket_handler.WebSocketHandler(database=MagicMock())

    # Reject missing username using aiohttp keyword-only close()
    ws_reject = RecordingWS()
    await handler.handle_connection(ws_reject, "")
    assert ws_reject.closed is True
    assert ws_reject.close_code == 1008
    assert isinstance(ws_reject.close_message, bytes)

    # Broadcast and private must use send_str (RecordingWS deliberately has no .send())
    ws_alice = RecordingWS()
    ws_bob = RecordingWS()
    handler.user_sockets = {"alice": ws_alice, "bob": ws_bob}

    await handler.broadcast_message("alice", "ola")
    assert len(ws_alice.sent_str) == 1
    assert len(ws_bob.sent_str) == 1

    await handler.send_private_message("alice", "bob", "segredo")
    assert len(ws_bob.sent_str) == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("rel_path", ["server/server.py", "server.py"])
async def test_legacy_server_logs_valid_security_enum_events(rel_path: str) -> None:
    import importlib.util
    from pathlib import Path

    mod_path = Path(__file__).resolve().parent.parent / rel_path
    spec = importlib.util.spec_from_file_location("legacy_server_mod", mod_path)
    assert spec and spec.loader
    legacy_server = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(legacy_server)

    srv = object.__new__(legacy_server.ChatServer)
    srv.local_ip = "127.0.0.1"
    srv.port = 8081
    srv.db = MagicMock()
    srv.db.authenticate_user.side_effect = [True, False]
    srv.db.generate_auto_login_token.return_value = "tok"

    await srv.handle_login(FakeRequest(post_data={"username": "alice", "password": "ok"}))
    await srv.handle_login(FakeRequest(post_data={"username": "alice", "password": "bad"}))

    logged_types = [call.args[1] for call in srv.db.log_security_event.call_args_list]
    valid_enum = {"login", "logout", "failed_login", "recovery_request", "password_change", "register"}
    assert logged_types == ["login", "failed_login"]
    assert set(logged_types).issubset(valid_enum)
