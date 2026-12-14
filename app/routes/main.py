from flask import Blueprint, flash, g, jsonify, redirect, render_template, request, session, url_for
from app.auth import dashboard_route_for_role, login_required
from app.db import execute_db, query_all, query_one

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
def index():
    db_error = None
    market_prices = []
    featured_listings = []
    stats = {"farmers": 0, "dealers": 0, "drivers": 0, "listings": 0}
    has_admin = True

    try:
        market_prices = query_all(
            """
            SELECT * FROM market_prices
            ORDER BY effective_date DESC, updated_at DESC
            LIMIT 8
            """
        )
        featured_listings = query_all(
            """
            SELECT l.*, u.full_name AS farmer_name, u.mobile AS farmer_mobile,
                   (SELECT image_path FROM listing_images li
                    WHERE li.listing_id = l.id AND li.is_approved = 1
                    ORDER BY li.id ASC LIMIT 1) AS cover_image
            FROM banana_listings l
            JOIN users u ON u.id = l.farmer_id
            WHERE l.status = 'available' AND l.available_kg > 0
            ORDER BY l.created_at DESC
            LIMIT 6
            """
        )
        stats["farmers"] = query_one("SELECT COUNT(*) AS c FROM users WHERE role='farmer' AND is_active=1")["c"]
        stats["dealers"] = query_one("SELECT COUNT(*) AS c FROM users WHERE role='dealer' AND is_active=1")["c"]
        stats["drivers"] = query_one("SELECT COUNT(*) AS c FROM users WHERE role='driver' AND is_active=1")["c"]
        stats["listings"] = query_one("SELECT COUNT(*) AS c FROM banana_listings WHERE status='available'")["c"]
        admin_cnt = query_one("SELECT COUNT(*) AS c FROM users WHERE role='admin'")["c"]
        has_admin = admin_cnt > 0
    except Exception as exc:
        db_error = str(exc)

    return render_template(
        "index.html",
        market_prices=market_prices,
        featured_listings=featured_listings,
        stats=stats,
        db_error=db_error,
        has_admin=has_admin,
    )


@main_bp.route("/dashboard")
@login_required
def my_dashboard():
    return redirect(url_for(dashboard_route_for_role(g.current_user["role"])))


@main_bp.route("/language/<lang>")
def set_language(lang):
    if lang not in ("en", "te", "hi"):
        lang = "en"
    session["lang"] = lang
    if g.current_user:
        try:
            execute_db("UPDATE users SET preferred_lang = %s WHERE id = %s", (lang, g.current_user["id"]))
        except Exception:
            pass
    return redirect(request.referrer or url_for("main.index"))


@main_bp.route("/notifications/read", methods=["POST"])
@login_required
def mark_notifications_read():
    execute_db(
        "UPDATE notifications SET is_read = 1 WHERE user_id = %s",
        (g.current_user["id"],),
    )
    if request.headers.get("X-Requested-With") == "fetch":
        return jsonify({"ok": True})
    return redirect(request.referrer or url_for("main.index"))


@main_bp.route("/complaints", methods=["POST"])
@login_required
def submit_complaint():
    subject = (request.form.get("subject") or "").strip()
    message = (request.form.get("message") or "").strip()
    order_id = request.form.get("order_id") or None

    if not subject or not message:
        flash("Please enter both a subject and details for your complaint.", "danger")
        return redirect(request.referrer or url_for("main.my_dashboard"))

    execute_db(
        """
        INSERT INTO complaints (user_id, order_id, subject, message)
        VALUES (%s, %s, %s, %s)
        """,
        (g.current_user["id"], int(order_id) if order_id else None, subject, message),
    )
    flash("Your complaint has been submitted to the Admin team.", "success")
    return redirect(request.referrer or url_for("main.my_dashboard"))
