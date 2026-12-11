from __future__ import annotations

from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import tempfile
import threading
from typing import Any
import uuid

from deepcord.security import generate_secure_token, hash_password, verify_password

_FILE_MESSAGE_TYPES = frozenset({"file", "image", "video", "audio"})


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _dm_key(user_a: str, user_b: str) -> str:
    return json.dumps(sorted([user_a, user_b]))


class JSONRepository:
    """Thread-safe, atomically-persisted JSON implementation of DeepCordRepository."""

    def __init__(self, data_file: str | Path) -> None:
        self.data_file = Path(data_file)
        self._lock = threading.RLock()

        self._users: dict[str, dict[str, Any]] = {}
        self._rooms: dict[str, dict[str, Any]] = {}
        self._room_messages: dict[str, list[dict[str, Any]]] = {}
        self._message_ids: dict[str, dict[str, Any]] = {}
        self._file_messages: dict[str, dict[str, Any]] = {}
        self._user_events: dict[str, list[dict[str, Any]]] = {}
        self._user_disciplines: dict[str, list[dict[str, Any]]] = {}
        self._display_names: dict[str, str] = {}
        self._profile_photos: dict[str, str] = {}
        self._private_messages: dict[str, list[dict[str, Any]]] = {}

        self._load_or_initialize()

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def _load_or_initialize(self) -> None:
        with self._lock:
            if self.data_file.exists():
                raw = json.loads(self.data_file.read_text(encoding="utf-8"))
                self._users = dict(raw.get("users", {}))
                self._rooms = {}
                for room_name, rdata in raw.get("rooms", {}).items():
                    room_copy = dict(rdata)
                    room_copy["members"] = set(rdata.get("members", []))
                    self._rooms[room_name] = room_copy
                self._room_messages = {
                    k: list(v) for k, v in raw.get("room_messages", {}).items()
                }
                self._message_ids = dict(raw.get("message_ids", {}))
                self._file_messages = dict(raw.get("file_messages", {}))
                self._user_events = {
                    k: list(v) for k, v in raw.get("user_events", {}).items()
                }
                self._user_disciplines = {
                    k: list(v) for k, v in raw.get("user_disciplines", {}).items()
                }
                self._display_names = dict(raw.get("display_names", {}))
                self._profile_photos = dict(raw.get("profile_photos", {}))
                self._private_messages = {
                    k: list(v) for k, v in raw.get("private_messages", {}).items()
                }
                if "geral" not in self._rooms:
                    self._seed_default_room()
                    self._save()
                return

            self._seed_defaults()
            self._save()

    def _seed_default_room(self) -> None:
        self._rooms["geral"] = {
            "owner": "admin",
            "created_at": _now_iso(),
            "password": None,
            "is_private": False,
            "description": "Sala geral de conversas",
            "members": set(self._users.keys()) or {"admin", "demo"},
        }
        self._room_messages.setdefault("geral", [])

    def _seed_defaults(self) -> None:
        now = _now_iso()
        self._users = {
            "admin": {
                "password": hash_password("admin123"),
                "is_admin": True,
                "email": "admin@chat.com",
                "full_name": "Administrador",
                "created_at": now,
            },
            "demo": {
                "password": hash_password("demo123"),
                "is_admin": False,
                "email": "demo@chat.com",
                "full_name": "Usuário Demo",
                "created_at": now,
            },
        }
        self._seed_default_room()

    def _serialize(self) -> dict[str, Any]:
        serialized_rooms: dict[str, dict[str, Any]] = {}
        for room_name, rdata in self._rooms.items():
            room_copy = dict(rdata)
            room_copy["members"] = sorted(rdata.get("members", set()))
            serialized_rooms[room_name] = room_copy
        return {
            "users": self._users,
            "rooms": serialized_rooms,
            "room_messages": self._room_messages,
            "message_ids": self._message_ids,
            "file_messages": self._file_messages,
            "user_events": self._user_events,
            "user_disciplines": self._user_disciplines,
            "display_names": self._display_names,
            "profile_photos": self._profile_photos,
            "private_messages": self._private_messages,
        }

    def _save(self) -> None:
        with self._lock:
            self.data_file.parent.mkdir(parents=True, exist_ok=True)
            payload = self._serialize()
            fd, tmp_name = tempfile.mkstemp(
                dir=str(self.data_file.parent),
                prefix=f".{self.data_file.name}.",
                suffix=".tmp",
            )
            tmp_path = Path(tmp_name)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    json.dump(payload, handle, ensure_ascii=False, indent=2)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(tmp_path, self.data_file)
            except Exception:
                try:
                    if tmp_path.exists():
                        tmp_path.unlink()
                except OSError:
                    pass
                raise

    # ------------------------------------------------------------------
    # Users & authentication
    # ------------------------------------------------------------------
    def user_exists(self, username: str) -> bool:
        with self._lock:
            return username in self._users

    def is_admin(self, username: str) -> bool:
        with self._lock:
            return bool(self._users.get(username, {}).get("is_admin", False))

    def authenticate_user_ex(self, username: str, password: str) -> tuple[bool, bool]:
        with self._lock:
            user = self._users.get(username)
            if not user:
                return (False, False)
            stored = user.get("password", "")
            ok, needs_rehash = verify_password(password, stored)
            if not ok:
                return (False, False)
            if needs_rehash:
                user["password"] = hash_password(password)
                self._save()
            return (True, bool(user.get("is_admin", False)))

    def authenticate_user(self, username: str, password: str) -> bool:
        ok, _ = self.authenticate_user_ex(username, password)
        return ok

    def register_user(
        self,
        username: str,
        password: str,
        email: str = "",
        full_name: str = "",
        is_admin: bool = False,
    ) -> bool:
        with self._lock:
            if not username:
                return False
            lowered = username.lower()
            if any(existing.lower() == lowered for existing in self._users):
                return False

            self._users[username] = {
                "password": hash_password(password),
                "is_admin": bool(is_admin),
                "email": email,
                "full_name": full_name,
                "created_at": _now_iso(),
            }
            if "geral" in self._rooms:
                self._rooms["geral"]["members"].add(username)
            self._save()
            return True

    def ensure_user_exists(
        self,
        username: str,
        email: str = "",
        full_name: str = "",
        is_admin: bool = False,
    ) -> bool:
        with self._lock:
            if not username:
                return False
            if username in self._users:
                return True
            lowered = username.lower()
            if any(existing.lower() == lowered for existing in self._users):
                return False
            self._users[username] = {
                "password": hash_password(generate_secure_token(32)),
                "is_admin": bool(is_admin),
                "email": email,
                "full_name": full_name,
                "created_at": _now_iso(),
            }
            if "geral" in self._rooms:
                self._rooms["geral"]["members"].add(username)
            self._save()
            return True

    def update_password_by_username(self, username: str, new_password: str) -> bool:
        with self._lock:
            user = self._users.get(username)
            if not user:
                return False
            user["password"] = hash_password(new_password)
            self._save()
            return True

    def delete_user(self, username: str) -> bool:
        with self._lock:
            if username not in self._users:
                return False
            del self._users[username]
            self._user_events.pop(username, None)
            self._user_disciplines.pop(username, None)
            self._display_names.pop(username, None)
            self._profile_photos.pop(username, None)
            for room in self._rooms.values():
                room["members"].discard(username)
            self._save()
            return True

    def get_all_users(self, exclude: list[str] | None = None) -> list[dict[str, Any]]:
        with self._lock:
            excluded = set(exclude or ())
            result: list[dict[str, Any]] = []
            for uname, info in self._users.items():
                if uname in excluded:
                    continue
                result.append(
                    {
                        "username": uname,
                        "email": info.get("email", "") or "",
                        "full_name": info.get("full_name", "") or "",
                        "is_online": bool(info.get("is_online", False)),
                        "is_admin": bool(info.get("is_admin", False)),
                        "created_at": str(info.get("created_at", "")),
                    }
                )
            return result

    # ------------------------------------------------------------------
    # Rooms
    # ------------------------------------------------------------------
    def create_room(
        self,
        name: str,
        creator: str,
        is_private: bool = False,
        password: str = "",
        description: str = "",
    ) -> bool:
        with self._lock:
            if not name or name in self._rooms:
                return False
            password_hash = hash_password(password) if (is_private and password) else None
            self._rooms[name] = {
                "owner": creator,
                "created_at": _now_iso(),
                "is_private": bool(is_private),
                "password": password_hash,
                "description": description or "",
                "members": {creator} if creator else set(),
            }
            self._room_messages.setdefault(name, [])
            self._save()
            return True

    def get_room_details(self, room_name: str) -> dict[str, Any] | None:
        with self._lock:
            room = self._rooms.get(room_name)
            if not room:
                return None
            members = sorted(room["members"])
            return {
                "name": room_name,
                "owner": room.get("owner", ""),
                "created_at": str(room.get("created_at", "")),
                "is_private": bool(room.get("is_private", False)),
                "password": room.get("password"),
                "password_hash": room.get("password"),
                "description": room.get("description", "") or "",
                "members": members,
                "member_count": len(members),
            }

    def get_all_rooms(self) -> list[dict[str, Any]]:
        with self._lock:
            return [
                {
                    "name": name,
                    "owner": room.get("owner", ""),
                    "created_at": str(room.get("created_at", "")),
                    "is_private": bool(room.get("is_private", False)),
                    "description": room.get("description", "") or "",
                    "member_count": len(room["members"]),
                }
                for name, room in self._rooms.items()
            ]

    def get_room_members(self, room_name: str) -> list[str]:
        with self._lock:
            room = self._rooms.get(room_name)
            return sorted(room["members"]) if room else []

    def is_room_member(self, room_name: str, username: str) -> bool:
        with self._lock:
            room = self._rooms.get(room_name)
            return bool(room and username in room["members"])

    def get_room_owner(self, room_name: str) -> str | None:
        with self._lock:
            room = self._rooms.get(room_name)
            return room.get("owner") if room else None

    def add_room_member(self, room_name: str, username: str, role: str = "member") -> bool:
        with self._lock:
            room = self._rooms.get(room_name)
            if not room:
                return False
            room["members"].add(username)
            self._save()
            return True

    def remove_room_member(self, room_name: str, username: str) -> bool:
        with self._lock:
            room = self._rooms.get(room_name)
            if not room or username not in room["members"]:
                return False
            room["members"].discard(username)
            self._save()
            return True

    def verify_room_password(self, room_name: str, password: str) -> bool:
        with self._lock:
            room = self._rooms.get(room_name)
            if not room or not room.get("is_private"):
                return False
            stored = room.get("password") or ""
            if not stored:
                return False
            ok, needs_rehash = verify_password(password, stored)
            if ok and needs_rehash:
                room["password"] = hash_password(password)
                self._save()
            return ok

    def delete_room(self, room_name: str) -> bool:
        with self._lock:
            if room_name == "geral" or room_name not in self._rooms:
                return False
            del self._rooms[room_name]
            removed_msgs = self._room_messages.pop(room_name, [])
            for msg in removed_msgs:
                mid = str(msg.get("id", ""))
                self._message_ids.pop(mid, None)
                self._file_messages.pop(mid, None)
            self._save()
            return True

    # ------------------------------------------------------------------
    # Messages
    # ------------------------------------------------------------------
    def save_message(
        self,
        from_user: str,
        to_user: str | None,
        room_name: str | None,
        message: str,
        file_path: str | None = None,
        file_name: str | None = None,
        file_size: int = 0,
        mime_type: str | None = None,
        message_type: str = "text",
    ) -> str | int | None:
        with self._lock:
            now = datetime.now()
            msg_id = uuid.uuid4().hex[:12]
            timestamp = now.strftime("%H:%M:%S")
            created_at = now.isoformat(timespec="seconds")
            is_file = message_type in _FILE_MESSAGE_TYPES or bool(file_path)

            if room_name:
                entry: dict[str, Any] = {
                    "id": msg_id,
                    "type": "file" if is_file else "message",
                    "from": from_user,
                    "content": message or "",
                    "timestamp": timestamp,
                    "created_at": created_at,
                    "room": room_name,
                }
                if is_file:
                    entry["file_path"] = file_path or ""
                    entry["file_name"] = file_name or ""
                    entry["file_size"] = int(file_size or 0)
                    if mime_type:
                        entry["mime_type"] = mime_type

                self._room_messages.setdefault(room_name, []).append(entry)
                self._message_ids[msg_id] = {
                    "id": msg_id,
                    "from_user": from_user,
                    "room_name": room_name,
                    "file_path": file_path or "",
                    "file_name": file_name or "",
                }
                if is_file:
                    self._file_messages[msg_id] = dict(entry)
                self._save()
                return msg_id

            if to_user:
                key = _dm_key(from_user, to_user)
                dm_entry: dict[str, Any] = {
                    "id": msg_id,
                    "type": "private",
                    "from": from_user,
                    "to": to_user,
                    "content": message or "",
                    "timestamp": timestamp,
                    "created_at": created_at,
                }
                if is_file:
                    dm_entry["file_path"] = file_path or ""
                    dm_entry["file_name"] = file_name or ""
                    dm_entry["file_size"] = int(file_size or 0)
                    if mime_type:
                        dm_entry["mime_type"] = mime_type

                self._private_messages.setdefault(key, []).append(dm_entry)
                self._message_ids[msg_id] = {
                    "id": msg_id,
                    "from_user": from_user,
                    "to_user": to_user,
                    "room_name": None,
                    "dm_key": key,
                    "file_path": file_path or "",
                    "file_name": file_name or "",
                }
                self._save()
                return msg_id

            return None

    def get_room_messages(self, room_name: str, limit: int = 100) -> list[dict[str, Any]]:
        if limit <= 0:
            return []
        with self._lock:
            msgs = self._room_messages.get(room_name, [])
            return [dict(m) for m in msgs[-limit:]]

    def get_room_message_counts(self) -> dict[str, int]:
        with self._lock:
            return {room: len(msgs) for room, msgs in self._room_messages.items()}

    def get_private_messages(
        self,
        user_a: str,
        user_b: str,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        if limit <= 0:
            return []
        with self._lock:
            key = _dm_key(user_a, user_b)
            msgs = self._private_messages.get(key, [])
            return [dict(m) for m in msgs[-limit:]]

    def get_message_by_id(self, msg_id: str | int) -> dict[str, Any] | None:
        with self._lock:
            meta = self._message_ids.get(str(msg_id))
            return dict(meta) if meta is not None else None

    def delete_message_by_id(self, msg_id: str | int) -> bool:
        with self._lock:
            key = str(msg_id)
            meta = self._message_ids.pop(key, None)
            if meta is None:
                return False
            self._file_messages.pop(key, None)
            room_name = meta.get("room_name")
            dm_key = meta.get("dm_key")
            if room_name and room_name in self._room_messages:
                self._room_messages[room_name] = [
                    m for m in self._room_messages[room_name] if str(m.get("id")) != key
                ]
            elif dm_key and dm_key in self._private_messages:
                self._private_messages[dm_key] = [
                    m for m in self._private_messages[dm_key] if str(m.get("id")) != key
                ]
            self._save()
            return True

    def clear_room_messages(self, room_name: str, hours: int = 0) -> int:
        with self._lock:
            msgs = self._room_messages.get(room_name)
            if not msgs:
                return 0
            if hours > 0:
                cutoff = datetime.now() - timedelta(hours=hours)
                kept: list[dict[str, Any]] = []
                removed = 0
                for msg in msgs:
                    created_raw = msg.get("created_at")
                    keep = False
                    if isinstance(created_raw, str) and created_raw:
                        try:
                            keep = datetime.fromisoformat(created_raw) >= cutoff
                        except ValueError:
                            keep = False
                    if keep:
                        kept.append(msg)
                    else:
                        removed += 1
                        mid = str(msg.get("id", ""))
                        self._message_ids.pop(mid, None)
                        self._file_messages.pop(mid, None)
                self._room_messages[room_name] = kept
                if removed:
                    self._save()
                return removed

            removed = len(msgs)
            for msg in msgs:
                mid = str(msg.get("id", ""))
                self._message_ids.pop(mid, None)
                self._file_messages.pop(mid, None)
            self._room_messages[room_name] = []
            self._save()
            return removed

    # ------------------------------------------------------------------
    # Academic agenda (events)
    # ------------------------------------------------------------------
    def add_event(
        self,
        username: str,
        event_id: str,
        title: str,
        event_date: str,
        event_time: str,
        discipline: str,
        description: str,
        reminder: int,
    ) -> bool:
        with self._lock:
            events = self._user_events.setdefault(username, [])
            if any(ev.get("id") == event_id for ev in events):
                return False
            events.append(
                {
                    "id": event_id,
                    "title": title,
                    "date": event_date or "",
                    "time": event_time or "",
                    "discipline": discipline or "",
                    "description": description or "",
                    "reminder": int(reminder or 0),
                    "done": False,
                    "created_at": _now_iso(),
                }
            )
            self._save()
            return True

    def get_events(self, username: str) -> list[dict[str, Any]]:
        with self._lock:
            events = self._user_events.get(username, [])
            ordered = sorted(
                events,
                key=lambda ev: (str(ev.get("date", "")), str(ev.get("time", ""))),
            )
            return [dict(ev) for ev in ordered]

    def toggle_event(self, username: str, event_id: str) -> bool:
        with self._lock:
            for ev in self._user_events.get(username, []):
                if ev.get("id") == event_id:
                    ev["done"] = not bool(ev.get("done", False))
                    self._save()
                    return True
            return False

    def delete_event(self, username: str, event_id: str) -> bool:
        with self._lock:
            events = self._user_events.get(username, [])
            filtered = [ev for ev in events if ev.get("id") != event_id]
            if len(filtered) == len(events):
                return False
            self._user_events[username] = filtered
            self._save()
            return True

    # ------------------------------------------------------------------
    # Disciplines
    # ------------------------------------------------------------------
    def add_discipline(
        self,
        username: str,
        disc_id: str,
        name: str,
        professor: str,
        color: str,
        schedule: str,
    ) -> bool:
        with self._lock:
            discs = self._user_disciplines.setdefault(username, [])
            if any(d.get("id") == disc_id for d in discs):
                return False
            discs.append(
                {
                    "id": disc_id,
                    "name": name,
                    "professor": professor or "",
                    "color": color or "#4facfe",
                    "schedule": schedule or "",
                    "created_at": _now_iso(),
                }
            )
            self._save()
            return True

    def get_disciplines(self, username: str) -> list[dict[str, Any]]:
        with self._lock:
            discs = self._user_disciplines.get(username, [])
            ordered = sorted(discs, key=lambda d: str(d.get("name", "")).lower())
            return [dict(d) for d in ordered]

    def delete_discipline(self, username: str, disc_id: str) -> bool:
        with self._lock:
            discs = self._user_disciplines.get(username, [])
            filtered = [d for d in discs if d.get("id") != disc_id]
            if len(filtered) == len(discs):
                return False
            self._user_disciplines[username] = filtered
            self._save()
            return True

    # ------------------------------------------------------------------
    # Profiles
    # ------------------------------------------------------------------
    def update_profile(
        self,
        username: str,
        display_name: str | None = None,
        photo_base64: str | None = None,
    ) -> bool:
        with self._lock:
            if display_name is not None:
                self._display_names[username] = display_name
            if photo_base64 is not None:
                self._profile_photos[username] = photo_base64
            self._save()
            return True

    def get_profile(self, username: str) -> dict[str, Any]:
        with self._lock:
            return {
                "display_name": self._display_names.get(username) or username,
                "photo_base64": self._profile_photos.get(username, ""),
            }
