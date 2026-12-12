def test_employee_can_create_read_update_and_cancel_pending_leave(client, employee_headers, leave_payload):
    created = client.post("/api/leaves", headers=employee_headers, json=leave_payload)
    assert created.status_code == 201
    leave_id = created.get_json()["leave"]["id"]
    assert created.get_json()["leave"]["status"] == "Pending"

    detail = client.get(f"/api/leaves/{leave_id}", headers=employee_headers)
    assert detail.status_code == 200
    assert detail.get_json()["leave"]["reason"] == "Family event"

    updated = client.patch(
        f"/api/leaves/{leave_id}", headers=employee_headers, json={"reason": "Updated reason"}
    )
    assert updated.status_code == 200
    assert updated.get_json()["leave"]["reason"] == "Updated reason"

    cancelled = client.delete(f"/api/leaves/{leave_id}", headers=employee_headers)
    assert cancelled.status_code == 200
    assert client.get(f"/api/leaves/{leave_id}", headers=employee_headers).status_code == 404


def test_create_rejects_missing_required_field(client, employee_headers, leave_payload):
    del leave_payload["reason"]
    response = client.post("/api/leaves", headers=employee_headers, json=leave_payload)

    assert response.status_code == 400
    assert response.get_json()["error"] == "reason is required"


def test_create_rejects_invalid_date_range(client, employee_headers, leave_payload):
    leave_payload["end_date"] = "2026-12-19"
    response = client.post("/api/leaves", headers=employee_headers, json=leave_payload)

    assert response.status_code == 400
    assert "on or after" in response.get_json()["error"]


def test_create_rejects_malformed_date(client, employee_headers, leave_payload):
    leave_payload["start_date"] = "not-a-date"
    response = client.post("/api/leaves", headers=employee_headers, json=leave_payload)

    assert response.status_code == 400
    assert response.get_json()["error"] == "start_date must use YYYY-MM-DD format"