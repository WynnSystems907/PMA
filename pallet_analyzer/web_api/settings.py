from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import List

from pydantic import BaseModel, Field


class AppSettings(BaseModel):
    env: str = "dev"
    app_name: str = "PMA API"
    app_version: str = "0.1.0"
    build_ref: str = "dev"

    db_path: str = ".cache/pma/app.sqlite3"
    cache_dir: str = ".cache/pma"

    app_secret: str = "dev-secret-change-me"

    public_base_url: str = "http://localhost:8501"
    billing_enabled: bool = False
    stripe_secret_key: str = ""
    stripe_price_id_pro: str = ""
    stripe_webhook_secret: str = ""
    free_preview_lines: int = 10
    max_free_lines: int = 25

    web_origins: List[str] = Field(default_factory=lambda: ["http://localhost:3000"])

    enable_admin: bool = False
    admin_emails: List[str] = Field(default_factory=list)

    @property
    def is_dev(self) -> bool:
        return self.env.strip().lower() in {"dev", "local", "test"}

    @property
    def should_require_strict_secret(self) -> bool:
        return not self.is_dev


def _split_csv(v: str) -> List[str]:
    return [x.strip() for x in str(v or "").split(",") if x.strip()]


def _to_bool(v: str, default: bool = False) -> bool:
    s = str(v or "").strip().lower()
    if not s:
        return default
    return s in {"1", "true", "yes", "on"}


def load_settings() -> AppSettings:
    env = os.getenv("PMA_ENV", "dev")
    web_origins = _split_csv(os.getenv("PMA_WEB_ORIGINS", "http://localhost:3000")) or ["http://localhost:3000"]
    admin_emails = [e.lower() for e in _split_csv(os.getenv("PMA_ADMIN_EMAILS", ""))]

    s = AppSettings(
        env=env,
        app_name=os.getenv("PMA_APP_NAME", "PMA API"),
        app_version=os.getenv("PMA_APP_VERSION", "0.1.0"),
        build_ref=os.getenv("PMA_BUILD_REF", "dev"),
        db_path=os.getenv("PMA_DB_PATH", ".cache/pma/app.sqlite3"),
        cache_dir=os.getenv("PMA_CACHE_DIR", ".cache/pma"),
        app_secret=os.getenv("PMA_APP_SECRET", "dev-secret-change-me"),
        public_base_url=os.getenv("PMA_PUBLIC_BASE_URL", "http://localhost:8501"),
        billing_enabled=_to_bool(os.getenv("PMA_BILLING_ENABLED", "0"), default=False),
        stripe_secret_key=os.getenv("PMA_STRIPE_SECRET_KEY", os.getenv("STRIPE_SECRET_KEY", "")),
        stripe_price_id_pro=os.getenv("PMA_STRIPE_PRICE_ID_PRO", os.getenv("STRIPE_PRICE_ID_PRO", "")),
        stripe_webhook_secret=os.getenv("PMA_STRIPE_WEBHOOK_SECRET", os.getenv("STRIPE_WEBHOOK_SECRET", "")),
        free_preview_lines=max(1, int(os.getenv("PMA_FREE_PREVIEW_LINES", "10"))),
        max_free_lines=int(os.getenv("PMA_MAX_FREE_LINES", "25")),
        web_origins=web_origins,
        enable_admin=_to_bool(os.getenv("PMA_ENABLE_ADMIN", "0"), default=False),
        admin_emails=admin_emails,
    )

    if s.should_require_strict_secret:
        secret = str(s.app_secret or "").strip()
        if not secret or secret == "dev-secret-change-me" or len(secret) < 16:
            raise RuntimeError(
                "Invalid PMA_APP_SECRET for non-dev environment. Set PMA_APP_SECRET to a strong value (>=16 chars)."
            )

    Path(s.cache_dir).mkdir(parents=True, exist_ok=True)
    Path(s.db_path).parent.mkdir(parents=True, exist_ok=True)
    return s
