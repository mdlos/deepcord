from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from aiohttp import web

SECURITY_HEADERS: dict[str, str] = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(self), geolocation=()",
}


@web.middleware
async def security_headers_middleware(
    request: Any,
    handler: Callable[[Any], Awaitable[Any]],
) -> Any:
    """Attach defensive security headers to every HTTP response."""
    response = await handler(request)
    if hasattr(response, "headers") and not getattr(response, "prepared", False):
        for header, value in SECURITY_HEADERS.items():
            response.headers.setdefault(header, value)
    return response
