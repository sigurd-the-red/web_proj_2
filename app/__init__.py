"""Flask application factory for Exalted Chronicle."""

import logging
import os
import secrets
from datetime import timezone
from zoneinfo import ZoneInfo
from logging.handlers import RotatingFileHandler

from flask import Flask, render_template, request
from flask_login import current_user

from config import Config
from .extensions import csrf, db, login_manager


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)
    if not app.config.get("SECRET_KEY"):
        if app.config.get("APP_ENV") == "production" and not app.testing:
            raise RuntimeError("SECRET_KEY must be configured in production; refusing to start with an insecure fallback.")
        app.config["SECRET_KEY"] = secrets.token_hex(32)
        import warnings
        warnings.warn("SECRET_KEY is unset; generated an ephemeral development key.", RuntimeWarning)


    os.makedirs(app.instance_path, exist_ok=True)
    log_directory = os.path.join(app.instance_path, "logs")
    os.makedirs(log_directory, exist_ok=True)

    db.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message = "Sign in to enter this part of Creation."
    login_manager.login_message_category = "info"

    # Import every model so SQLAlchemy knows the complete metadata, then create
    # any missing tables. This project intentionally uses a disposable SQLite
    # database during development and does not require schema migrations.
    from .models import User  # noqa: F401
    from .events import register_default_observers

    register_default_observers()

    with app.app_context():
        db.create_all()

    @login_manager.user_loader
    def load_user(user_id):
        try:
            return db.session.get(User, int(user_id))
        except (TypeError, ValueError):
            return None

    from .blueprints import register_blueprints
    register_blueprints(app)

    @app.template_filter("localtime")
    def localtime_filter(value, fmt="%b %d, %Y %H:%M"):
        if value is None:
            return "—"
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(ZoneInfo(app.config.get("TIMEZONE", "America/Sao_Paulo"))).strftime(fmt)

    @app.errorhandler(403)
    def forbidden(error):
        app.logger.warning("Forbidden request: user_id=%s path=%s", getattr(current_user, 'id', None), request.path)
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def internal_error(error):
        # Flask already logs the uncaught exception before invoking this handler.
        # Rolling back here keeps the scoped SQLAlchemy session usable for the response.
        db.session.rollback()
        return render_template("errors/500.html"), 500

    if not app.testing:
        handler = RotatingFileHandler(
            os.path.join(log_directory, "exalted.log"), maxBytes=1_000_000, backupCount=3
        )
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        handler.setLevel(getattr(logging, app.config.get("LOG_LEVEL", "INFO"), logging.INFO))
        if not any(isinstance(existing, RotatingFileHandler) for existing in app.logger.handlers):
            app.logger.addHandler(handler)
        app.logger.setLevel(getattr(logging, app.config.get("LOG_LEVEL", "INFO"), logging.INFO))

    app.logger.info("Exalted Chronicle application initialized")

    return app
