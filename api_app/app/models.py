from datetime import datetime, timezone

from werkzeug.security import check_password_hash

from . import db


class Employee(db.Model):
    __table_args__ = (
        db.CheckConstraint("role IN ('Admin', 'Employee')", name="employee_role_valid"),
    )

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(254), nullable=False, unique=True, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="Employee")
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

    leave_requests = db.relationship("LeaveRequest", back_populates="employee", cascade="all, delete-orphan")

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def public_data(self):
        return {"id": self.id, "full_name": self.full_name, "email": self.email, "role": self.role}


class LeaveRequest(db.Model):
    __table_args__ = (
        db.CheckConstraint("status IN ('Pending', 'Approved', 'Rejected')", name="leave_status_valid"),
        db.CheckConstraint("end_date >= start_date", name="leave_date_range_valid"),
    )

    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employee.id"), nullable=False, index=True)
    leave_type = db.Column(db.String(80), nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    reason = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="Pending")
    admin_comment = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

    employee = db.relationship("Employee", back_populates="leave_requests")

    def public_data(self, include_employee=False):
        data = {
            "id": self.id,
            "employee_id": self.employee_id,
            "leave_type": self.leave_type,
            "start_date": self.start_date.isoformat(),
            "end_date": self.end_date.isoformat(),
            "reason": self.reason,
            "status": self.status,
            "admin_comment": self.admin_comment,
            "created_at": self.created_at.isoformat(),
        }
        if include_employee:
            data["employee_name"] = self.employee.full_name
        return data