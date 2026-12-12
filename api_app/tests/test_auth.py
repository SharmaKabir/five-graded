import pytest

from api_app.app import db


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


def test_initial_setup_creates_admin_and_employee_once(app, client):
    with app.app_context():
        from api_app.app.models import Employee

        Employee.query.delete()
        db.session.commit()
    payload = {
        "admin": {"full_name": "Setup Admin", "email": "setup-admin@example.test", "password": "x"},
        "employee": {"full_name": "Setup Employee", "email": "setup-employee@example.test", "password": "x"},
    }
    response = client.post("/api/auth/setup", json=payload)
    assert response.status_code == 201
    assert response.get_json()["admin"]["role"] == "Admin"
    assert response.get_json()["employee"]["role"] == "Employee"
    assert client.post("/api/auth/setup", json=payload).status_code == 409


def test_initial_setup_rejects_duplicate_account_email(client):
    payload = {
        "admin": {"full_name": "Setup Admin", "email": "employee@example.test", "password": "x"},
        "employee": {"full_name": "Setup Employee", "email": "other@example.test", "password": "x"},
    }
    assert client.post("/api/auth/setup", json=payload).status_code == 409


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


def test_login_requires_json_fields(client):
    response = client.post("/api/auth/login", json={"email": "employee@example.test"})

    assert response.status_code == 400
    assert response.get_json() == {"error": "Email and password are required"}