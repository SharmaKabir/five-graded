import hashlib
import json
from datetime import date

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from .. import cache, db
from ..models import Employee, LeaveRequest

leaves_bp = Blueprint("leaves", __name__)
EDITABLE_FIELDS = {"leave_type", "start_date", "end_date", "reason"}
VALID_STATUSES = {"Pending", "Approved", "Rejected"}


def _current_employee():
    try:
        employee_id = int(get_jwt_identity())
    except (TypeError, ValueError):
        return None
    employee = db.session.get(Employee, employee_id)
    if employee is None or not employee.is_active:
        return None
    return employee


def _parse_date(value, field):
    if not isinstance(value, str):
        return None, f"{field} must use YYYY-MM-DD format"
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        return None, f"{field} must use YYYY-MM-DD format"
    return parsed, None


def _validated_fields(payload, existing=None, require_all=False):
    if not isinstance(payload, dict):
        return None, "A JSON object is required"
    if "status" in payload or "admin_comment" in payload:
        return None, "Status and administrator comment cannot be changed here"
    unexpected = set(payload) - EDITABLE_FIELDS
    if unexpected:
        return None, "Unsupported field in request"
    if not payload:
        return None, "At least one editable field is required"

    values = {
        field: getattr(existing, field) if existing else None
        for field in EDITABLE_FIELDS
    }
    for field in EDITABLE_FIELDS:
        if field not in payload:
            if require_all:
                return None, f"{field} is required"
            continue
        value = payload[field]
        if field in {"start_date", "end_date"}:
            value, error = _parse_date(value, field)
            if error:
                return None, error
        elif not isinstance(value, str) or not value.strip():
            return None, f"{field} is required"
        elif field == "leave_type" and len(value.strip()) > 80:
            return None, "leave_type must be 80 characters or fewer"
        elif field == "reason" and len(value.strip()) > 2000:
            return None, "reason must be 2000 characters or fewer"
        elif field in {"leave_type", "reason"}:
            value = value.strip()
        values[field] = value

    if values["start_date"] and values["end_date"] and values["end_date"] < values["start_date"]:
        return None, "end_date must be on or after start_date"
    return values, None


def _scoped_request(employee, leave_id):
    leave = db.session.get(LeaveRequest, leave_id)
    if leave is None:
        return None
    if employee.role != "Admin" and leave.employee_id != employee.id:
        current_app.logger.warning(
            "leave_access_denied",
            extra={"actor_id": employee.id, "leave_id": leave.id, "outcome": "denied"},
        )
        return None
    return leave


def _invalidate_leave_cache():
    cache.clear()


@leaves_bp.get("")
@jwt_required()
def list_leaves():
    employee = _current_employee()
    if employee is None:
        return jsonify(error="Invalid or expired access token"), 401

    status = request.args.get("status")
    if status and status not in VALID_STATUSES:
        return jsonify(error="status must be Pending, Approved or Rejected"), 400
    employee_filter = request.args.get("employee_id") if employee.role == "Admin" else None
    if employee_filter:
        try:
            employee_filter = int(employee_filter)
        except ValueError:
            return jsonify(error="employee_id must be an integer"), 400
    start_filter = request.args.get("start_date")
    end_filter = request.args.get("end_date")
    parsed_filters = {}
    for name, value in (("start_date", start_filter), ("end_date", end_filter)):
        if value:
            parsed, error = _parse_date(value, name)
            if error:
                return jsonify(error=error), 400
            parsed_filters[name] = parsed
    if parsed_filters.get("start_date") and parsed_filters.get("end_date") and parsed_filters["end_date"] < parsed_filters["start_date"]:
        return jsonify(error="end_date filter must be on or after start_date"), 400

    cache_scope = {
        "role": employee.role,
        "actor": employee.id,
        "status": status,
        "employee_id": employee_filter,
        "start_date": start_filter,
        "end_date": end_filter,
    }
    digest = hashlib.sha256(json.dumps(cache_scope, sort_keys=True).encode()).hexdigest()
    cache_key = f"leaves:list:{digest}"
    cached = cache.get(cache_key)
    if cached is not None:
        return jsonify(leaves=cached, cached=True)

    query = LeaveRequest.query
    if employee.role != "Admin":
        query = query.filter_by(employee_id=employee.id)
    elif employee_filter is not None:
        query = query.filter_by(employee_id=employee_filter)
    if status:
        query = query.filter_by(status=status)
    if "start_date" in parsed_filters:
        query = query.filter(LeaveRequest.start_date >= parsed_filters["start_date"])
    if "end_date" in parsed_filters:
        query = query.filter(LeaveRequest.end_date <= parsed_filters["end_date"])
    records = query.order_by(LeaveRequest.created_at.desc(), LeaveRequest.id.desc()).all()
    data = [record.public_data(include_employee=employee.role == "Admin") for record in records]
    cache.set(cache_key, data, timeout=current_app.config["CACHE_DEFAULT_TIMEOUT"])
    return jsonify(leaves=data, cached=False)


