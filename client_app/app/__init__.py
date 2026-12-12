import os

from flask import Flask, jsonify, render_template, request
from cachelib import FileSystemCache
from flask_session import Session
from flask_wtf.csrf import CSRFError, CSRFProtect
from werkzeug.exceptions import HTTPException

from .logging_config import configure_logging

csrf = CSRFProtect()
server_session = Session()


def create_app(test_config=None):
    app = Flask(__name__)
    session_dir = (test_config or {}).get("SESSION_CACHE_DIR") or os.getenv(
        "CLIENT_SESSION_DIR", os.path.join(app.instance_path, "sessions")
    )
    app.config.from_mapping(
        SECRET_KEY=os.getenv("CLIENT_SECRET_KEY"),
        API_BASE_URL=os.getenv("API_BASE_URL", "http://127.0.0.1:5001"),
        SESSION_TYPE="cachelib",
        SESSION_CACHELIB=FileSystemCache(session_dir, threshold=500, mode=0o600),
        SESSION_PERMANENT=False,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.getenv("CLIENT_COOKIE_SECURE", "0") == "1",
        WTF_CSRF_TIME_LIMIT=3600,
    )
    if test_config:
        app.config.update(test_config)
    if app.config.get("TESTING") and not app.config.get("SECRET_KEY"):
        app.config["SECRET_KEY"] = "test-only-client-secret-key-at-least-32-bytes"
    if not app.config.get("SECRET_KEY"):
        raise RuntimeError("Set CLIENT_SECRET_KEY to a strong random value before starting the client.")

    os.makedirs(session_dir, mode=0o700, exist_ok=True)
    configure_logging(app, "leave_client")
    app.logger.info(
        "client_application_initialized",
        extra={"outcome": "testing" if app.config.get("TESTING") else "development"},
    )
    server_session.init_app(app)
    csrf.init_app(app)

    from .routes import proxy_bp, ui_bp

    app.register_blueprint(ui_bp)
    app.register_blueprint(proxy_bp, url_prefix="/client-api")

    @app.errorhandler(CSRFError)
    def handle_csrf_error(_error):
        if request.path.startswith("/client-api/"):
            return jsonify(error="CSRF validation failed"), 400
        return "CSRF validation failed", 400

    @app.errorhandler(HTTPException)
    def handle_http_error(error):
        if request.path.startswith("/client-api/"):
            return jsonify(error=error.description), error.code
        return error

    @app.errorhandler(Exception)
    def handle_unexpected_error(error):
        if isinstance(error, HTTPException):
            return error
        app.logger.exception("unexpected_client_error")
        if request.path.startswith("/client-api/"):
            return jsonify(error="An unexpected server error occurred"), 500
        return render_template("error.html", status=500, message="An unexpected error occurred."), 500

    return app