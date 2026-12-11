from __future__ import annotations

from http.cookies import SimpleCookie
import json
import sys
import types
from dataclasses import dataclass, field
from enum import IntEnum
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = REPO_ROOT / "src"
SERVER_DIR = REPO_ROOT / "server"

for _p in (SRC_DIR, SERVER_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))


def _install_mysql_stub_if_missing() -> None:
    if "mysql" in sys.modules:
        return
    try:
        import mysql.connector  # noqa: F401
        return
    except ImportError:
        pass

    mysql_pkg = types.ModuleType("mysql")
    connector_mod = types.ModuleType("mysql.connector")

    class Error(Exception):
        pass

    def connect(**kwargs: Any) -> Any:
        raise Error("Stub mysql.connector.connect called without mock")

    connector_mod.Error = Error  # type: ignore[attr-defined]
    connector_mod.connect = connect  # type: ignore[attr-defined]
    mysql_pkg.connector = connector_mod  # type: ignore[attr-defined]
    sys.modules["mysql"] = mysql_pkg
    sys.modules["mysql.connector"] = connector_mod


def _install_aiohttp_stub_if_missing() -> None:
    if "aiohttp" in sys.modules:
        return
    try:
        import aiohttp  # noqa: F401
        return
    except ImportError:
        pass

    aiohttp_mod = types.ModuleType("aiohttp")
    web_mod = types.ModuleType("aiohttp.web")

    class WSMsgType(IntEnum):
        CONTINUATION = 0x0
        TEXT = 0x1
        BINARY = 0x2
        PING = 0x9
        PONG = 0xA
        CLOSE = 0x8
        CLOSING = 0x100
        CLOSED = 0x101
        ERROR = 0x102

    class ClientTimeout:
        def __init__(self, total: float | None = None, **kwargs: Any) -> None:
            self.total = total
            self.kwargs = kwargs

    class ClientSession:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            self.closed = False

        async def __aenter__(self) -> "ClientSession":
            return self

        async def __aexit__(self, *args: Any) -> None:
            self.closed = True

        async def close(self) -> None:
            self.closed = True

    class Response:
        def __init__(
            self,
            *,
            body: Any = None,
            status: int = 200,
            text: str | None = None,
            content_type: str | None = None,
            headers: dict[str, str] | None = None,
        ) -> None:
            self.status = status
            self.text = text
            self.body = body
            self.content_type = content_type
            self.headers: dict[str, str] = dict(headers or {})
            self.cookies: SimpleCookie = SimpleCookie()

        def set_cookie(self, name: str, value: str, **kwargs: Any) -> None:
            self.cookies[name] = value
            morsel = self.cookies[name]
            for key, val in kwargs.items():
                attr = key.replace("_", "-")
                if val is True:
                    morsel[attr] = True
                elif val is not False and val is not None:
                    morsel[attr] = str(val)

        def del_cookie(self, name: str, **kwargs: Any) -> None:
            self.set_cookie(name, "", max_age=0, **kwargs)

    def json_response(data: Any, *, status: int = 200, headers: dict[str, str] | None = None) -> Response:
        return Response(
            text=json.dumps(data),
            status=status,
            content_type="application/json",
            headers=headers,
        )

    class FileResponse(Response):
        def __init__(self, path: str | Path, *, headers: dict[str, str] | None = None, status: int = 200) -> None:
            super().__init__(status=status, headers=headers)
            self.path = Path(path)

    class WebSocketResponse:
        """Faithful minimal aiohttp WebSocketResponse enforcing keyword-only close()."""

        def __init__(self, *args: Any, **kwargs: Any) -> None:
            self.init_kwargs = kwargs
            self.sent: list[Any] = []
            self.closed = False
            self.close_code: int | None = None
            self.close_message: bytes | None = None
            self._incoming: list[Any] = []

        async def prepare(self, request: Any) -> "WebSocketResponse":
            return self

        async def send_str(self, data: str) -> None:
            self.sent.append(data)

        async def send_json(self, data: Any) -> None:
            self.sent.append(data)

        async def close(self, *, code: int = 1000, message: bytes = b"") -> bool:
            if not isinstance(message, (bytes, bytearray)):
                raise TypeError("message must be bytes")
            self.closed = True
            self.close_code = code
            self.close_message = bytes(message)
            return True

        def __aiter__(self):
            return self._iter_incoming()

        async def _iter_incoming(self):
            for item in self._incoming:
                yield item

    class Router:
        def __init__(self) -> None:
            self.routes: list[tuple[str, str, Any]] = []

        def add_get(self, path: str, handler: Any) -> None:
            self.routes.append(("GET", path, handler))

        def add_post(self, path: str, handler: Any) -> None:
            self.routes.append(("POST", path, handler))

        def add_static(self, prefix: str, path: str | Path, **kwargs: Any) -> None:
            self.routes.append(("STATIC", prefix, path))

    class Application:
        def __init__(self, *, client_max_size: int = 1024**2, middlewares: list[Any] | None = None) -> None:
            self.client_max_size = client_max_size
            self.middlewares = list(middlewares or [])
            self.router = Router()
            self.on_startup: list[Any] = []
            self.on_cleanup: list[Any] = []

    class AppRunner:
        def __init__(self, app: Application) -> None:
            self.app = app

        async def setup(self) -> None:
            pass

    class TCPSite:
        def __init__(self, runner: AppRunner, host: str, port: int) -> None:
            self.runner = runner
            self.host = host
            self.port = port

        async def start(self) -> None:
            pass

    web_mod.Response = Response  # type: ignore[attr-defined]
    web_mod.json_response = json_response  # type: ignore[attr-defined]
    web_mod.FileResponse = FileResponse  # type: ignore[attr-defined]
    web_mod.WebSocketResponse = WebSocketResponse  # type: ignore[attr-defined]
    web_mod.Application = Application  # type: ignore[attr-defined]
    web_mod.AppRunner = AppRunner  # type: ignore[attr-defined]
    web_mod.TCPSite = TCPSite  # type: ignore[attr-defined]
    web_mod.middleware = lambda fn: fn  # type: ignore[attr-defined]

    aiohttp_mod.web = web_mod  # type: ignore[attr-defined]
    aiohttp_mod.WSMsgType = WSMsgType  # type: ignore[attr-defined]
    aiohttp_mod.ClientTimeout = ClientTimeout  # type: ignore[attr-defined]
    aiohttp_mod.ClientSession = ClientSession  # type: ignore[attr-defined]

    sys.modules["aiohttp"] = aiohttp_mod
    sys.modules["aiohttp.web"] = web_mod


