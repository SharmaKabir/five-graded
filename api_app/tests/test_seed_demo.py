from datetime import date

from werkzeug.security import generate_password_hash

from api_app.app import db
from api_app.app.models import Employee, LeaveRequest


def test_seed_demo_creates_usable_accounts_and_is_repeatable(app, client):
    runner = app.test_cli_runner()
    result = runner.invoke(args=["seed-demo"], input="demo-password\ndemo-password\n")

    assert result.exit_code == 0, result.output
    assert "Created 5 demo employees and 15 leave requests." in result.output
    assert "demo-password" not in result.output
    login = client.post(
        "/api/auth/login",
        json={"email": "demo.employee1@example.test", "password": "demo-password"},
    )
    assert login.status_code == 200
    assert login.get_json()["user"]["role"] == "Employee"

    with app.app_context():
        employees = Employee.query.filter(Employee.email.like("demo.employee%@example.test")).all()
        assert len(employees) == 5
        for employee in employees:
            assert employee.password_hash != "demo-password"
            assert employee.check_password("demo-password")
            assert {leave.status for leave in employee.leave_requests} == {"Pending", "Approved", "Rejected"}
            assert len(employee.leave_requests) == 3
            assert all(leave.end_date >= leave.start_date for leave in employee.leave_requests)

    repeated = runner.invoke(args=["seed-demo"])
    assert repeated.exit_code == 0, repeated.output
    assert "no changes made" in repeated.output
    with app.app_context():
        assert Employee.query.filter(Employee.email.like("demo.employee%@example.test")).count() == 5
        assert LeaveRequest.query.count() == 15


def test_seed_demo_preserves_existing_account_and_creates_only_missing_accounts(app):
    with app.app_context():
        existing = Employee(
            full_name="Existing Account",
            email="demo.employee1@example.test",
            role="Admin",
            password_hash=generate_password_hash("existing-password"),
        )
        existing.leave_requests.append(
            LeaveRequest(
                leave_type="Annual",
                start_date=date(2027, 1, 1),
                end_date=date(2027, 1, 2),
                reason="Existing request",
                status="Approved",
            )
        )
        db.session.add(existing)
        db.session.commit()

    result = app.test_cli_runner().invoke(args=["seed-demo"], input="new-password\nnew-password\n")

    assert result.exit_code == 0, result.output
    assert "Skipping existing account: demo.employee1@example.test" in result.output
    assert "Created 4 demo employees and 12 leave requests." in result.output
    with app.app_context():
        preserved = Employee.query.filter_by(email="demo.employee1@example.test").one()
        assert preserved.full_name == "Existing Account"
        assert preserved.role == "Admin"
        assert preserved.check_password("existing-password")
        assert len(preserved.leave_requests) == 1
        assert preserved.leave_requests[0].reason == "Existing request"
        assert preserved.leave_requests[0].status == "Approved"
        assert LeaveRequest.query.count() == 13
