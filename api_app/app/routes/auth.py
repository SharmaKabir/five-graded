from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import create_access_token, get_jwt_identity, jwt_required
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash

from .. import db
from ..models import Employee

auth_bp = Blueprint("auth", __name__)


def _validated_account(payload, role):
    if not isinstance(payload, dict):
        return None, "Account details are required"
    name = payload.get("full_name")
    email = payload.get("email")
    password = payload.get("password")
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 120:
        return None, "Enter a name of up to 120 characters"
    if not isinstance(email, str):
        return None, "Enter a valid email address"
    email = email.strip().lower()
    if len(email) > 254 or email.count("@") != 1 or not email.split("@")[0] or "." not in email.rsplit("@", 1)[-1]:
        return None, "Enter a valid email address"
    if not isinstance(password, str) or not password:
        return None, "Password is required"
    return Employee(full_name=name.strip(), email=email, password_hash=generate_password_hash(password), role=role), None


@auth_bp.post("/setup")
def setup():
    if Employee.query.first() is not None:
        return jsonify(error="Initial setup has already been completed"), 409
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="A JSON object is required"), 400
    admin, error = _validated_account(payload.get("admin"), "Admin")
    if error:
        return jsonify(error=f"Admin account: {error}"), 400
    employee, error = _validated_account(payload.get("employee"), "Employee")
    if error:
        return jsonify(error=f"Employee account: {error}"), 400
    if admin.email == employee.email:
        return jsonify(error="Admin and employee accounts must use different email addresses"), 400
    db.session.add_all([admin, employee])
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify(error="Initial setup has already been completed"), 409
    current_app.logger.info("initial_accounts_created", extra={"actor_id": admin.id, "outcome": "admin_and_employee"})
    return jsonify(admin=admin.public_data(), employee=employee.public_data()), 201


@auth_bp.post("/signup")
def signup():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="A JSON object is required"), 400
    name = payload.get("full_name")
    email = payload.get("email")
    password = payload.get("password")
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 120:
        return jsonify(error="Enter a name of up to 120 characters"), 400
    if not isinstance(email, str):
        return jsonify(error="Enter a valid email address"), 400
    email = email.strip().lower()
    if len(email) > 254 or email.count("@") != 1 or not email.split("@")[0] or "." not in email.rsplit("@", 1)[-1]:
        return jsonify(error="Enter a valid email address"), 400
    if not isinstance(password, str) or not password:
        return jsonify(error="Password is required"), 400
    if Employee.query.filter_by(email=email).first():
        return jsonify(error="An account with that email already exists"), 409

    employee = Employee(full_name=name.strip(), email=email, password_hash=generate_password_hash(password), role="Employee")
    db.session.add(employee)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify(error="An account with that email already exists"), 409
    current_app.logger.info("account_created", extra={"actor_id": employee.id, "outcome": "employee"})
    return jsonify(user=employee.public_data()), 201


@auth_bp.post("/login")
def login():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="A JSON object is required"), 400
    email = payload.get("email")
    password = payload.get("password")
    if not isinstance(email, str) or not isinstance(password, str) or not email.strip() or not password:
        return jsonify(error="Email and password are required"), 400

    employee = Employee.query.filter_by(email=email.strip().lower()).first()
    if not employee or not employee.is_active or not employee.check_password(password):
        current_app.logger.warning("login_failed", extra={"outcome": "denied"})
        return jsonify(error="Invalid email or password"), 401

    token = create_access_token(
        identity=str(employee.id),
        additional_claims={"role": employee.role},
    )
    current_app.logger.info("login_succeeded", extra={"actor_id": employee.id, "outcome": "success"})
    return jsonify(access_token=token, user=employee.public_data()), 200


@auth_bp.get("/me")
@jwt_required()
def current_user():
    try:
        employee_id = int(get_jwt_identity())
    except (TypeError, ValueError):
        return jsonify(error="Invalid access token"), 401
    employee = db.session.get(Employee, employee_id)
    if employee is None or not employee.is_active:
        return jsonify(error="Invalid or expired access token"), 401
    return jsonify(user=employee.public_data())