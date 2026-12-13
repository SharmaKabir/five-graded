import pytest
from werkzeug.security import generate_password_hash

from api_app.app import create_app, db
from api_app.app.models import Employee


@pytest.fixture
def app(tmp_path):
    application = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'api-test.db'}",
            "JWT_SECRET_KEY": "test-api-signing-key-that-is-at-least-32-bytes",
            "CACHE_TYPE": "SimpleCache",
            "CACHE_DEFAULT_TIMEOUT": 30,
            "LOG_DIR": str(tmp_path / "logs"),
        }
    )
    with application.app_context():
        db.create_all()
        db.session.add_all(
            [
                Employee(full_name="Test Employee", email="employee@example.test", password_hash=generate_password_hash("employee-pass")),
                Employee(full_name="Test Admin", email="admin@example.test", password_hash=generate_password_hash("admin-pass"), role="Admin"),
                Employee(full_name="Other Employee", email="other@example.test", password_hash=generate_password_hash("other-pass")),
            ]
        )
        db.session.commit()
    yield application
    with application.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def token_for(client):
    def issue(email, password):
        response = client.post("/api/auth/login", json={"email": email, "password": password})
        assert response.status_code == 200
        return response.get_json()["access_token"]

    return issue


@pytest.fixture
def employee_headers(token_for):
    return {"Authorization": f"Bearer {token_for('employee@example.test', 'employee-pass')}"}


@pytest.fixture
def admin_headers(token_for):
    return {"Authorization": f"Bearer {token_for('admin@example.test', 'admin-pass')}"}


@pytest.fixture
def leave_payload():
    return {
        "leave_type": "Annual",
        "start_date": "2026-12-20",
        "end_date": "2026-12-22",
        "reason": "Family event",
    }