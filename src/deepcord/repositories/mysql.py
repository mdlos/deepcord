from __future__ import annotations

from typing import Any

from deepcord.config import DeepCordConfig


def _coerce_mysql_msg_id(msg_id: str | int) -> int | str:
    if isinstance(msg_id, int):
        return msg_id
    try:
        return int(msg_id)
    except (TypeError, ValueError):
        return msg_id


class MySQLRepository:
    """Adapter delegating DeepCordRepository calls to the MySQL Database class."""

    def __init__(
        self,
        config: DeepCordConfig | None = None,
        db: Any | None = None,
        *,
        auto_connect: bool = True,
    ) -> None:
        if db is not None:
            self.db = db
        else:
            from database import Database

            if config is not None:
                self.db = Database(
                    host=config.db_host,
                    port=config.db_port,
                    user=config.db_user,
                    password=config.db_password,
                    database=config.db_name,
                )
            else:
                self.db = Database()

            if auto_connect and not self.db.connect():
                raise RuntimeError(
                    f"Falha ao conectar ao MySQL em {self.db.host}:{self.db.port}/{self.db.database}"
                )

    # ------------------------------------------------------------------
    # Users & authentication
    # ------------------------------------------------------------------
    def user_exists(self, username: str) -> bool:
        return bool(self.db.user_exists(username))

    def is_admin(self, username: str) -> bool:
        return bool(self.db.is_admin(username))

    def authenticate_user(self, username: str, password: str) -> bool:
        return bool(self.db.authenticate_user(username, password))

    def authenticate_user_ex(self, username: str, password: str) -> tuple[bool, bool]:
        ok, admin = self.db.authenticate_user_ex(username, password)
        return (bool(ok), bool(admin))

    def register_user(
        self,
        username: str,
        password: str,
        email: str = "",
        full_name: str = "",
        is_admin: bool = False,
    ) -> bool:
        return bool(self.db.register_user(username, password, email, full_name, is_admin))

    def ensure_user_exists(
        self,
        username: str,
        email: str = "",
        full_name: str = "",
        is_admin: bool = False,
    ) -> bool:
        return bool(self.db.ensure_user_exists(username, email, full_name, is_admin))

    def update_password_by_username(self, username: str, new_password: str) -> bool:
        return bool(self.db.update_password_by_username(username, new_password))

    def delete_user(self, username: str) -> bool:
        return bool(self.db.delete_user(username))

    def get_all_users(self, exclude: list[str] | None = None) -> list[dict[str, Any]]:
        return list(self.db.get_all_users(exclude))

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
        return bool(self.db.create_room(name, creator, is_private, password, description))

    def get_room_details(self, room_name: str) -> dict[str, Any] | None:
        return self.db.get_room_details(room_name)

    def get_all_rooms(self) -> list[dict[str, Any]]:
        return list(self.db.get_all_rooms())

    def get_room_members(self, room_name: str) -> list[str]:
        return list(self.db.get_room_members(room_name))

    def is_room_member(self, room_name: str, username: str) -> bool:
        return bool(self.db.is_room_member(room_name, username))

    def get_room_owner(self, room_name: str) -> str | None:
        owner = self.db.get_room_owner(room_name)
        return owner or None

    def add_room_member(self, room_name: str, username: str, role: str = "member") -> bool:
        return bool(self.db.add_room_member(room_name, username, role))

    def remove_room_member(self, room_name: str, username: str) -> bool:
        return bool(self.db.remove_room_member(room_name, username))

    def verify_room_password(self, room_name: str, password: str) -> bool:
        return bool(self.db.verify_room_password(room_name, password))

    def delete_room(self, room_name: str) -> bool:
        if room_name == "geral":
            return False
        return bool(self.db.delete_room(room_name))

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
        return self.db.save_message(
            from_user,
            to_user or "",
            room_name or "",
            message,
            file_path or "",
            file_name or "",
            file_size,
            mime_type or "text/plain",
            message_type,
        )

    def get_room_messages(self, room_name: str, limit: int = 100) -> list[dict[str, Any]]:
        return list(self.db.get_room_messages(room_name, limit))

    def get_room_message_counts(self) -> dict[str, int]:
        return dict(self.db.get_room_message_counts())

    def get_private_messages(
        self,
        user_a: str,
        user_b: str,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        return list(self.db.get_private_messages(user_a, user_b, limit))

    def get_message_by_id(self, msg_id: str | int) -> dict[str, Any] | None:
        return self.db.get_message_by_id(_coerce_mysql_msg_id(msg_id))

    def delete_message_by_id(self, msg_id: str | int) -> bool:
        return bool(self.db.delete_message_by_id(_coerce_mysql_msg_id(msg_id)))

    def clear_room_messages(self, room_name: str, hours: int = 0) -> int:
        return int(self.db.clear_room_messages(room_name, hours))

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
        return bool(
            self.db.add_event(
                username,
                event_id,
                title,
                event_date,
                event_time,
                discipline,
                description,
                reminder,
            )
        )

    def get_events(self, username: str) -> list[dict[str, Any]]:
        return list(self.db.get_events(username))

    def toggle_event(self, username: str, event_id: str) -> bool:
        return bool(self.db.toggle_event(username, event_id))

    def delete_event(self, username: str, event_id: str) -> bool:
        return bool(self.db.delete_event(username, event_id))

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
        return bool(
            self.db.add_discipline(username, disc_id, name, professor, color, schedule)
        )

    def get_disciplines(self, username: str) -> list[dict[str, Any]]:
        return list(self.db.get_disciplines(username))

    def delete_discipline(self, username: str, disc_id: str) -> bool:
        return bool(self.db.delete_discipline(username, disc_id))

    # ------------------------------------------------------------------
    # Profiles
    # ------------------------------------------------------------------
    def update_profile(
        self,
        username: str,
        display_name: str | None = None,
        photo_base64: str | None = None,
    ) -> bool:
        return bool(self.db.update_profile(username, display_name, photo_base64))

    def get_profile(self, username: str) -> dict[str, Any]:
        return dict(self.db.get_profile(username))
