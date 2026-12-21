"""Session-based tournament unlock helpers, redirect validation, and rate limiting."""

from __future__ import annotations

import hmac
import math
import threading
import time
from typing import Callable, Dict, List, Optional, Tuple
from urllib.parse import urlsplit

from flask import current_app, request, session

from src.domain.security import verify_password
from src.domain.tournament import Tournament

SESSION_UNLOCKED_KEY = "unlocked_tournaments"
ADMIN_RATE_LIMIT_SCOPE = "__admin_reset__"


def is_admin_reset_enabled() -> bool:
    """Returns True if an ADMIN_PASSWORD_HASH is configured on the app."""
    return bool(current_app.config.get("ADMIN_PASSWORD_HASH"))


def verify_admin_password(candidate: str) -> bool:
    """Verifies candidate against the configured ADMIN_PASSWORD_HASH."""
    admin_hash = current_app.config.get("ADMIN_PASSWORD_HASH")
    return verify_password(admin_hash, candidate)


def is_tournament_unlocked(tournament: Tournament) -> bool:
    """Returns True if the current session holds a valid unlock fingerprint for tournament."""
    if not tournament.has_password:
        return False
    unlocked = session.get(SESSION_UNLOCKED_KEY)
    if not isinstance(unlocked, dict):
        return False
    stored_fp = unlocked.get(tournament.id)
    if not stored_fp:
        return False
    return hmac.compare_digest(str(stored_fp), tournament.password_fingerprint())


def unlock_tournament_session(tournament: Tournament) -> None:
    """Marks tournament as unlocked in the current session using its password fingerprint."""
    unlocked = dict(session.get(SESSION_UNLOCKED_KEY) or {})
    unlocked[tournament.id] = tournament.password_fingerprint()
    session[SESSION_UNLOCKED_KEY] = unlocked
    session.modified = True


def lock_tournament_session(tournament_id: str) -> None:
    """Removes tournament unlock state from the current session."""
    unlocked = dict(session.get(SESSION_UNLOCKED_KEY) or {})
    if tournament_id in unlocked:
        del unlocked[tournament_id]
        session[SESSION_UNLOCKED_KEY] = unlocked
        session.modified = True


def get_safe_redirect_url(next_url: Optional[str], fallback: str) -> str:
    """Allows only local relative redirects starting with a single '/'."""
    if not next_url:
        return fallback
    candidate = next_url.strip()
    if not candidate.startswith("/") or candidate.startswith("//") or candidate.startswith("/\\"):
        return fallback
    parsed = urlsplit(candidate)
    if parsed.scheme != "" or parsed.netloc != "":
        return fallback
    return candidate


def get_client_ip() -> str:
    """Extracts the client IP address for rate limiting."""
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        first_ip = forwarded.split(",")[0].strip()
        if first_ip:
            return first_ip
    return request.remote_addr or "unknown"


class UnlockRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter for unlock attempts."""

    def __init__(
        self,
        max_attempts: int = 5,
        window_seconds: int = 60,
        time_func: Callable[[], float] = time.monotonic,
    ):
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._time_func = time_func
        self._attempts: Dict[Tuple[str, str], List[float]] = {}
        self._lock = threading.Lock()

    def _prune(self, key: Tuple[str, str], now: float) -> List[float]:
        cutoff = now - self.window_seconds
        recent = [ts for ts in self._attempts.get(key, []) if ts > cutoff]
        if recent:
            self._attempts[key] = recent
        else:
            self._attempts.pop(key, None)
        return recent

    def check_limit(self, client_ip: str, tournament_id: str) -> Tuple[bool, int]:
        """Checks if an attempt is allowed. Returns (allowed, retry_after_seconds)."""
        key = (client_ip, tournament_id)
        with self._lock:
            now = self._time_func()
            attempts = self._prune(key, now)
            if len(attempts) >= self.max_attempts:
                retry_after = max(1, math.ceil(attempts[0] + self.window_seconds - now))
                return False, retry_after
            return True, 0

    def record_failure(self, client_ip: str, tournament_id: str) -> None:
        """Records a failed unlock attempt."""
        key = (client_ip, tournament_id)
        with self._lock:
            now = self._time_func()
            attempts = self._prune(key, now)
            attempts.append(now)
            self._attempts[key] = attempts

    def reset(self, client_ip: str, tournament_id: str) -> None:
        """Clears failed attempts after a successful unlock."""
        key = (client_ip, tournament_id)
        with self._lock:
            self._attempts.pop(key, None)
