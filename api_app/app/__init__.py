import os
import sqlite3

import click
from flask import Flask, jsonify
from flask_jwt_extended import JWTManager
from flask_sqlalchemy import SQLAlchemy
from flask_caching import Cache
from sqlalchemy import event
from sqlalchemy.engine import Engine
from werkzeug.exceptions import HTTPException
from werkzeug.security import generate_password_hash

from .logging_config import configure_logging

db = SQLAlchemy()
jwt = JWTManager()
cache = Cache()


@event.listens_for(Engine, "connect")
def enable_sqlite_foreign_keys(connection, _record):
    if isinstance(connection, sqlite3.Connection):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        SQLALCHEMY_DATABASE_URI=os.getenv("API_DATABASE_URI", "sqlite:///leave_management.db"),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        JWT_SECRET_KEY=os.getenv("API_JWT_SECRET"),
        JWT_ACCESS_TOKEN_EXPIRES=3600,
        CACHE_TYPE="SimpleCache",
        CACHE_DEFAULT_TIMEOUT=30,
        CACHE_KEY_PREFIX="leave-api:",
    )
    if test_config:
        app.config.update(test_config)
    if app.config.get("TESTING") and not app.config.get("JWT_SECRET_KEY"):
        app.config["JWT_SECRET_KEY"] = "test-only-api-signing-key"
    if not app.config.get("JWT_SECRET_KEY"):
        raise RuntimeError("Set API_JWT_SECRET to a strong random value before starting the API.")

    configure_logging(app, "leave_api")
    app.logger.info(
        "api_application_initialized",
        extra={"outcome": "testing" if app.config.get("TESTING") else "development"},
    )
    db.init_app(app)
    jwt.init_app(app)
    cache.init_app(app)

    from .routes.auth import auth_bp
    from .routes.leaves import leaves_bp
    from .seed_demo import seed_demo_command

    app.register_blueprint(auth_bp, url_prefix="/api/auth")
    app.register_blueprint(leaves_bp, url_prefix="/api/leaves")
    app.cli.add_command(seed_demo_command)

    @app.errorhandler(404)
    def not_found(_error):
        return jsonify(error="Not found"), 404

    @app.errorhandler(405)
    def method_not_allowed(_error):
        return jsonify(error="Method not allowed"), 405

    @app.errorhandler(Exception)
    def handle_unexpected_error(error):
        if isinstance(error, HTTPException):
            return jsonify(error=error.description), error.code
        app.logger.exception("unexpected_api_error")
        return jsonify(error="An unexpected server error occurred"), 500

    @jwt.unauthorized_loader
    def missing_token(_reason):
        return jsonify(error="Authentication required"), 401

    @jwt.invalid_token_loader
    def invalid_token(_reason):
        return jsonify(error="Invalid or expired access token"), 401

    @jwt.expired_token_loader
    def expired_token(_header, _payload):
        return jsonify(error="Invalid or expired access token"), 401

    @app.cli.command("init-db")
    def init_db_command():
        from . import models  # noqa: F401

        db.create_all()
        click.echo("Database tables created.")

    @app.cli.command("create-admin")
    @click.option("--name", prompt="Full name")
    @click.option("--email", prompt="Email")
    def create_admin_command(name, email):
        create_account("Admin", name, email)

    @app.cli.command("create-employee")
    @click.option("--name", prompt="Full name")
    @click.option("--email", prompt="Email")
    def create_employee_command(name, email):
        create_account("Employee", name, email)

    def create_account(role, name, email):
        from .models import Employee

        normalized_email = email.strip().lower()
        if not name.strip() or normalized_email.count("@") != 1 or "." not in normalized_email.rsplit("@", 1)[-1]:
            raise click.ClickException("Enter a full name and a valid email address.")
        if Employee.query.filter_by(email=normalized_email).first():
            raise click.ClickException("An account with that email already exists.")
        password = click.prompt("Password", hide_input=True, confirmation_prompt=True)
        employee = Employee(
            full_name=name.strip(),
            email=normalized_email,
            password_hash=generate_password_hash(password),
            role=role,
        )
        db.session.add(employee)
        db.session.commit()
        app.logger.info("account_created", extra={"actor_id": employee.id, "outcome": role.lower()})
        click.echo(f"{role} account created.")

    return app