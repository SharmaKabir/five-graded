def test_leave_list_cache_is_scoped_and_invalidated_after_create(client, employee_headers, leave_payload):
    first = client.get("/api/leaves", headers=employee_headers)
    cached = client.get("/api/leaves", headers=employee_headers)

    assert first.status_code == 200
    assert first.get_json() == {"leaves": [], "cached": False}
    assert cached.get_json() == {"leaves": [], "cached": True}

    created = client.post("/api/leaves", headers=employee_headers, json=leave_payload)
    refreshed = client.get("/api/leaves", headers=employee_headers)

    assert created.status_code == 201
    assert refreshed.get_json()["cached"] is False
    assert len(refreshed.get_json()["leaves"]) == 1


def test_leave_list_cache_is_invalidated_after_update(client, employee_headers, leave_payload):
    created = client.post("/api/leaves", headers=employee_headers, json=leave_payload)
    leave_id = created.get_json()["leave"]["id"]
    client.get("/api/leaves", headers=employee_headers)
    assert client.get("/api/leaves", headers=employee_headers).get_json()["cached"] is True

    updated = client.patch(
        f"/api/leaves/{leave_id}", headers=employee_headers, json={"reason": "Updated"}
    )
    refreshed = client.get("/api/leaves", headers=employee_headers)

    assert updated.status_code == 200
    assert refreshed.get_json()["cached"] is False
    assert refreshed.get_json()["leaves"][0]["reason"] == "Updated"


def test_employee_cache_is_invalidated_after_admin_decision(client, employee_headers, admin_headers, leave_payload):
    created = client.post("/api/leaves", headers=employee_headers, json=leave_payload)
    leave_id = created.get_json()["leave"]["id"]
    client.get("/api/leaves", headers=employee_headers)
    assert client.get("/api/leaves", headers=employee_headers).get_json()["cached"] is True

    decision = client.patch(
        f"/api/leaves/{leave_id}/decision", headers=admin_headers, json={"status": "Approved"}
    )
    refreshed = client.get("/api/leaves", headers=employee_headers)

    assert decision.status_code == 200
    assert refreshed.get_json()["cached"] is False
    assert refreshed.get_json()["leaves"][0]["status"] == "Approved"