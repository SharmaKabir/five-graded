from functools import wraps

import requests
from flask import Blueprint, abort, current_app, jsonify, redirect, render_template, request, session, url_for

ui_bp = Blueprint("ui", __name__)
proxy_bp = Blueprint("client_api", __name__)


def api_request(method, path, *, token=None, json_data=None, params=None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return requests.request(
        method,
        f"{current_app.config['API_BASE_URL'].rstrip('/')}{path}",
        headers=headers,
        json=json_data,
        params=params,
        timeout=5,
    )


def _is_client_api():
    return request.path.startswith("/client-api/")


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("access_token") or not session.get("user"):
            if _is_client_api():
                return jsonify(error="Authentication required", login_required=True), 401
            return redirect(url_for("ui.login"))
        return view(*args, **kwargs)

    return wrapped


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if session["user"].get("role") != "Admin":
            if _is_client_api():
                return jsonify(error="Administrator access required"), 403
            abort(403)
        return view(*args, **kwargs)

    return wrapped


def _upstream_response(method, path, *, json_data=None, params=None, needs_session=True):
    token = session.get("access_token") if needs_session else None
    try:
        response = api_request(method, path, token=token, json_data=json_data, params=params)
    except requests.RequestException:
        current_app.logger.error("api_request_failed", extra={"outcome": "unavailable"})
        return jsonify(error="The leave service is unavailable"), 503

    try:
        payload = response.json()
    except ValueError:
        payload = {"error": "The leave service returned an invalid response"}
    if response.status_code == 401 and needs_session:
        actor_id = session.get("user", {}).get("id")
        session.clear()
        current_app.logger.warning("client_session_expired", extra={"actor_id": actor_id, "outcome": "expired"})
        return jsonify(error="Your session has expired. Please sign in again.", login_required=True), 401
    return jsonify(payload), response.status_code


@ui_bp.get("/")
def index():
    if not session.get("user"):
        return redirect(url_for("ui.login"))
    target = "ui.admin_dashboard" if session["user"].get("role") == "Admin" else "ui.employee_dashboard"
    return redirect(url_for(target))


@ui_bp.get("/login")
def login():
    if session.get("user"):
        return redirect(url_for("ui.index"))
    return render_template("login.html")


@ui_bp.get("/dashboard")
@login_required
def employee_dashboard():
    if session["user"].get("role") == "Admin":
        return redirect(url_for("ui.admin_dashboard"))
    return render_template("dashboard.html", user=session["user"])


@ui_bp.get("/signup")
def signup():
    if session.get("user"):
        return redirect(url_for("ui.index"))
    return render_template("signup.html")


@ui_bp.get("/setup")
def setup():
    if session.get("user"):
        return redirect(url_for("ui.index"))
    return render_template("setup.html")


@ui_bp.get("/admin")
@admin_required
def admin_dashboard():
    return render_template("admin.html", user=session["user"])


@ui_bp.post("/client-api/login")
def proxy_login():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="Email and password are required"), 400
    try:
        response = api_request("POST", "/api/auth/login", json_data=payload)
    except requests.RequestException:
        current_app.logger.error("api_login_request_failed", extra={"outcome": "unavailable"})
        return jsonify(error="The leave service is unavailable"), 503
    try:
        result = response.json()
    except ValueError:
        return jsonify(error="The leave service returned an invalid response"), 502
    if response.status_code != 200:
        current_app.logger.warning("client_login_failed", extra={"outcome": "denied"})
        return jsonify(error=result.get("error", "Invalid email or password")), response.status_code
    if not result.get("access_token") or not isinstance(result.get("user"), dict):
        return jsonify(error="The leave service returned an invalid response"), 502

    session.clear()
    session["access_token"] = result["access_token"]
    session["user"] = result["user"]
    current_app.session_interface.regenerate(session)
    current_app.logger.info("client_login_succeeded", extra={"actor_id": result["user"].get("id"), "outcome": "success"})
    return jsonify(user=result["user"])


@proxy_bp.post("/signup")
def proxy_signup():
    return _upstream_response("POST", "/api/auth/signup", json_data=request.get_json(silent=True), needs_session=False)


@proxy_bp.post("/setup")
def proxy_setup():
    return _upstream_response("POST", "/api/auth/setup", json_data=request.get_json(silent=True), needs_session=False)


@proxy_bp.post("/logout")
def proxy_logout():
    actor_id = session.get("user", {}).get("id")
    session.clear()
    current_app.logger.info("client_logout", extra={"actor_id": actor_id, "outcome": "success"})
    return jsonify(message="Signed out")


@proxy_bp.get("/auth/me")
@login_required
def proxy_me():
    return _upstream_response("GET", "/api/auth/me")


@proxy_bp.get("/leaves")
@login_required
def proxy_list_leaves():
    return _upstream_response("GET", "/api/leaves", params=request.args.to_dict())


@proxy_bp.post("/leaves")
@login_required
def proxy_create_leave():
    return _upstream_response("POST", "/api/leaves", json_data=request.get_json(silent=True))


@proxy_bp.get("/leaves/<int:leave_id>")
@login_required
def proxy_get_leave(leave_id):
    return _upstream_response("GET", f"/api/leaves/{leave_id}")


@proxy_bp.route("/leaves/<int:leave_id>", methods=["PUT", "PATCH"])
@login_required
def proxy_update_leave(leave_id):
    return _upstream_response(request.method, f"/api/leaves/{leave_id}", json_data=request.get_json(silent=True))


@proxy_bp.delete("/leaves/<int:leave_id>")
@login_required
def proxy_delete_leave(leave_id):
    return _upstream_response("DELETE", f"/api/leaves/{leave_id}")


@proxy_bp.patch("/leaves/<int:leave_id>/decision")
@admin_required
def proxy_decide_leave(leave_id):
    return _upstream_response(
        "PATCH",
        f"/api/leaves/{leave_id}/decision",
        json_data=request.get_json(silent=True),
    )