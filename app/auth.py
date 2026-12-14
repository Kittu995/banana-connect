import secrets
from functools import wraps
from flask import abort, flash, jsonify, redirect, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash
from app.db import query_one


def hash_password(password: str) -> str:
    return generate_password_hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    return check_password_hash(password_hash, password)


def get_csrf_token() -> str:
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(24)
    return session["csrf_token"]


def validate_csrf() -> bool:
    expected = session.get("csrf_token")
    if not expected:
        return False
    submitted = (
        request.form.get("csrf_token")
        or request.headers.get("X-CSRF-Token")
        or (request.get_json(silent=True) or {}).get("csrf_token")
    )
    return bool(submitted and secrets.compare_digest(str(expected), str(submitted)))


def get_current_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    user = query_one("SELECT * FROM users WHERE id = %s", (user_id,))
    if not user or not user["is_active"]:
        session.clear()
        return None
    return user


def login_required(view_func):
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        user = get_current_user()
        if not user:
            if request.path.startswith("/api/"):
                return jsonify({"error": "Authentication required"}), 401
            flash("Please log in to continue.", "warning")
            return redirect(url_for("auth.login"))
        return view_func(*args, **kwargs)

    return wrapped


def role_required(*roles):
    def decorator(view_func):
        @wraps(view_func)
        def wrapped(*args, **kwargs):
            user = get_current_user()
            if not user:
                if request.path.startswith("/api/"):
                    return jsonify({"error": "Authentication required"}), 401
                flash("Please log in to continue.", "warning")
                return redirect(url_for("auth.login"))
            if user["role"] not in roles:
                if request.path.startswith("/api/"):
                    return jsonify({"error": "Access denied for your role"}), 403
                abort(403)
            return view_func(*args, **kwargs)

        return wrapped

    return decorator


def dashboard_route_for_role(role: str) -> str:
    mapping = {
        "farmer": "farmer.dashboard",
        "dealer": "dealer.dashboard",
        "driver": "driver.dashboard",
        "admin": "admin.dashboard",
    }
    return mapping.get(role, "main.index")
