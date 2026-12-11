from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import datetime
import logging
from typing import Any
import uuid

from deepcord.config import DeepCordConfig
from deepcord.repositories.base import DeepCordRepository
from deepcord.services.files import safe_resolve_under, save_base64_upload
from deepcord.services.sessions import SessionManager
from deepcord.ws.hub import WebSocketHub

logger = logging.getLogger(__name__)

_MAX_PROFILE_PHOTO_BYTES = 500 * 1024

_LOOSE_MESSAGE_TYPES: frozenset[str] = frozenset(
    {
        "create_room",
        "join_room",
        "get_rooms",
        "get_users",
        "create_private_room",
        "join_private_room",
        "add_event",
        "delete_event",
        "toggle_event",
        "get_events",
        "add_discipline",
        "delete_discipline",
        "get_disciplines",
        "update_profile",
        "change_password",
        "private",
        "get_private_history",
        "logout",
    }
)

WsHandler = Callable[[str, dict[str, Any]], Awaitable[None]]


class WebSocketDispatcher:
    """Dispatch-table router for authenticated WebSocket messages."""

    def __init__(
        self,
        repo: DeepCordRepository,
        hub: WebSocketHub,
        sessions: SessionManager,
        config: DeepCordConfig,
    ) -> None:
        self.repo = repo
        self.hub = hub
        self.sessions = sessions
        self.config = config
        self.ai_username = "🤖 IA DeepCord"
        self.orchestrator_username = "🧠 Orquestrador"
        self.ollama_available = False

        self._handlers: dict[str, WsHandler] = {
            "message": self._handle_message,
            "file": self._handle_file,
            "private": self._handle_private,
            "get_private_history": self._handle_get_private_history,
            "get_history": self._handle_get_history,
            "get_rooms": self._handle_get_rooms,
            "get_users": self._handle_get_users,
            "create_room": self._handle_create_room,
            "join_room": self._handle_join_room,
            "create_private_room": self._handle_create_private_room,
            "join_private_room": self._handle_join_private_room,
            "add_room_member": self._handle_add_room_member,
            "kick_member": self._handle_kick_member,
            "delete_room": self._handle_delete_room,
            "clear_room": self._handle_clear_room,
            "delete": self._handle_delete_message,
            "typing": self._handle_typing,
            "add_event": self._handle_add_event,
            "toggle_event": self._handle_toggle_event,
            "delete_event": self._handle_delete_event,
            "get_events": self._handle_get_events,
            "add_discipline": self._handle_add_discipline,
            "delete_discipline": self._handle_delete_discipline,
            "get_disciplines": self._handle_get_disciplines,
            "update_profile": self._handle_update_profile,
            "change_password": self._handle_change_password,
            "logout": self._handle_logout,
        }

    async def dispatch(self, username: str, data: dict[str, Any]) -> None:
        """Validate room membership for scoped types and invoke the mapped handler."""
        msg_type = str(data.get("type", ""))
        handler = self._handlers.get(msg_type)
        if handler is None:
            return

        if msg_type not in _LOOSE_MESSAGE_TYPES:
            room = str(data.get("room") or "geral")
            if self.repo.get_room_details(room) is None:
                await self.hub.send_error(username, "Sala não existe")
                return
            if not self.repo.is_room_member(room, username):
                await self.hub.send_error(username, "Você não é membro desta sala")
                return

        await handler(username, data)

    # ------------------------------------------------------------------
    # Shared broadcast/sync helpers
    # ------------------------------------------------------------------
    async def send_history(self, username: str, room: str) -> None:
        messages = self.repo.get_room_messages(room, limit=50)
        owner = self.repo.get_room_owner(room) or ""
        await self.hub.send_json(
            username,
            {
                "type": "history",
                "room": room,
                "messages": messages,
                "owner": owner,
                "ai_username": self.ai_username,
            },
        )

    async def send_room_list(self) -> None:
        rooms = self.repo.get_all_rooms()
        prepared: list[tuple[dict[str, Any], set[str]]] = []
        for r in rooms:
            rname = r["name"]
            members = self.repo.get_room_members(rname)
            entry = {
                "name": rname,
                "owner": r.get("owner") or r.get("created_by") or "",
                "members": members,
                "member_count": len(members),
                "is_private": bool(r.get("is_private", False)),
            }
            prepared.append((entry, set(members)))

        for uname in list(self.hub.clients.keys()):
            is_adm = self.repo.is_admin(uname)
            visible = [
                entry
                for entry, member_set in prepared
                if not entry["is_private"] or uname in member_set or is_adm
            ]
            await self.hub.send_json(uname, {"type": "room_list", "rooms": visible})

    async def send_user_list(self) -> None:
        users = list(self.hub.clients.keys())
        display_names: dict[str, str] = {}
        profile_photos: dict[str, str] = {}
        for uname in users:
            prof = self.repo.get_profile(uname)
            display_names[uname] = str(prof.get("display_name") or uname)
            photo = prof.get("photo_base64") or ""
            if photo:
                profile_photos[uname] = str(photo)
        await self.hub.broadcast_to_room(
            {
                "type": "user_list",
                "users": users,
                "display_names": display_names,
                "profile_photos": profile_photos,
                "ai_user": self.ai_username if self.ollama_available else None,
            },
            None,
        )

    async def send_user_events(self, username: str) -> None:
        await self.hub.send_json(
            username,
            {"type": "user_events", "events": self.repo.get_events(username)},
        )

    async def send_user_disciplines(self, username: str) -> None:
        await self.hub.send_json(
            username,
            {"type": "user_disciplines", "disciplines": self.repo.get_disciplines(username)},
        )

    # ------------------------------------------------------------------
    # Message & File handlers
    # ------------------------------------------------------------------
    async def _handle_message(self, username: str, data: dict[str, Any]) -> None:
        content = str(data.get("content", ""))
        room = str(data.get("room") or "geral")
        if not content:
            return
        msg_id = self.repo.save_message(username, None, room, content)
        msg = {
            "id": str(msg_id) if msg_id is not None else uuid.uuid4().hex[:12],
            "type": "message",
            "from": username,
            "content": content,
            "timestamp": datetime.now().strftime("%H:%M:%S"),
            "room": room,
        }
        await self.hub.broadcast_to_room(msg, self.repo.get_room_members(room))

    async def _handle_file(self, username: str, data: dict[str, Any]) -> None:
        filename = str(data.get("file_name", ""))
        file_data = str(data.get("data", ""))
        room = str(data.get("room") or "geral")
        if not filename or not file_data:
            return
        try:
            unique_name, safe_display, size, mtype = save_base64_upload(
                self.config.uploads_dir,
                filename,
                file_data,
            )
        except ValueError as exc:
            await self.hub.send_error(username, str(exc))
            return

        web_path = f"/uploads/{unique_name}"
        msg_id = self.repo.save_message(
            username,
            None,
            room,
            safe_display,
            file_path=web_path,
            file_name=safe_display,
            file_size=size,
            mime_type="application/octet-stream",
            message_type=mtype,
        )
        if not msg_id:
            await self.hub.send_error(username, "Erro ao salvar arquivo")
            return

        msg = {
            "id": str(msg_id),
            "type": "file",
            "from": username,
            "file_name": safe_display,
            "file_path": web_path,
            "file_size": size,
            "timestamp": datetime.now().strftime("%H:%M:%S"),
            "room": room,
        }
        await self.hub.broadcast_to_room(msg, self.repo.get_room_members(room))

    async def _handle_private(self, username: str, data: dict[str, Any]) -> None:
        to_user = str(data.get("to", "")).strip()
        content = str(data.get("content", ""))
        if not to_user or not content:
            return
        msg_id = self.repo.save_message(username, to_user, None, content)
        msg = {
            "id": str(msg_id) if msg_id is not None else uuid.uuid4().hex[:12],
            "type": "private",
            "from": username,
            "to": to_user,
            "content": content,
            "timestamp": datetime.now().strftime("%H:%M:%S"),
        }
        await self.hub.send_json(to_user, msg)
        await self.hub.send_json(username, {**msg, "sent": True})

    async def _handle_get_private_history(self, username: str, data: dict[str, Any]) -> None:
        other = str(data.get("other", "")).strip()
        if not other:
            return
        messages = self.repo.get_private_messages(username, other, limit=100)
        await self.hub.send_json(
            username,
            {"type": "private_history", "with": other, "messages": messages},
        )

    async def _handle_get_history(self, username: str, data: dict[str, Any]) -> None:
        room = str(data.get("room") or "geral")
        await self.send_history(username, room)

    async def _handle_get_rooms(self, username: str, data: dict[str, Any]) -> None:
        await self.send_room_list()

    async def _handle_get_users(self, username: str, data: dict[str, Any]) -> None:
        await self.send_user_list()

    # ------------------------------------------------------------------
    # Room handlers
    # ------------------------------------------------------------------
    async def _handle_create_room(self, username: str, data: dict[str, Any]) -> None:
        room_name = str(data.get("name", "")).strip()
        if not room_name or self.repo.get_room_details(room_name) is not None:
            await self.hub.send_error(username, "Sala já existe ou nome inválido")
            return
        self.repo.create_room(room_name, username, is_private=False)
        await self.hub.broadcast_to_room(
            {"type": "system", "content": f'🏠 Sala "{room_name}" criada por {username}'},
            None,
        )
        await self.send_room_list()

    async def _handle_join_room(self, username: str, data: dict[str, Any]) -> None:
        room_name = str(data.get("room", "")).strip()
        room_data = self.repo.get_room_details(room_name)
        if room_data is None:
            await self.hub.send_error(username, "Sala não existe")
            return
        is_member = self.repo.is_room_member(room_name, username)
        if room_data.get("is_private") and not is_member:
            await self.hub.send_error(username, "Sala privada — use a senha")
            return
        if not is_member:
            self.repo.add_room_member(room_name, username, "member")
            await self.hub.broadcast_to_room(
                {"type": "system", "content": f"{username} entrou na sala"},
                self.repo.get_room_members(room_name),
            )
            await self.send_room_list()
        await self.send_history(username, room_name)

    async def _handle_create_private_room(self, username: str, data: dict[str, Any]) -> None:
        room_name = str(data.get("name", "")).strip()
        password = str(data.get("password", "")).strip()
        if not room_name or not password:
            await self.hub.send_error(username, "Nome e senha obrigatórios")
            return
        if len(password) < 4:
            await self.hub.send_error(username, "Senha mín 4 caracteres")
            return
        if self.repo.get_room_details(room_name) is not None:
            await self.hub.send_error(username, "Já existe uma sala com esse nome")
            return
        self.repo.create_room(room_name, username, is_private=True, password=password)
        await self.send_room_list()
        await self.hub.send_json(
            username,
            {"type": "system", "content": f'🔒 Grupo "{room_name}" criado! Compartilhe a senha.'},
        )

    async def _handle_join_private_room(self, username: str, data: dict[str, Any]) -> None:
        room_name = str(data.get("name", "")).strip()
        password = str(data.get("password", "")).strip()
        room_data = self.repo.get_room_details(room_name)
        if room_data is None:
            await self.hub.send_error(username, "Grupo não encontrado")
            return

        is_member = self.repo.is_room_member(room_name, username)
        if not room_data.get("is_private"):
            if not is_member:
                self.repo.add_room_member(room_name, username, "member")
                await self.send_room_list()
            await self.send_history(username, room_name)
            return

        if not self.repo.verify_room_password(room_name, password):
            await self.hub.send_error(username, "❌ Senha incorreta")
            return

        if not is_member:
            self.repo.add_room_member(room_name, username, "member")
            await self.send_room_list()
            await self.hub.broadcast_to_room(
                {"type": "system", "content": f"🔓 {username} entrou no grupo"},
                self.repo.get_room_members(room_name),
            )
        await self.send_history(username, room_name)

    async def _handle_add_room_member(self, username: str, data: dict[str, Any]) -> None:
        room = str(data.get("room") or "geral")
        if self.repo.get_room_owner(room) != username:
            await self.hub.send_error(username, "Apenas o criador pode adicionar")
            return
        target = str(data.get("target", "")).strip()
        if not target or target == username:
            return
        if not self.repo.user_exists(target):
            await self.hub.send_error(username, f'Usuário "{target}" não existe')
            return
        if self.repo.is_room_member(room, target):
            await self.hub.send_error(username, f"{target} já é membro")
            return
        self.repo.add_room_member(room, target, "member")
        await self.send_room_list()
        await self.hub.send_json(
            target,
            {"type": "system", "content": f'✅ Você foi adicionado ao grupo "{room}"'},
        )

    async def _handle_kick_member(self, username: str, data: dict[str, Any]) -> None:
        room = str(data.get("room") or "geral")
        if self.repo.get_room_owner(room) != username:
            await self.hub.send_error(username, "Apenas o criador pode expulsar")
            return
        target = str(data.get("target", "")).strip()
        if not target or target == username or not self.repo.is_room_member(room, target):
            return
        self.repo.remove_room_member(room, target)
        await self.hub.broadcast_to_room(
            {"type": "system", "content": f"🚫 {target} foi expulso"},
            self.repo.get_room_members(room),
        )
        await self.hub.send_json(
            target,
            {"type": "system", "content": f'🚫 Você foi expulso de "{room}"'},
        )
        await self.send_room_list()

    async def _handle_delete_room(self, username: str, data: dict[str, Any]) -> None:
        room = str(data.get("room") or "geral")
        if room == "geral":
            await self.hub.send_error(username, "Não é possível apagar a sala geral")
            return
        if self.repo.get_room_owner(room) != username:
            await self.hub.send_error(username, "Apenas o criador pode apagar")
            return
        members = self.repo.get_room_members(room)
        self.repo.delete_room(room)
        for member in members:
            await self.hub.send_json(
                member,
                {"type": "system", "content": f'🗑️ A sala "{room}" foi removida'},
            )
        await self.send_room_list()

    async def _handle_clear_room(self, username: str, data: dict[str, Any]) -> None:
        room = str(data.get("room") or "geral")
        if self.repo.get_room_owner(room) != username:
            await self.hub.send_error(username, "Apenas o criador pode limpar")
            return
        try:
            hours = int(data.get("clear_older_than", 0) or 0)
        except (ValueError, TypeError):
            hours = 0
        removed = self.repo.clear_room_messages(room, hours=hours)
        await self.hub.broadcast_to_room(
            {"type": "system", "content": f"🧹 {removed} mensagens removidas"},
            self.repo.get_room_members(room),
        )

    async def _handle_delete_message(self, username: str, data: dict[str, Any]) -> None:
        msg_id = data.get("id", "")
        if not msg_id:
            await self.hub.send_error(username, "Mensagem não encontrada")
            return
        info = self.repo.get_message_by_id(msg_id)
        if info is None:
            await self.hub.send_error(username, "Mensagem não encontrada")
            return
        if info.get("from_user") != username:
            await self.hub.send_error(username, "Você só pode apagar suas mensagens")
            return

        file_path = str(info.get("file_path") or "")
        if file_path.startswith("/uploads/"):
            rel = file_path.removeprefix("/uploads/")
            disk_path = safe_resolve_under(self.config.uploads_dir, rel)
            if disk_path is not None:
                try:
                    disk_path.unlink(missing_ok=True)
                except OSError:
                    pass

        self.repo.delete_message_by_id(msg_id)
        target_room = str(info.get("room_name") or data.get("room") or "geral")
        await self.hub.broadcast_to_room(
            {"type": "message_deleted", "id": str(msg_id), "room": target_room},
            self.repo.get_room_members(target_room),
        )

    async def _handle_typing(self, username: str, data: dict[str, Any]) -> None:
        room = str(data.get("room") or "geral")
        await self.hub.broadcast_to_room(
            {
                "type": "typing",
                "from": username,
                "is_typing": bool(data.get("is_typing", False)),
            },
            self.repo.get_room_members(room),
        )

    # ------------------------------------------------------------------
    # Academic agenda & disciplines
    # ------------------------------------------------------------------
    async def _handle_add_event(self, username: str, data: dict[str, Any]) -> None:
        event_id = uuid.uuid4().hex[:8]
        try:
            reminder = int(data.get("reminder", 0) or 0)
        except (ValueError, TypeError):
            reminder = 0
        self.repo.add_event(
            username,
            event_id,
            str(data.get("title", "")),
            str(data.get("date", "")),
            str(data.get("time", "")),
            str(data.get("discipline", "")),
            str(data.get("description", "")),
            reminder,
        )
        await self.send_user_events(username)

    async def _handle_toggle_event(self, username: str, data: dict[str, Any]) -> None:
        self.repo.toggle_event(username, str(data.get("id", "")))
        await self.send_user_events(username)

    async def _handle_delete_event(self, username: str, data: dict[str, Any]) -> None:
        self.repo.delete_event(username, str(data.get("id", "")))
        await self.send_user_events(username)

    async def _handle_get_events(self, username: str, data: dict[str, Any]) -> None:
        await self.send_user_events(username)

    async def _handle_add_discipline(self, username: str, data: dict[str, Any]) -> None:
        disc_id = uuid.uuid4().hex[:8]
        self.repo.add_discipline(
            username,
            disc_id,
            str(data.get("name", "")),
            str(data.get("professor", "")),
            str(data.get("color", "#4facfe") or "#4facfe"),
            str(data.get("schedule", "")),
        )
        await self.send_user_disciplines(username)

    async def _handle_delete_discipline(self, username: str, data: dict[str, Any]) -> None:
        self.repo.delete_discipline(username, str(data.get("id", "")))
        await self.send_user_disciplines(username)

    async def _handle_get_disciplines(self, username: str, data: dict[str, Any]) -> None:
        await self.send_user_disciplines(username)

    # ------------------------------------------------------------------
    # Profile & Account
    # ------------------------------------------------------------------
    async def _handle_update_profile(self, username: str, data: dict[str, Any]) -> None:
        raw_name = data.get("display_name")
        display_name = str(raw_name).strip() if raw_name is not None else None
        if display_name == "":
            display_name = None

        photo_raw = data.get("photo_base64")
        photo_base64: str | None = None
        if photo_raw is not None:
            if not isinstance(photo_raw, str):
                await self.hub.send_error(username, "Foto de perfil inválida")
                return
            if photo_raw:
                if (
                    not photo_raw.startswith("data:image/")
                    or len(photo_raw.encode("utf-8")) > _MAX_PROFILE_PHOTO_BYTES
                ):
                    await self.hub.send_error(username, "Foto de perfil inválida ou muito grande")
                    return
                photo_base64 = photo_raw
            else:
                photo_base64 = ""

        if display_name is None and photo_base64 is None:
            return

        self.repo.update_profile(
            username,
            display_name=display_name,
            photo_base64=photo_base64,
        )
        await self.send_user_list()

    async def _handle_change_password(self, username: str, data: dict[str, Any]) -> None:
        current_pwd = str(data.get("current_password", ""))
        new_pwd = str(data.get("new_password", ""))
        if not current_pwd or not self.repo.authenticate_user(username, current_pwd):
            await self.hub.send_error(username, "Senha atual incorreta")
            return
        if len(new_pwd) < 6:
            await self.hub.send_error(username, "Senha muito curta")
            return
        self.repo.update_password_by_username(username, new_pwd)
        await self.hub.send_json(
            username,
            {"type": "system", "content": "🔐 Senha alterada com sucesso"},
        )

    async def _handle_logout(self, username: str, data: dict[str, Any]) -> None:
        self.sessions.revoke_user(username)
        ws = self.hub.clients.get(username)
        if ws is not None:
            try:
                await ws.close(code=1000, message=b"Logout")
            except Exception:
                pass
