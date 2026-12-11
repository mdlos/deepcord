from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class UserRecord:
    username: str
    email: str = ""
    full_name: str = ""
    is_admin: bool = False
    is_online: bool = False
    created_at: str = ""


@dataclass
class RoomRecord:
    name: str
    owner: str
    is_private: bool = False
    description: str = ""
    created_at: str = ""
    members: list[str] = field(default_factory=list)
    member_count: int = 0


@dataclass
class MessageRecord:
    id: str
    from_user: str
    content: str
    timestamp: str = ""
    room: str | None = None
    to_user: str | None = None
    message_type: str = "text"
    file_path: str = ""
    file_name: str = ""
    file_size: int = 0
    mime_type: str = ""


@dataclass
class EventRecord:
    id: str
    title: str
    date: str = ""
    time: str = ""
    discipline: str = ""
    description: str = ""
    reminder: int = 0
    done: bool = False
    created_at: str = ""


@dataclass
class DisciplineRecord:
    id: str
    name: str
    professor: str = ""
    color: str = "#4facfe"
    schedule: str = ""
    created_at: str = ""


@dataclass
class ProfileRecord:
    username: str
    display_name: str = ""
    photo_base64: str = ""
