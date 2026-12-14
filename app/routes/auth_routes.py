from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for
from app.auth import dashboard_route_for_role, hash_password, verify_password
from app.db import execute_db, query_one
from app.utils import parse_float_or_none

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if g.current_user:
        return redirect(url_for(dashboard_route_for_role(g.current_user["role"])))

    selected_role = request.args.get("role", "farmer")
    if selected_role not in ("farmer", "dealer", "driver"):
        selected_role = "farmer"

    if request.method == "POST":
        role = request.form.get("role", "farmer")
        if role not in ("farmer", "dealer", "driver"):
            flash("Invalid account role selected.", "danger")
            return redirect(url_for("auth.register"))

        full_name = (request.form.get("full_name") or "").strip()
        mobile = (request.form.get("mobile") or "").strip()
        password = request.form.get("password") or ""
        confirm_password = request.form.get("confirm_password") or ""
        location_text = (request.form.get("location_text") or "").strip() or None
        latitude = parse_float_or_none(request.form.get("latitude"))
        longitude = parse_float_or_none(request.form.get("longitude"))
        company_name = (request.form.get("company_name") or "").strip() or None
        vehicle_number = (request.form.get("vehicle_number") or "").strip().upper() or None
        vehicle_type = (request.form.get("vehicle_type") or "").strip() or None

        if not full_name or not mobile or len(password) < 6:
            flash("Name, mobile number, and a password (min 6 characters) are required.", "danger")
            return render_template("register.html", selected_role=role)

        if password != confirm_password:
            flash("Passwords do not match.", "danger")
            return render_template("register.html", selected_role=role)

        if role == "driver" and not vehicle_number:
            flash("Drivers must enter their vehicle number.", "danger")
            return render_template("register.html", selected_role=role)

        existing = query_one("SELECT id FROM users WHERE mobile = %s", (mobile,))
        if existing:
            flash("This mobile number is already registered. Please log in.", "warning")
            return redirect(url_for("auth.login"))

        user_id = execute_db(
            """
            INSERT INTO users
            (role, full_name, mobile, password_hash, location_text, latitude, longitude,
             company_name, vehicle_number, vehicle_type, preferred_lang)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                role,
                full_name,
                mobile,
                hash_password(password),
                location_text,
                latitude,
                longitude,
                company_name,
                vehicle_number,
                vehicle_type,
                session.get("lang", "en"),
            ),
        )

        session["user_id"] = user_id
        flash("Registration successful! Welcome to Banana Connect.", "success")
        return redirect(url_for(dashboard_route_for_role(role)))

    return render_template("register.html", selected_role=selected_role)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if g.current_user:
        return redirect(url_for(dashboard_route_for_role(g.current_user["role"])))

    if request.method == "POST":
        mobile = (request.form.get("mobile") or "").strip()
        password = request.form.get("password") or ""

        user = query_one("SELECT * FROM users WHERE mobile = %s", (mobile,))
        if not user or not verify_password(user["password_hash"], password):
            flash("Invalid mobile number or password.", "danger")
            return render_template("login.html")

        if not user["is_active"]:
            flash("Your account has been deactivated by Admin.", "danger")
            return render_template("login.html")

        session["user_id"] = user["id"]
        session["lang"] = user["preferred_lang"] or "en"
        flash(f"Welcome back, {user['full_name']}!", "success")
        return redirect(url_for(dashboard_route_for_role(user["role"])))

    return render_template("login.html")


@auth_bp.route("/admin-setup", methods=["GET", "POST"])
def admin_setup():
    """Allow creating the very first Admin account only when zero admins exist in MySQL."""
    existing_admin = query_one("SELECT id FROM users WHERE role = 'admin' LIMIT 1")
    if existing_admin:
        flash("Admin account already exists. Please log in.", "info")
        return redirect(url_for("auth.login"))

    if request.method == "POST":
        full_name = (request.form.get("full_name") or "").strip()
        mobile = (request.form.get("mobile") or "").strip()
        password = request.form.get("password") or ""
        confirm_password = request.form.get("confirm_password") or ""

        if not full_name or not mobile or len(password) < 8:
            flash("Admin name, mobile number, and password (min 8 characters) are required.", "danger")
            return render_template("admin_setup.html")

        if password != confirm_password:
            flash("Passwords do not match.", "danger")
            return render_template("admin_setup.html")

        existing = query_one("SELECT id FROM users WHERE mobile = %s", (mobile,))
        if existing:
            flash("That mobile number is already registered under another account.", "danger")
            return render_template("admin_setup.html")

        admin_id = execute_db(
            """
            INSERT INTO users (role, full_name, mobile, password_hash, is_verified, preferred_lang)
            VALUES ('admin', %s, %s, %s, 1, %s)
            """,
            (full_name, mobile, hash_password(password), session.get("lang", "en")),
        )
        session["user_id"] = admin_id
        flash("Initial Admin account created successfully!", "success")
        return redirect(url_for("admin.dashboard"))

    return render_template("admin_setup.html")


@auth_bp.route("/logout", methods=["POST"])
def logout():
    lang = session.get("lang", "en")
    session.clear()
    session["lang"] = lang
    flash("You have been logged out securely.", "info")
    return redirect(url_for("main.index"))
