from __future__ import annotations

import base64
import hashlib
import hmac
import os
from dataclasses import dataclass

_ITER = 200_000


@dataclass(frozen=True, slots=True)
class PwHash:
    hash_b64: str
    salt_b64: str


def hash_password(password: str) -> PwHash:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _ITER)
    return PwHash(
        hash_b64=base64.b64encode(dk).decode("ascii"),
        salt_b64=base64.b64encode(salt).decode("ascii"),
    )


def verify_password(password: str, *, hash_b64: str, salt_b64: str) -> bool:
    try:
        salt = base64.b64decode(salt_b64.encode("ascii"))
        want = base64.b64decode(hash_b64.encode("ascii"))
    except Exception:
        return False
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _ITER)
    return hmac.compare_digest(dk, want)