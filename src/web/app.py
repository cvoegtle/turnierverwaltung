"""Flask application factory."""

from __future__ import annotations
import logging
import os
import secrets
from typing import Optional

from flask import Flask, render_template, request

from src.config import Config
from src.persistence.repository import TournamentRepository, create_repository
from src.web.auth import UnlockRateLimiter

logger = logging.getLogger(__name__)


def create_app(
    config: Optional[Config] = None,
    repository: Optional[TournamentRepository] = None,
) -> Flask:
    app = Flask(__name__)
    cfg = config or Config()

    on_cloud_run = bool(os.environ.get("K_SERVICE") or os.environ.get("K_REVISION"))
    if on_cloud_run and not os.environ.get("SECRET_KEY") and cfg.SECRET_KEY == Config.DEFAULT_DEV_SECRET_KEY:
        app.config["SECRET_KEY"] = secrets.token_hex(32)
        logger.warning(
            "SECRET_KEY ist auf Cloud Run nicht gesetzt. Es wurde ein zufälliger "
            "Schlüssel für diese Instanz generiert. Bitte setze SECRET_KEY dauerhaft "
            "als Umgebungsvariable oder Secret, damit Sessions über Neustarts hinweg gültig bleiben."
        )
    else:
        app.config["SECRET_KEY"] = cfg.SECRET_KEY

    app.config["STORAGE_TYPE"] = cfg.STORAGE_TYPE
    app.config["ADMIN_PASSWORD_HASH"] = cfg.ADMIN_PASSWORD_HASH
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["SESSION_COOKIE_SECURE"] = cfg.SESSION_COOKIE_SECURE

    app.extensions["unlock_rate_limiter"] = UnlockRateLimiter(
        max_attempts=cfg.UNLOCK_RATE_LIMIT_MAX_ATTEMPTS,
        window_seconds=cfg.UNLOCK_RATE_LIMIT_WINDOW_SECONDS,
    )

    # Initialize repository
    if repository is not None:
        app.extensions["repository"] = repository
    else:
        app.extensions["repository"] = create_repository(
            storage_type=cfg.STORAGE_TYPE,
            project_id=cfg.DATASTORE_PROJECT_ID,
            tournament_id=cfg.DATASTORE_TOURNAMENT_ID,
            file_path=cfg.LOCAL_DATA_FILE,
        )

    # Register template filters
    def format_german_date(date_val: Optional[str]) -> str:
        if not date_val:
            return ""
        try:
            parts = str(date_val).strip().split("-")
            if len(parts) == 3 and len(parts[0]) == 4:
                day_str = parts[2].split("T")[0].split(" ")[0]
                return f"{int(day_str):02d}.{int(parts[1]):02d}.{parts[0]}"
        except Exception:
            pass
        return str(date_val)

    app.jinja_env.filters["german_date"] = format_german_date

    def format_german_number(val: Optional[float], decimals: int = 2) -> str:
        if val is None:
            return ""
        return f"{float(val):,.{decimals}f}".replace(",", "X").replace(".", ",").replace("X", ".")

    app.jinja_env.filters["german_number"] = format_german_number

    @app.errorhandler(403)
    def forbidden(error):
        tournament = None
        t_id = request.view_args.get("t_id") if request.view_args else None
        if t_id:
            try:
                tournament = app.extensions["repository"].get(t_id)
            except Exception:
                tournament = None
        return render_template("403.html", error=error, tournament=tournament), 403

    # Register routes
    from src.web.routes import bp as main_bp
    app.register_blueprint(main_bp)

    return app
