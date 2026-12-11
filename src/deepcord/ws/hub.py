from __future__ import annotations

from collections.abc import Iterable
import json
import logging
from typing import Any

logger = logging.getLogger(__name__)


class WebSocketHub:
    """Tracks active WebSocket connections and handles room-scoped delivery."""

    def __init__(self) -> None:
        self.clients: dict[str, Any] = {}

    def register(self, username: str, ws: Any) -> Any | None:
        """Bind ``ws`` to ``username`` and return any replaced socket."""
        previous = self.clients.get(username)
        self.clients[username] = ws
        if previous is not None and previous is not ws:
            return previous
        return None

    def unregister_if_same(self, username: str, ws: Any) -> bool:
        """Remove ``username`` only if it still points to ``ws``."""
        if self.clients.get(username) is ws:
            self.clients.pop(username, None)
            return True
        return False

    async def send_json(self, username: str, payload: dict[str, Any]) -> bool:
        """Send JSON payload to a single connected user."""
        ws = self.clients.get(username)
        if ws is None:
            return False
        try:
            await ws.send_json(payload)
            return True
        except Exception as exc:
            logger.warning("Failed sending JSON to %s: %s", username, exc)
            self.unregister_if_same(username, ws)
            return False

    async def send_error(self, username: str, message: str) -> bool:
        """Send a standardized error payload to ``username``."""
        return await self.send_json(username, {"type": "error", "message": message})

    async def broadcast_to_room(
        self,
        message: dict[str, Any],
        members: Iterable[str] | None,
    ) -> int:
        """Broadcast ``message`` to connected users in ``members`` (or all if ``None``)."""
        serialized = json.dumps(message)
        allowed = set(members) if members is not None else None
        sent = 0
        broken: list[tuple[str, Any]] = []

        for username, ws in list(self.clients.items()):
            if allowed is not None and username not in allowed:
                continue
            try:
                await ws.send_str(serialized)
                sent += 1
            except Exception as exc:
                logger.warning("Broken socket for %s during broadcast: %s", username, exc)
                broken.append((username, ws))

        for username, ws in broken:
            self.unregister_if_same(username, ws)

        return sent
