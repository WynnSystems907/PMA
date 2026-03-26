from __future__ import annotations

import uuid

from starlette.middleware.base import BaseHTTPMiddleware


class RequestIdMiddleware(BaseHTTPMiddleware):
    """Attach a stable request id to request.state and response headers."""

    async def dispatch(self, request, call_next):  # type: ignore[override]
        rid = str(request.headers.get("X-Request-ID") or "").strip()
        if not rid:
            rid = uuid.uuid4().hex
        request.state.request_id = rid
        response = await call_next(request)
        response.headers["X-Request-ID"] = rid
        return response
