from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any, Dict, Optional


def _b64url(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode("ascii").rstrip("=")


def _b64url_decode(s: str) -> bytes:
    pad = "=" * ((4 - len(s) % 4) % 4)
    return base64.urlsafe_b64decode((s + pad).encode("ascii"))


def sign_token(payload: Dict[str, Any], secret: str, *, ttl_seconds: int = 3600) -> str:
    p = dict(payload)
    now = int(time.time())
    p["iat"] = now
    p["exp"] = now + int(ttl_seconds)
    raw = json.dumps(p, separators=(",", ":"), sort_keys=True).encode("utf-8")
    body = _b64url(raw).encode("ascii")
    sig = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).digest()
    return body.decode("ascii") + "." + _b64url(sig)


def verify_token(token: str, secret: str) -> Optional[Dict[str, Any]]:
    try:
        body, sig = token.split(".", 1)
        body_b = body.encode("ascii")
        want = hmac.new(secret.encode("utf-8"), body_b, hashlib.sha256).digest()
        got = _b64url_decode(sig)
        if not hmac.compare_digest(want, got):
            return None
        payload = json.loads(_b64url_decode(body).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None