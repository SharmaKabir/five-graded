import json


def login(client, csrf_token, email="client@example.test", password="client-pass"):
    return client.post(
        "/client-api/login",
        json={"email": email, "password": password},
        headers={"X-CSRFToken": csrf_token},
    )


def test_unauthenticated_dashboard_redirects_to_login(client):
    response = client.get("/dashboard")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")


def test_login_displays_application_title(client):
    response = client.get("/login")

    assert response.status_code == 200
    assert b"<title>leave mgmt system (by kabir sharma)</title>" in response.data
    assert b'<h1 id="login-title">leave mgmt system (by kabir sharma)</h1>' in response.data
    assert b"brand-mark" not in response.data
    assert b"PEOPLE OPERATIONS" not in response.data


def test_client_login_keeps_api_token_server_side(client, csrf_for):
    response = login(client, csrf_for())

    assert response.status_code == 200
    assert response.get_json()["user"]["role"] == "Employee"
    assert "access_token" not in response.get_json()
    with client.session_transaction() as browser_session:
        assert browser_session["access_token"]
        assert browser_session["user"]["email"] == "client@example.test"


def test_client_login_is_logged_to_file_and_stderr(capsys, client, csrf_for, tmp_path):
    response = login(client, csrf_for())

    assert response.status_code == 200
    records = [json.loads(line) for line in (tmp_path / "client-logs" / "client.log").read_text().splitlines()]
    event = next(record for record in records if record["event"] == "client_login_succeeded")
    assert event["outcome"] == "success"
    assert "client_login_succeeded" in capsys.readouterr().err
    assert "client-pass" not in json.dumps(records)


def test_signup_and_login_through_client(client, csrf_for):
    assert b'Create an account' in client.get("/login").data
    assert b'id="signup-form"' in client.get("/signup").data
    payload = {"full_name": "New Employee", "email": "new@example.test", "password": "x", "role": "Admin"}
    assert client.post("/client-api/signup", json=payload).status_code == 400
    response = client.post("/client-api/signup", json=payload, headers={"X-CSRFToken": csrf_for()})
    assert response.status_code == 201
    assert response.get_json()["user"]["role"] == "Employee"
    assert client.post("/client-api/signup", json=payload, headers={"X-CSRFToken": csrf_for()}).status_code == 409
    assert login(client, csrf_for(), email="new@example.test", password="x").status_code == 200
    assert client.get("/dashboard").status_code == 200


def test_client_login_rejects_invalid_credentials(client, csrf_for):
    response = login(client, csrf_for(), password="wrong")

    assert response.status_code == 401
    assert response.get_json() == {"error": "Invalid email or password"}
    with client.session_transaction() as browser_session:
        assert "access_token" not in browser_session


def test_authenticated_employee_can_load_dashboard_and_proxy_leaves(client, csrf_for):
    assert login(client, csrf_for()).status_code == 200

    page = client.get("/dashboard")
    leaves = client.get("/client-api/leaves")

    assert page.status_code == 200
    assert b"<title>leave mgmt system (by kabir sharma)</title>" in page.data
    assert b"brand-mark" not in page.data
    assert b"Request time off" in page.data
    assert leaves.status_code == 200
    assert leaves.get_json()["leaves"] == []


def test_state_changing_client_route_requires_csrf(client):
    response = client.post("/client-api/login", json={"email": "x", "password": "y"})

    assert response.status_code == 400
    assert response.get_json() == {"error": "CSRF validation failed"}


def test_logout_clears_session_and_protected_access(client, csrf_for):
    assert login(client, csrf_for()).status_code == 200
    logout = client.post("/client-api/logout", headers={"X-CSRFToken": csrf_for()})
    protected = client.get("/dashboard")

    assert logout.status_code == 200
    assert protected.status_code == 302
    with client.session_transaction() as browser_session:
        assert "access_token" not in browser_session


def test_employee_cannot_open_admin_page_or_decision_proxy(client, csrf_for):
    assert login(client, csrf_for()).status_code == 200

    page = client.get("/admin")
    decision = client.patch(
        "/client-api/leaves/1/decision",
        json={"status": "Approved"},
        headers={"X-CSRFToken": csrf_for()},
    )

    assert page.status_code == 403
    assert decision.status_code == 403


def test_expired_api_token_clears_client_session(client, csrf_for):
    assert login(client, csrf_for()).status_code == 200
    with client.session_transaction() as browser_session:
        browser_session["access_token"] = "invalid-expired-token"

    response = client.get("/client-api/leaves")

    assert response.status_code == 401
    assert response.get_json()["login_required"] is True
    with client.session_transaction() as browser_session:
        assert "access_token" not in browser_session


def test_admin_can_decide_employee_request_through_client_proxy(client, csrf_for):
    assert login(client, csrf_for()).status_code == 200
    created = client.post(
        "/client-api/leaves",
        json={
            "leave_type": "Annual",
            "start_date": "2026-12-20",
            "end_date": "2026-12-22",
            "reason": "Family event",
        },
        headers={"X-CSRFToken": csrf_for()},
    )
    assert created.status_code == 201
    leave_id = created.get_json()["leave"]["id"]

    admin_login = login(
        client,
        csrf_for(),
        email="client-admin@example.test",
        password="client-admin-pass",
    )
    assert admin_login.status_code == 200
    admin_page = client.get("/admin")
    assert admin_page.status_code == 200
    assert b"brand-mark" not in admin_page.data
    assert b"PEOPLE OPERATIONS" not in admin_page.data
    decision = client.patch(
        f"/client-api/leaves/{leave_id}/decision",
        json={"status": "Approved", "admin_comment": "Enjoy the time away"},
        headers={"X-CSRFToken": csrf_for()},
    )

    assert decision.status_code == 200
    assert decision.get_json()["leave"]["status"] == "Approved"
    assert decision.get_json()["leave"]["admin_comment"] == "Enjoy the time away"