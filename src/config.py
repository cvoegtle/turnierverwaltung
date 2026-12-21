"""Configuration settings for Turnierverwaltung."""

import os
from typing import Optional


class Config:
    DEFAULT_DEV_SECRET_KEY: str = "turnierverwaltung-paderborn-dev-key-2026"
    SECRET_KEY: str = os.environ.get("SECRET_KEY", DEFAULT_DEV_SECRET_KEY)
    STORAGE_TYPE: str = os.environ.get("STORAGE_TYPE", "auto").lower()
    DATASTORE_PROJECT_ID: Optional[str] = os.environ.get("DATASTORE_PROJECT_ID")
    DATASTORE_TOURNAMENT_ID: str = os.environ.get("DATASTORE_TOURNAMENT_ID", "default")
    LOCAL_DATA_FILE: str = os.environ.get("LOCAL_DATA_FILE", "data/tournaments.json")
    PORT: int = int(os.environ.get("PORT", "8080"))
    SESSION_COOKIE_SECURE: bool = bool(
        os.environ.get("K_SERVICE")
        or os.environ.get("K_REVISION")
        or os.environ.get("SESSION_COOKIE_SECURE", "").lower() in ("1", "true", "yes")
    )
    UNLOCK_RATE_LIMIT_MAX_ATTEMPTS: int = int(os.environ.get("UNLOCK_RATE_LIMIT_MAX_ATTEMPTS", "5"))
    UNLOCK_RATE_LIMIT_WINDOW_SECONDS: int = int(os.environ.get("UNLOCK_RATE_LIMIT_WINDOW_SECONDS", "60"))
    ADMIN_PASSWORD_HASH: Optional[str] = os.environ.get("ADMIN_PASSWORD_HASH") or None
