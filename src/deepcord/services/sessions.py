from __future__ import annotations

from collections.abc import Mapping
import secrets
import time
from typing import Any

from deepcord.repositories.base import DeepCordRepository


class SessionManager:
    """In-memory session store with monotonic TTL expiration for users and admins."""

    def __init__(self) -> None:
        self.user_sessions: dict[str, dict[str, Any]] = {}
        self.admin_sessions: dict[str, dict[str, Any]] = {}

    @staticmethod
    def _prune_expired(store: dict[str, dict[str, Any]]) -> None:
        if not store:
            return
        now = time.monotonic()
        expired = [
            token
            for token, entry in list(store.items())
            if isinstance(entry, dict) and entry.get("expires_at", 0) <= now
        ]
        for token in expired:
            store.pop(token, None)

    @staticmethod
    def _lookup(store: dict[str, dict[str, Any]], token: str) -> str | None:
        if not token:
            return None
        entry = store.get(token)
        if isinstance(entry, dict):
            if entry.get("expires_at", 0) <= time.monotonic():
                store.pop(token, None)
                return None
            username = entry.get("username")
            return str(username) if username else None
        if isinstance(entry, str):
            return entry
        return None

    def create_user_session(self, username: str, ttl: int = 86400) -> str:
        self._prune_expired(self.user_sessions)
        token = secrets.token_hex(32)
        self.user_sessions[token] = {
            "username": username,
            "expires_at": time.monotonic() + ttl,
        }
        return token

    def create_admin_session(self, username: str, ttl: int = 3600) -> str:
        self._prune_expired(self.admin_sessions)
        token = secrets.token_hex(32)
        self.admin_sessions[token] = {
            "username": username,
            "expires_at": time.monotonic() + ttl,
        }
        return token

    def get_admin_user(self, cookies: Mapping[str, str] | None) -> str | None:
        if not cookies:
            return None
        return self._lookup(self.admin_sessions, cookies.get("admin_token", ""))

    def get_authenticated_user(
        self,
        cookies: Mapping[str, str] | None,
        repo: DeepCordRepository | None = None,
    ) -> str | None:
        if not cookies:
            return None
        user = self._lookup(self.user_sessions, cookies.get("session_token", ""))
        if not user:
            user = self.get_admin_user(cookies)
        if not user:
            return None
        if repo is not None and not repo.user_exists(user):
            self.revoke_user(user)
            return None
        return user

    def revoke_token(self, token: str) -> None:
        if not token:
            return
        self.user_sessions.pop(token, None)
        self.admin_sessions.pop(token, None)

    def revoke_user(self, username: str) -> None:
        for store in (self.user_sessions, self.admin_sessions):
            to_drop = [
                token
                for token, entry in store.items()
                if (entry.get("username") if isinstance(entry, dict) else entry) == username
            ]
            for token in to_drop:
                store.pop(token, None)
