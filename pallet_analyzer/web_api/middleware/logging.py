from __future__ import annotations

import hashlib
import json
import logging
import time

from starlette.middleware.base import BaseHTTPMiddleware


def _redact_user(user_id: str | None) -> str | None:
    if not user_id:
        return None
    return hashlib.sha256(user_id.encode("utf-8")).hexdigest()[:8]


class StructuredLoggingMiddleware(BaseHTTPMiddleware):
    """Emit one JSON log line per request with timing and route context."""

    def __init__(
        self,
        app,
        *,
        logger_name: str = "pma.api",
        token_verifier=None,
        token_secret: str | None = None,
    ) -> None:  # type: ignore[override]
        super().__init__(app)
        self.logger = logging.getLogger(logger_name)
        self.token_verifier = token_verifier
        self.token_secret = token_secret

    async def dispatch(self, request, call_next):  # type: ignore[override]
        start = time.perf_counter()
        exc_name = None
        status = 500
        try:
            response = await call_next(request)
            status = int(response.status_code)
            return response
        except Exception as exc:  # noqa: BLE001
            exc_name = type(exc).__name__
            raise
        finally:
            duration_ms = int((time.perf_counter() - start) * 1000)
            rid = getattr(request.state, "request_id", None)
            uid = getattr(request.state, "user_id", None)
            if not uid and self.token_verifier is not None and self.token_secret:
                auth = str(request.headers.get("Authorization") or "")
                if auth.lower().startswith("bearer "):
                    token = auth.split(" ", 1)[1].strip()
                    try:
                        payload = self.token_verifier(token, self.token_secret)
                    except Exception:  # noqa: BLE001
                        payload = None
                    if isinstance(payload, dict):
                        uid = str(payload.get("user_id") or "")
            run_id = None
            try:
                run_id = request.path_params.get("run_id")
            except Exception:
                run_id = None
            rec = {
                "ts": int(time.time()),
                "level": "info" if exc_name is None else "error",
                "request_id": rid,
                "method": request.method,
                "path": request.url.path,
                "status": status,
                "duration_ms": duration_ms,
                "user_id": _redact_user(uid),
                "run_id": run_id,
            }
            if exc_name:
                rec["error"] = exc_name
            self.logger.info(json.dumps(rec, sort_keys=True, separators=(",", ":")))
