import pytest

from api_app.app import db
from api_app.app.models import LeaveRequest


def create_request(client, headers, payload):
    response = client.post("/api/leaves", headers=headers, json=payload)
    assert response.status_code == 201
    return response.get_json()["leave"]["id"]


def test_employee_list_contains_only_own_requests(client, employee_headers, token_for, leave_payload):
    other_headers = {"Authorization": f"Bearer {token_for('other@example.test', 'other-pass')}"}
    own_id = create_request(client, employee_headers, leave_payload)
    create_request(client, other_headers, leave_payload)

    response = client.get("/api/leaves", headers=employee_headers)

    assert response.status_code == 200
    assert [item["id"] for item in response.get_json()["leaves"]] == [own_id]


def test_employee_cannot_read_another_employees_request(client, employee_headers, token_for, leave_payload):
    other_headers = {"Authorization": f"Bearer {token_for('other@example.test', 'other-pass')}"}
    other_id = create_request(client, other_headers, leave_payload)

    response = client.get(f"/api/leaves/{other_id}", headers=employee_headers)

    assert response.status_code == 404
    assert response.get_json() == {"error": "Leave request not found"}


@pytest.mark.parametrize("method", ["patch", "delete"])
def test_employee_cannot_modify_another_employees_request(
    client, app, employee_headers, token_for, leave_payload, method
):
    other_headers = {"Authorization": f"Bearer {token_for('other@example.test', 'other-pass')}"}
    other_id = create_request(client, other_headers, leave_payload)

    response = client.open(
        f"/api/leaves/{other_id}",
        method=method.upper(),
        headers=employee_headers,
        json={"reason": "Unauthorized change"} if method == "patch" else None,
    )

    assert response.status_code == 404
    with app.app_context():
        stored = db.session.get(LeaveRequest, other_id)
        assert stored is not None
        assert stored.reason == leave_payload["reason"]
        assert stored.status == "Pending"


def test_employee_cannot_decide_request_or_change_status_fields(client, app, employee_headers, leave_payload):
    leave_id = create_request(client, employee_headers, leave_payload)
    decision = client.patch(
        f"/api/leaves/{leave_id}/decision",
        headers=employee_headers,
        json={"status": "Approved"},
    )
    forged_update = client.patch(
        f"/api/leaves/{leave_id}",
        headers=employee_headers,
        json={"status": "Approved", "admin_comment": "forged"},
    )
    forged_create = client.post(
        "/api/leaves",
        headers=employee_headers,
        json={**leave_payload, "status": "Approved", "admin_comment": "forged"},
    )

    assert decision.status_code == 403
    assert forged_update.status_code == 400
    assert forged_create.status_code == 400
    with app.app_context():
        stored = db.session.get(LeaveRequest, leave_id)
        assert stored.status == "Pending"
        assert stored.admin_comment is None


def test_admin_can_view_all_and_decide_pending_request(client, admin_headers, employee_headers, leave_payload):
    leave_id = create_request(client, employee_headers, leave_payload)

    listed = client.get("/api/leaves", headers=admin_headers)
    decision = client.patch(
        f"/api/leaves/{leave_id}/decision",
        headers=admin_headers,
        json={"status": "Approved", "admin_comment": "Enjoy your leave"},
    )

    assert listed.status_code == 200
    assert listed.get_json()["leaves"][0]["employee_name"] == "Test Employee"
    assert decision.status_code == 200
    assert decision.get_json()["leave"]["status"] == "Approved"
    assert decision.get_json()["leave"]["admin_comment"] == "Enjoy your leave"


def test_admin_cannot_change_a_terminal_decision(client, admin_headers, employee_headers, leave_payload):
    leave_id = create_request(client, employee_headers, leave_payload)
    first = client.patch(
        f"/api/leaves/{leave_id}/decision", headers=admin_headers, json={"status": "Rejected"}
    )
    second = client.patch(
        f"/api/leaves/{leave_id}/decision", headers=admin_headers, json={"status": "Approved"}
    )

    assert first.status_code == 200
    assert second.status_code == 400
    assert second.get_json()["error"] == "Only pending requests can be decided"


def test_admin_cannot_submit_an_invalid_decision_status(client, admin_headers, employee_headers, leave_payload):
    leave_id = create_request(client, employee_headers, leave_payload)

    response = client.patch(
        f"/api/leaves/{leave_id}/decision", headers=admin_headers, json={"status": "Pending"}
    )

    assert response.status_code == 400
    assert response.get_json()["error"] == "status must be Approved or Rejected"


@pytest.mark.parametrize("status", [[], {}, None, 1])
def test_admin_cannot_submit_a_non_string_decision_status(
    client, app, admin_headers, employee_headers, leave_payload, status
):
    leave_id = create_request(client, employee_headers, leave_payload)

    response = client.patch(
        f"/api/leaves/{leave_id}/decision", headers=admin_headers, json={"status": status}
    )

    assert response.status_code == 400
    assert response.get_json()["error"] == "status must be Approved or Rejected"
    with app.app_context():
        assert db.session.get(LeaveRequest, leave_id).status == "Pending"


def test_employee_cannot_edit_or_cancel_non_pending_request(client, admin_headers, employee_headers, leave_payload):
    leave_id = create_request(client, employee_headers, leave_payload)
    client.patch(f"/api/leaves/{leave_id}/decision", headers=admin_headers, json={"status": "Approved"})

    update = client.patch(
        f"/api/leaves/{leave_id}", headers=employee_headers, json={"reason": "Changed"}
    )
    cancel = client.delete(f"/api/leaves/{leave_id}", headers=employee_headers)

    assert update.status_code == 400
    assert cancel.status_code == 400