@leaves_bp.post("")
@jwt_required()
def create_leave():
    employee = _current_employee()
    if employee is None:
        return jsonify(error="Invalid or expired access token"), 401
    if employee.role != "Employee":
        current_app.logger.warning("leave_create_denied", extra={"actor_id": employee.id, "outcome": "denied"})
        return jsonify(error="Only employees can create leave requests"), 403

    values, error = _validated_fields(request.get_json(silent=True), require_all=True)
    if error:
        return jsonify(error=error), 400
    leave = LeaveRequest(employee_id=employee.id, **values)
    db.session.add(leave)
    db.session.commit()
    _invalidate_leave_cache()
    current_app.logger.info("leave_created", extra={"actor_id": employee.id, "leave_id": leave.id})
    return jsonify(leave=leave.public_data()), 201


@leaves_bp.get("/<int:leave_id>")
@jwt_required()
def get_leave(leave_id):
    employee = _current_employee()
    if employee is None:
        return jsonify(error="Invalid or expired access token"), 401
    leave = _scoped_request(employee, leave_id)
    if leave is None:
        return jsonify(error="Leave request not found"), 404
    return jsonify(leave=leave.public_data(include_employee=employee.role == "Admin"))


@leaves_bp.route("/<int:leave_id>", methods=["PUT", "PATCH"])
@jwt_required()
def update_leave(leave_id):
    employee = _current_employee()
    if employee is None:
        return jsonify(error="Invalid or expired access token"), 401
    leave = _scoped_request(employee, leave_id)
    if leave is None:
        return jsonify(error="Leave request not found"), 404
    if employee.role != "Employee":
        return jsonify(error="Only the requesting employee can edit a leave request"), 403
    if leave.status != "Pending":
        return jsonify(error="Only pending requests can be edited"), 400

    values, error = _validated_fields(request.get_json(silent=True), existing=leave)
    if error:
        return jsonify(error=error), 400
    for field, value in values.items():
        setattr(leave, field, value)
    db.session.commit()
    _invalidate_leave_cache()
    current_app.logger.info("leave_updated", extra={"actor_id": employee.id, "leave_id": leave.id})
    return jsonify(leave=leave.public_data())


@leaves_bp.delete("/<int:leave_id>")
@jwt_required()
def delete_leave(leave_id):
    employee = _current_employee()
    if employee is None:
        return jsonify(error="Invalid or expired access token"), 401
    leave = _scoped_request(employee, leave_id)
    if leave is None:
        return jsonify(error="Leave request not found"), 404
    if employee.role != "Employee":
        return jsonify(error="Only the requesting employee can cancel a leave request"), 403
    if leave.status != "Pending":
        return jsonify(error="Only pending requests can be cancelled"), 400
    leave_id = leave.id
    db.session.delete(leave)
    db.session.commit()
    _invalidate_leave_cache()
    current_app.logger.info("leave_cancelled", extra={"actor_id": employee.id, "leave_id": leave_id})
    return jsonify(message="Leave request cancelled")


@leaves_bp.patch("/<int:leave_id>/decision")
@jwt_required()
def decide_leave(leave_id):
    employee = _current_employee()
    if employee is None:
        return jsonify(error="Invalid or expired access token"), 401
    if employee.role != "Admin":
        current_app.logger.warning(
            "leave_decision_denied",
            extra={"actor_id": employee.id, "leave_id": leave_id, "outcome": "denied"},
        )
        return jsonify(error="Administrator access required"), 403
    leave = db.session.get(LeaveRequest, leave_id)
    if leave is None:
        return jsonify(error="Leave request not found"), 404
    if leave.status != "Pending":
        return jsonify(error="Only pending requests can be decided"), 400
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or set(payload) - {"status", "admin_comment"}:
        return jsonify(error="A valid decision JSON object is required"), 400
    new_status = payload.get("status")
    if not isinstance(new_status, str) or new_status not in {"Approved", "Rejected"}:
        return jsonify(error="status must be Approved or Rejected"), 400
    comment = payload.get("admin_comment")
    if comment is not None and (not isinstance(comment, str) or len(comment) > 2000):
        return jsonify(error="admin_comment must be 2000 characters or fewer"), 400

    leave.status = new_status
    leave.admin_comment = comment.strip() if comment and comment.strip() else None
    db.session.commit()
    _invalidate_leave_cache()
    current_app.logger.info(
        "leave_decided",
        extra={"actor_id": employee.id, "leave_id": leave.id, "outcome": new_status.lower()},
    )
    return jsonify(leave=leave.public_data())