from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class DeepCordRepository(Protocol):
    """Unified persistence contract implemented by JSON and MySQL repositories."""

    # --- Users & authentication ---
    def user_exists(self, username: str) -> bool: ...

    def is_admin(self, username: str) -> bool: ...

    def authenticate_user(self, username: str, password: str) -> bool: ...

    def authenticate_user_ex(self, username: str, password: str) -> tuple[bool, bool]: ...

    def register_user(
        self,
        username: str,
        password: str,
        email: str = "",
        full_name: str = "",
        is_admin: bool = False,
    ) -> bool: ...

    def ensure_user_exists(
        self,
        username: str,
        email: str = "",
        full_name: str = "",
        is_admin: bool = False,
    ) -> bool: ...

    def update_password_by_username(self, username: str, new_password: str) -> bool: ...

    def delete_user(self, username: str) -> bool: ...

    def get_all_users(self, exclude: list[str] | None = None) -> list[dict[str, Any]]: ...

    # --- Rooms ---
    def create_room(
        self,
        name: str,
        creator: str,
        is_private: bool = False,
        password: str = "",
        description: str = "",
    ) -> bool: ...

    def get_room_details(self, room_name: str) -> dict[str, Any] | None: ...

    def get_all_rooms(self) -> list[dict[str, Any]]: ...

    def get_room_members(self, room_name: str) -> list[str]: ...

    def is_room_member(self, room_name: str, username: str) -> bool: ...

    def get_room_owner(self, room_name: str) -> str | None: ...

    def add_room_member(self, room_name: str, username: str, role: str = "member") -> bool: ...

    def remove_room_member(self, room_name: str, username: str) -> bool: ...

    def verify_room_password(self, room_name: str, password: str) -> bool: ...

    def delete_room(self, room_name: str) -> bool: ...

    # --- Messages ---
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
    ) -> str | int | None: ...

    def get_room_messages(self, room_name: str, limit: int = 100) -> list[dict[str, Any]]: ...

    def get_room_message_counts(self) -> dict[str, int]: ...

    def get_private_messages(
        self,
        user_a: str,
        user_b: str,
        limit: int = 100,
    ) -> list[dict[str, Any]]: ...

    def get_message_by_id(self, msg_id: str | int) -> dict[str, Any] | None: ...

    def delete_message_by_id(self, msg_id: str | int) -> bool: ...

    def clear_room_messages(self, room_name: str, hours: int = 0) -> int: ...

    # --- Academic agenda (events) ---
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
    ) -> bool: ...

    def get_events(self, username: str) -> list[dict[str, Any]]: ...

    def toggle_event(self, username: str, event_id: str) -> bool: ...

    def delete_event(self, username: str, event_id: str) -> bool: ...

    # --- Disciplines ---
    def add_discipline(
        self,
        username: str,
        disc_id: str,
        name: str,
        professor: str,
        color: str,
        schedule: str,
    ) -> bool: ...

    def get_disciplines(self, username: str) -> list[dict[str, Any]]: ...

    def delete_discipline(self, username: str, disc_id: str) -> bool: ...

    # --- Profiles ---
    def update_profile(
        self,
        username: str,
        display_name: str | None = None,
        photo_base64: str | None = None,
    ) -> bool: ...

    def get_profile(self, username: str) -> dict[str, Any]: ...
