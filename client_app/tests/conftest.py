import re

import pytest
from werkzeug.security import generate_password_hash

from api_app.app import create_app as create_api_app, db
from api_app.app.models import Employee
from client_app.app import create_app as create_client_app
from client_app.app import routes as client_routes


class ApiResponseAdapter:
    def __init__(self, response):
        self.status_code = response.status_code
        self._json = response.get_json()

    def json(self):
        return self._json


@pytest.fixture
def client_environment(tmp_path, monkeypatch):
    api_app = create_api_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "JWT_SECRET_KEY": "client-test-api-signing-key-that-is-at-least-32-bytes",
            "CACHE_TYPE": "SimpleCache",
            "LOG_DIR": str(tmp_path / "api-logs"),
        }
    )
    with api_app.app_context():
        db.create_all()
        db.session.add_all(
            [
                Employee(full_name="Client Employee", email="client@example.test", password_hash=generate_password_hash("client-pass")),
                Employee(full_name="Client Admin", email="client-admin@example.test", password_hash=generate_password_hash("client-admin-pass"), role="Admin"),
            ]
        )
        db.session.commit()
    api_test_client = api_app.test_client()

    def api_transport(method, path, *, token=None, json_data=None, params=None):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        response = api_test_client.open(path, method=method, headers=headers, json=json_data, query_string=params)
        return ApiResponseAdapter(response)

    monkeypatch.setattr(client_routes, "api_request", api_transport)
    client_app = create_client_app(
        {
            "TESTING": True,
            "SECRET_KEY": "client-test-secret-key-that-is-long-enough",
            "SESSION_CACHE_DIR": str(tmp_path / "sessions"),
            "WTF_CSRF_ENABLED": True,
            "API_BASE_URL": "http://test-api.local",
            "LOG_DIR": str(tmp_path / "client-logs"),
        }
    )
    yield client_app, client_app.test_client(), api_app
    with api_app.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(client_environment):
    return client_environment[1]


@pytest.fixture
def csrf_for(client):
    def token():
        with client.session_transaction() as browser_session:
            user = browser_session.get("user")
        path = "/admin" if user and user.get("role") == "Admin" else "/dashboard" if user else "/login"
        response = client.get(path)
        match = re.search(rb'name="csrf-token" content="([^"]+)"', response.data)
        assert match
        return match.group(1).decode()

    return token