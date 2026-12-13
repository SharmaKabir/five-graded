from datetime import date, timedelta

import click
from flask import current_app
from flask.cli import with_appcontext
from werkzeug.security import generate_password_hash

from . import db
from .models import Employee, LeaveRequest


@click.command("seed-demo")
@with_appcontext
def seed_demo_command():
    """Create fictional employees and leave requests for local demonstrations."""
    emails = [f"demo.employee{number}@example.test" for number in range(1, 6)]
    existing = {
        employee.email for employee in Employee.query.filter(Employee.email.in_(emails)).all()
    }
    for email in emails:
        if email in existing:
            click.echo(f"Skipping existing account: {email}")

    new_emails = [email for email in emails if email not in existing]
    if not new_emails:
        click.echo("All demo accounts already exist; no changes made.")
        return

    password = click.prompt("Password for new demo employee accounts", hide_input=True, confirmation_prompt=True)
    today = date.today()
    leave_examples = [
        ("Annual", 14, 16, "Family holiday", "Pending", None),
        ("Casual", -21, -20, "Personal appointment", "Approved", "Approved for demonstration"),
        ("Sick", -10, -9, "Medical appointment", "Rejected", "Rejected for demonstration"),
    ]
    for number, email in enumerate(emails, start=1):
        if email in existing:
            continue
        employee = Employee(
            full_name=f"Demo Employee {number}",
            email=email,
            password_hash=generate_password_hash(password),
            role="Employee",
        )
        for leave_type, start_offset, end_offset, reason, status, comment in leave_examples:
            employee.leave_requests.append(
                LeaveRequest(
                    leave_type=leave_type,
                    start_date=today + timedelta(days=start_offset),
                    end_date=today + timedelta(days=end_offset),
                    reason=reason,
                    status=status,
                    admin_comment=comment,
                )
            )
        db.session.add(employee)

    db.session.commit()
    current_app.logger.info("demo_data_seeded", extra={"outcome": f"{len(new_emails)} employees created"})
    click.echo(f"Created {len(new_emails)} demo employees and {len(new_emails) * 3} leave requests.")
    for email in new_emails:
        click.echo(email)
