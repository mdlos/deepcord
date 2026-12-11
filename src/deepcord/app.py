from __future__ import annotations

from datetime import datetime
import json
import logging
from typing import Any

from aiohttp import WSMsgType, web

from deepcord.api.middlewares import security_headers_middleware
from deepcord.config import DeepCordConfig
from deepcord.repositories.base import DeepCordRepository
from deepcord.repositories.factory import create_repository
from deepcord.services.files import safe_resolve_under
from deepcord.services.sessions import SessionManager
from deepcord.ws.dispatcher import WebSocketDispatcher
from deepcord.ws.hub import WebSocketHub

logger = logging.getLogger(__name__)

_KNOWLEDGE_EXTENSIONS: frozenset[str] = frozenset(
    {".md", ".txt", ".pdf", ".png", ".jpg", ".jpeg", ".gif", ".webp"}
)


class DeepCordApp:
    """Modular aiohttp application shell wired via dependency injection."""

    def __init__(self, config: DeepCordConfig, repo: DeepCordRepository) -> None:
        self.config = config
        self.repo = repo
        self.sessions = SessionManager()
        self.hub = WebSocketHub()
        self.dispatcher = WebSocketDispatcher(
            repo=repo,
            hub=self.hub,
            sessions=self.sessions,
            config=config,
        )
        self.ai_username = self.dispatcher.ai_username
        self.orchestrator_username = self.dispatcher.orchestrator_username

        self.config.uploads_dir.mkdir(parents=True, exist_ok=True)
        self.config.knowledge_dir.mkdir(parents=True, exist_ok=True)

        self.app = web.Application(
            client_max_size=50 * 1024 * 1024,
            middlewares=[security_headers_middleware],
        )
        self._setup_routes()

    def _setup_routes(self) -> None:
        router = self.app.router
        router.add_get("/", self.handle_index)
        router.add_get("/login", self.handle_login)
        router.add_get("/chat", self.handle_chat)
        router.add_get("/admin", self.handle_admin)
        router.add_get("/admin/login", self.handle_admin_login_page)
        router.add_post("/admin/api/login", self.handle_admin_api_login)
        router.add_post("/admin/api/logout", self.handle_admin_api_logout)
        router.add_get("/admin/api/verify", self.handle_admin_api_verify)

        router.add_get("/ws", self.handle_websocket)
        router.add_get("/api/status", self.handle_status)
        router.add_get("/api/users", self.handle_get_users)
        router.add_get("/api/rooms", self.handle_get_rooms)
        router.add_get("/api/rooms/public", self.handle_get_rooms_public)

        router.add_post("/api/login", self.handle_login_api)
        router.add_post("/api/logout", self.handle_logout_api)
        router.add_post("/api/register", self.handle_register)
        router.add_post("/api/reset-password", self.handle_reset_password)

        router.add_post("/api/admin/users", self.handle_admin_users)
        router.add_post("/api/admin/password", self.handle_admin_password)
        router.add_post("/api/admin/delete", self.handle_admin_delete)
        router.add_post("/api/admin/rooms", self.handle_admin_rooms)
        router.add_post("/api/admin/rooms/delete", self.handle_admin_delete_room)

        router.add_get("/api/folders", self.handle_get_folders)
        router.add_get("/api/materials", self.handle_get_materials)
        router.add_get("/api/materials/file/{path:.*}", self.handle_get_material_file)
        router.add_get("/uploads/{filename}", self.handle_upload)
        router.add_get("/{path:.*}", self.handle_static)

    # ------------------------------------------------------------------
    # Internal auth & file helpers
    # ------------------------------------------------------------------
    def _require_admin(self, request: Any) -> tuple[str | None, web.Response | None]:
        username = self.sessions.get_admin_user(request.cookies)
        if (
            not username
            or not self.repo.user_exists(username)
            or not self.repo.is_admin(username)
        ):
            return (
                None,
                web.json_response({"success": False, "message": "Acesso negado"}, status=403),
            )
        return (username, None)

    def _serve_public_file(self, rel_path: str) -> web.Response:
        target = safe_resolve_under(self.config.public_dir, rel_path)
        if target is None:
            return web.Response(status=404)
        if target.suffix.lower() == ".py":
            return web.Response(status=403, text="Acesso negado")
        return web.FileResponse(target)

    @staticmethod
    def _set_session_cookie(
        response: web.Response,
        request: Any,
        name: str,
        token: str,
        max_age: int,
    ) -> None:
        response.set_cookie(
            name,
            token,
            max_age=max_age,
            httponly=True,
            samesite="Lax",
            secure=(getattr(request, "scheme", "http") == "https"),
        )

    # ------------------------------------------------------------------
    # Pages & static assets
    # ------------------------------------------------------------------
    async def handle_index(self, request: Any) -> web.Response:
        return self._serve_public_file("index.html")

    async def handle_login(self, request: Any) -> web.Response:
        return self._serve_public_file("login.html")

    async def handle_chat(self, request: Any) -> web.Response:
        return self._serve_public_file("chat.html")

    async def handle_admin_login_page(self, request: Any) -> web.Response:
        return self._serve_public_file("admin_login.html")

    async def handle_admin(self, request: Any) -> web.Response:
        username = self.sessions.get_admin_user(request.cookies)
        if (
            not username
            or not self.repo.user_exists(username)
            or not self.repo.is_admin(username)
        ):
            return web.Response(status=302, headers={"Location": "/admin/login"})
        return self._serve_public_file("admin.html")

    async def handle_static(self, request: Any) -> web.Response:
        rel_path = request.match_info.get("path", "")
        if not rel_path or rel_path == "/":
            rel_path = "index.html"
        return self._serve_public_file(rel_path)

    # ------------------------------------------------------------------
    # Status & Auth API
    # ------------------------------------------------------------------
    async def handle_status(self, request: Any) -> web.Response:
        return web.json_response(
            {
                "status": "online",
                "clients": len(self.hub.clients),
                "persistence": self.config.storage_backend,
            }
        )

    async def handle_login_api(self, request: Any) -> web.Response:
        data = await request.post()
        username = str(data.get("username", ""))
        password = str(data.get("password", ""))
        if not username or not password or not self.repo.user_exists(username):
            return web.json_response({"success": False, "message": "Credenciais inválidas"})
        ok, is_admin = self.repo.authenticate_user_ex(username, password)
        if not ok:
            return web.json_response({"success": False, "message": "Credenciais inválidas"})

        token = self.sessions.create_user_session(username)
        response = web.json_response(
            {
                "success": True,
                "message": "Login realizado",
                "username": username,
                "is_admin": is_admin,
            }
        )
        self._set_session_cookie(response, request, "session_token", token, max_age=86400)
        return response

    async def handle_logout_api(self, request: Any) -> web.Response:
        token = request.cookies.get("session_token", "")
        self.sessions.revoke_token(token)
        response = web.json_response({"success": True})
        response.del_cookie("session_token")
        return response

    async def handle_register(self, request: Any) -> web.Response:
        data = await request.post()
        username = str(data.get("username", ""))
        password = str(data.get("password", ""))
        email = str(data.get("email", ""))

        if not username or not password:
            return web.json_response({"success": False, "message": "Obrigatório"})
        if len(username) < 3:
            return web.json_response({"success": False, "message": "Usuário mínimo 3"})
        if len(password) < 6:
            return web.json_response({"success": False, "message": "Senha mínimo 6"})
        if username in (self.ai_username, self.orchestrator_username):
            return web.json_response({"success": False, "message": "Nome reservado"})

        if not self.repo.register_user(username, password, email, is_admin=False):
            return web.json_response({"success": False, "message": "Usuário já existe"})

        return web.json_response(
            {"success": True, "message": "Registrado", "is_admin": False}
        )

    async def handle_reset_password(self, request: Any) -> web.Response:
        data = await request.post()
        username = str(data.get("username", ""))
        if not self.repo.user_exists(username):
            return web.json_response({"success": False, "message": "Usuário não encontrado"})

        notified = False
        for client_name in list(self.hub.clients.keys()):
            if self.repo.is_admin(client_name):
                sent = await self.hub.send_json(
                    client_name,
                    {
                        "type": "system",
                        "content": f'🔔 "{username}" solicitou alteração de senha.',
                    },
                )
                notified = notified or sent

        if notified:
            return web.json_response({"success": True, "message": "Solicitação enviada"})
        return web.json_response({"success": False, "message": "Nenhum admin disponível"})

    # ------------------------------------------------------------------
    # Admin Auth & Management API
    # ------------------------------------------------------------------
    async def handle_admin_api_login(self, request: Any) -> web.Response:
        data = await request.post()
        username = str(data.get("username", ""))
        password = str(data.get("password", ""))

        if not username or not password or not self.repo.user_exists(username):
            return web.json_response(
                {"success": False, "message": "Credenciais inválidas"},
                status=401,
            )
        ok, is_admin = self.repo.authenticate_user_ex(username, password)
        if not ok:
            return web.json_response(
                {"success": False, "message": "Credenciais inválidas"},
                status=401,
            )
        if not is_admin:
            return web.json_response(
                {"success": False, "message": "Acesso negado"},
                status=403,
            )

        token = self.sessions.create_admin_session(username)
        response = web.json_response(
            {"success": True, "message": "Login realizado", "username": username}
        )
        self._set_session_cookie(response, request, "admin_token", token, max_age=3600)
        return response

    async def handle_admin_api_logout(self, request: Any) -> web.Response:
        token = request.cookies.get("admin_token", "")
        self.sessions.revoke_token(token)
        response = web.json_response({"success": True})
        response.del_cookie("admin_token")
        return response

    async def handle_admin_api_verify(self, request: Any) -> web.Response:
        username = self.sessions.get_admin_user(request.cookies)
        if username and self.repo.user_exists(username) and self.repo.is_admin(username):
            return web.json_response({"authenticated": True, "username": username})
        return web.json_response({"authenticated": False}, status=401)

    async def handle_get_users(self, request: Any) -> web.Response:
        _, denied = self._require_admin(request)
        if denied is not None:
            return denied
        users = self.repo.get_all_users(
            exclude=[self.ai_username, self.orchestrator_username]
        )
        for user in users:
            user["is_online"] = user.get("username") in self.hub.clients
        return web.json_response({"success": True, "users": users})

    async def handle_get_rooms(self, request: Any) -> web.Response:
        _, denied = self._require_admin(request)
        if denied is not None:
            return denied
        rooms = self.repo.get_all_rooms()
        counts = self.repo.get_room_message_counts()
        enriched: list[dict[str, Any]] = []
        for room in rooms:
            item = dict(room)
            rname = item["name"]
            members = self.repo.get_room_members(rname)
            item["members"] = members
            item["member_count"] = len(members)
            item["message_count"] = counts.get(rname, 0)
            enriched.append(item)
        return web.json_response({"success": True, "rooms": enriched})

    async def handle_get_rooms_public(self, request: Any) -> web.Response:
        username = self.sessions.get_authenticated_user(request.cookies, self.repo)
        if not username:
            return web.json_response(
                {"success": False, "message": "Autenticação obrigatória"},
                status=401,
            )

        rooms = self.repo.get_all_rooms()
        is_adm = self.repo.is_admin(username)
        counts = self.repo.get_room_message_counts()
        visible_rooms: list[dict[str, Any]] = []
        for room in rooms:
            rname = room["name"]
            members = self.repo.get_room_members(rname)
            if room.get("is_private") and username not in members and not is_adm:
                continue
            owner = room.get("owner") or room.get("created_by") or ""
            item = dict(room)
            item["owner"] = owner
            item["created_by"] = owner
            item["is_private"] = bool(room.get("is_private", False))
            item["members"] = members
            item["message_count"] = counts.get(rname, 0)
            visible_rooms.append(item)
        return web.json_response({"success": True, "rooms": visible_rooms})

    async def handle_admin_users(self, request: Any) -> web.Response:
        _, denied = self._require_admin(request)
        if denied is not None:
            return denied

        data = await request.post()
        action = str(data.get("action", ""))
        username = str(data.get("username", ""))

        if action == "list":
            users = self.repo.get_all_users(
                exclude=[self.ai_username, self.orchestrator_username]
            )
            for user in users:
                user["is_online"] = user.get("username") in self.hub.clients
            return web.json_response({"success": True, "users": users})

        if action == "create":
            password = str(data.get("password", ""))
            email = str(data.get("email", ""))
            is_admin = str(data.get("is_admin", "false")).lower() == "true"
            if not username or len(username) < 3:
                return web.json_response(
                    {"success": False, "message": "Usuário mínimo 3 caracteres"}
                )
            if username in (self.ai_username, self.orchestrator_username):
                return web.json_response({"success": False, "message": "Nome reservado"})
            if not password or len(password) < 6:
                return web.json_response(
                    {"success": False, "message": "Senha mínimo 6 caracteres"}
                )
            if not self.repo.register_user(username, password, email, is_admin=is_admin):
                return web.json_response({"success": False, "message": "Usuário já existe"})
            return web.json_response({"success": True, "message": "Usuário criado"})

        return web.json_response({"success": False, "message": "Ação inválida"})

    async def handle_admin_password(self, request: Any) -> web.Response:
        _, denied = self._require_admin(request)
        if denied is not None:
            return denied

        data = await request.post()
        username = str(data.get("username", ""))
        new_password = str(data.get("new_password", ""))
        if not self.repo.user_exists(username):
            return web.json_response({"success": False, "message": "Usuário não encontrado"})
        if len(new_password) < 6:
            return web.json_response(
                {"success": False, "message": "Senha mínimo 6 caracteres"}
            )

        self.repo.update_password_by_username(username, new_password)
        self.sessions.revoke_user(username)
        await self.hub.send_json(
            username,
            {"type": "system", "content": "🔐 Sua senha foi alterada"},
        )
        return web.json_response({"success": True, "message": "Senha alterada"})

    async def handle_admin_delete(self, request: Any) -> web.Response:
        admin_user, denied = self._require_admin(request)
        if denied is not None or admin_user is None:
            return denied  # type: ignore[return-value]

        data = await request.post()
        username = str(data.get("username", ""))
        if not self.repo.user_exists(username):
            return web.json_response({"success": False, "message": "Usuário não encontrado"})
        if username == admin_user or username == "admin":
            return web.json_response(
                {"success": False, "message": "Não é possível apagar este usuário"}
            )

        self.repo.delete_user(username)
        self.sessions.revoke_user(username)
        ws = self.hub.clients.get(username)
        if ws is not None:
            await self.hub.send_json(username, {"type": "system", "content": "🗑️ Conta removida"})
            try:
                await ws.close(code=1000, message=b"Conta removida")
            except Exception:
                pass
        return web.json_response({"success": True, "message": "Usuário removido"})

    async def handle_admin_rooms(self, request: Any) -> web.Response:
        admin_user, denied = self._require_admin(request)
        if denied is not None or admin_user is None:
            return denied  # type: ignore[return-value]

        data = await request.post()
        action = str(data.get("action", ""))
        room_name = str(data.get("name", ""))
        if action == "create":
            if not room_name or self.repo.get_room_details(room_name) is not None:
                return web.json_response({"success": False, "message": "Sala já existe"})
            is_private = str(data.get("private", "false")).lower() == "true"
            self.repo.create_room(room_name, admin_user, is_private=is_private)
            recipients = self.repo.get_room_members(room_name) if is_private else None
            await self.hub.broadcast_to_room(
                {"type": "system", "content": f'🏠 Sala "{room_name}" criada pelo admin'},
                recipients,
            )
            await self.dispatcher.send_room_list()
            return web.json_response(
                {"success": True, "message": f'Sala "{room_name}" criada'}
            )
        return web.json_response({"success": False, "message": "Ação inválida"})

    async def handle_admin_delete_room(self, request: Any) -> web.Response:
        _, denied = self._require_admin(request)
        if denied is not None:
            return denied

        data = await request.post()
        room_name = str(data.get("name", ""))
        if self.repo.get_room_details(room_name) is None:
            return web.json_response({"success": False, "message": "Sala não encontrada"})
        if room_name == "geral":
            return web.json_response(
                {"success": False, "message": "Não é possível apagar a sala geral"}
            )

        members = self.repo.get_room_members(room_name)
        self.repo.delete_room(room_name)
        await self.dispatcher.send_room_list()
        for member in members:
            await self.hub.send_json(
                member,
                {"type": "system", "content": f'🗑️ A sala "{room_name}" foi removida'},
            )
        return web.json_response({"success": True, "message": "Sala removida"})

    # ------------------------------------------------------------------
    # Knowledge materials & uploads
    # ------------------------------------------------------------------
    async def handle_get_folders(self, request: Any) -> web.Response:
        username = self.sessions.get_authenticated_user(request.cookies, self.repo)
        if not username:
            return web.json_response(
                {"success": False, "message": "Autenticação obrigatória"},
                status=401,
            )

        base_path = self.config.knowledge_dir
        base_path.mkdir(parents=True, exist_ok=True)
        folders: list[dict[str, Any]] = []
        for item in sorted(base_path.iterdir()):
            if item.is_dir() and not item.name.startswith("."):
                file_count = sum(
                    1
                    for f in item.rglob("*")
                    if f.is_file() and f.suffix.lower() in _KNOWLEDGE_EXTENSIONS
                )
                folders.append({"name": item.name, "file_count": file_count})
        return web.json_response({"success": True, "folders": folders})

    async def handle_get_materials(self, request: Any) -> web.Response:
        username = self.sessions.get_authenticated_user(request.cookies, self.repo)
        if not username:
            return web.json_response(
                {"success": False, "message": "Autenticação obrigatória"},
                status=401,
            )

        base_path = self.config.knowledge_dir
        base_path.mkdir(parents=True, exist_ok=True)
        materials: list[dict[str, Any]] = []
        for pasta in sorted(base_path.iterdir()):
            if not pasta.is_dir() or pasta.name.startswith("."):
                continue
            arquivos: list[dict[str, Any]] = []
            for f in sorted(pasta.rglob("*")):
                if not f.is_file() or f.suffix.lower() not in _KNOWLEDGE_EXTENSIONS:
                    continue
                rel = f.relative_to(base_path)
                arquivos.append(
                    {
                        "name": f.name,
                        "path": str(rel).replace("\\", "/"),
                        "size": f.stat().st_size,
                        "ext": f.suffix.lower(),
                        "modified": datetime.fromtimestamp(f.stat().st_mtime).isoformat(),
                    }
                )
            materials.append(
                {
                    "folder": pasta.name,
                    "file_count": len(arquivos),
                    "files": arquivos,
                }
            )
        return web.json_response({"success": True, "materials": materials})

    async def handle_get_material_file(self, request: Any) -> web.Response:
        username = self.sessions.get_authenticated_user(request.cookies, self.repo)
        if not username:
            return web.json_response(
                {"success": False, "message": "Autenticação obrigatória"},
                status=401,
            )

        rel_path = request.match_info.get("path", "")
        if not rel_path:
            return web.Response(status=400, text="Caminho inválido")
        target = safe_resolve_under(self.config.knowledge_dir, rel_path)
        if target is None:
            return web.Response(status=404, text="Arquivo não encontrado")
        if target.suffix.lower() not in _KNOWLEDGE_EXTENSIONS:
            return web.Response(status=403, text="Tipo de arquivo não permitido")
        return web.FileResponse(
            target,
            headers={
                "Content-Disposition": f'attachment; filename="{target.name}"',
                "X-Content-Type-Options": "nosniff",
            },
        )

    async def handle_upload(self, request: Any) -> web.Response:
        username = self.sessions.get_authenticated_user(request.cookies, self.repo)
        if not username:
            return web.json_response(
                {"success": False, "message": "Autenticação obrigatória"},
                status=401,
            )

        filename = request.match_info.get("filename", "")
        if "/" in filename:
            return web.Response(status=404)
        target = safe_resolve_under(self.config.uploads_dir, filename)
        if target is None:
            return web.Response(status=404)
        return web.FileResponse(
            target,
            headers={
                "Content-Disposition": f'attachment; filename="{target.name}"',
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "sandbox",
            },
        )

    # ------------------------------------------------------------------
    # WebSocket endpoint
    # ------------------------------------------------------------------
    async def handle_websocket(self, request: Any) -> web.WebSocketResponse:
        ws = web.WebSocketResponse(heartbeat=30.0, max_msg_size=35 * 1024 * 1024)
        await ws.prepare(request)

        username = self.sessions.get_authenticated_user(request.cookies, self.repo)
        if not username:
            await ws.close(code=1008, message=b"Autenticacao obrigatoria")
            return ws

        old_ws = self.hub.register(username, ws)
        if old_ws is not None:
            try:
                await old_ws.close(code=1000, message=b"Nova conexao aberta")
            except Exception:
                pass

        if self.repo.get_room_details("geral") is None:
            self.repo.create_room("geral", "admin", is_private=False)
        if not self.repo.is_room_member("geral", username):
            self.repo.add_room_member("geral", username, "member")

        await self.dispatcher.send_history(username, "geral")
        profile = self.repo.get_profile(username)
        display_name = profile.get("display_name") or username
        await self.hub.send_json(
            username,
            {"type": "system", "content": f"Bem-vindo {display_name}!"},
        )
        if self.repo.is_admin(username):
            await self.hub.send_json(
                username,
                {"type": "system", "content": "👑 Você é admin! Use /admin"},
            )

        await self.dispatcher.send_user_events(username)
        await self.dispatcher.send_user_disciplines(username)
        await self.hub.broadcast_to_room(
            {"type": "system", "content": f"{username} entrou"},
            None,
        )
        await self.dispatcher.send_user_list()
        await self.dispatcher.send_room_list()

        try:
            async for msg in ws:
                if msg.type == WSMsgType.TEXT:
                    try:
                        data = json.loads(msg.data)
                    except json.JSONDecodeError:
                        await self.dispatcher.dispatch(
                            username,
                            {"type": "message", "room": "geral", "content": msg.data},
                        )
                        continue
                    if isinstance(data, dict):
                        await self.dispatcher.dispatch(username, data)
                elif msg.type in (WSMsgType.ERROR, WSMsgType.CLOSE):
                    break
        except Exception as exc:
            logger.error("WebSocket loop error for %s: %s", username, exc)
        finally:
            if self.hub.unregister_if_same(username, ws):
                await self.hub.broadcast_to_room(
                    {"type": "system", "content": f"{username} saiu"},
                    None,
                )
                await self.dispatcher.send_user_list()

        return ws


def create_app(
    config: DeepCordConfig | None = None,
    repo: DeepCordRepository | None = None,
) -> tuple[web.Application, DeepCordApp]:
    """Build and wire a configured ``DeepCordApp`` instance."""
    cfg = config if config is not None else DeepCordConfig.from_env()
    repository = repo if repo is not None else create_repository(cfg)
    dc = DeepCordApp(config=cfg, repo=repository)
    return dc.app, dc
