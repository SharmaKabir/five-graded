import json
from logging.handlers import RotatingFileHandler

import pytest
from flask import Flask

from api_app.app import logging_config as api_logging
from client_app.app import logging_config as client_logging


def test_signup_creates_employee_with_short_password(client):
    response = client.post("/api/auth/signup", json={"full_name": " New User ", "email": " NEW@example.test ", "password": "x", "role": "Admin"})

    assert response.status_code == 201
    assert response.get_json()["user"]["role"] == "Employee"
    assert response.get_json()["user"]["email"] == "new@example.test"
    assert client.post("/api/auth/login", json={"email": "new@example.test", "password": "x"}).status_code == 200


def test_signup_rejects_duplicate_and_invalid_input(client):
    assert client.post("/api/auth/signup", json={"full_name": "Duplicate", "email": "EMPLOYEE@example.test", "password": "x"}).status_code == 409
    for payload in ({}, {"full_name": "User", "email": "invalid", "password": "x"}, {"full_name": "User", "email": "user@example.test", "password": ""}):
        assert client.post("/api/auth/signup", json=payload).status_code == 400


@pytest.mark.parametrize("command,role", [("create-admin", "Admin"), ("create-employee", "Employee")])
def test_account_creation_accepts_short_password(app, client, command, role):
    result = app.test_cli_runner().invoke(
        args=[command, "--name", "Short Password", "--email", "short@example.test"],
        input="x\nx\n",
    )

    assert result.exit_code == 0, result.output
    response = client.post("/api/auth/login", json={"email": "short@example.test", "password": "x"})
    assert response.status_code == 200
    assert response.get_json()["user"]["role"] == role


def test_login_returns_token_and_minimum_identity(client):
    response = client.post(
        "/api/auth/login",
        json={"email": "employee@example.test", "password": "employee-pass"},
    )

    assert response.status_code == 200
    body = response.get_json()
    assert body["user"] == {
        "id": 1,
        "full_name": "Test Employee",
        "email": "employee@example.test",
        "role": "Employee",
    }
    assert body["access_token"]
    assert "password_hash" not in body


def test_invalid_login_is_rejected_without_token(client):
    response = client.post(
        "/api/auth/login",
        json={"email": "employee@example.test", "password": "incorrect"},
    )

    assert response.status_code == 401
    assert response.get_json() == {"error": "Invalid email or password"}


def test_login_is_logged_to_file_and_stderr(capsys, client, tmp_path):
    response = client.post(
        "/api/auth/login",
        json={"email": "employee@example.test", "password": "employee-pass"},
    )

    assert response.status_code == 200
    records = [json.loads(line) for line in (tmp_path / "logs" / "api.log").read_text().splitlines()]
    event = next(record for record in records if record["event"] == "login_succeeded")
    assert event["outcome"] == "success"
    assert "login_succeeded" in capsys.readouterr().err
    assert "employee-pass" not in json.dumps(records)
    assert response.get_json()["access_token"] not in json.dumps(records)


@pytest.mark.parametrize(
    "logging_config,filename",
    [(api_logging, "api.log"), (client_logging, "client.log")],
)
def test_log_files_rotate_without_duplicate_handlers(tmp_path, logging_config, filename):
    app = Flask(filename, instance_path=str(tmp_path / filename))
    logging_config.configure_logging(app, f"test_{filename}")
    logging_config.configure_logging(app, f"test_{filename}")
    handler = next(handler for handler in app.logger.handlers if isinstance(handler, RotatingFileHandler))
    handler.maxBytes = 1

    app.logger.info("first_event")
    app.logger.info("second_event")

    log_path = tmp_path / filename / "logs" / filename
    assert json.loads(log_path.read_text())["event"] == "second_event"
    assert json.loads(log_path.with_name(filename + ".1").read_text())["event"] == "first_event"


def test_login_requires_json_fields(client):
    response = client.post("/api/auth/login", json={"email": "employee@example.test"})

    assert response.status_code == 400
    assert response.get_json() == {"error": "Email and password are required"}