_install_mysql_stub_if_missing()
_install_aiohttp_stub_if_missing()


@dataclass
class FakeRequest:
    query: dict[str, str] = field(default_factory=dict)
    match_info: dict[str, str] = field(default_factory=dict)
    cookies: dict[str, str] = field(default_factory=dict)
    headers: dict[str, str] = field(default_factory=dict)
    post_data: dict[str, Any] = field(default_factory=dict)
    remote: str = "127.0.0.1"
    scheme: str = "http"

    async def post(self) -> dict[str, Any]:
        return self.post_data

    async def json(self) -> dict[str, Any]:
        return self.post_data


class RecordingWS:
    """Test double matching aiohttp WebSocketResponse send/close contract."""

    def __init__(self) -> None:
        self.sent_json: list[dict[str, Any]] = []
        self.sent_str: list[str] = []
        self.closed = False
        self.close_code: int | None = None
        self.close_message: bytes | None = None

    async def send_json(self, payload: dict[str, Any]) -> None:
        self.sent_json.append(payload)

    async def send_str(self, data: str) -> None:
        self.sent_str.append(data)

    async def close(self, *, code: int = 1000, message: bytes = b"") -> bool:
        if not isinstance(message, (bytes, bytearray)):
            raise TypeError("message must be bytes")
        self.closed = True
        self.close_code = code
        self.close_message = bytes(message)
        return True
