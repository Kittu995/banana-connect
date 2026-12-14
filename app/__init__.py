import os
import pymysql
from flask import Flask, g, render_template, session
from app.config import Config
from app.db import close_db, query_all, query_one
from app.auth import get_csrf_token, get_current_user, validate_csrf
from app.utils import STAGE_LABELS, TRACKING_STAGES_ORDER, clean_phone, whatsapp_link


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    app.teardown_appcontext(close_db)

    @app.before_request
    def load_user_and_protect_csrf():
        from flask import abort, jsonify, request

        g.current_user = None
        try:
            g.current_user = get_current_user()
        except Exception:
            # Allows friendly error page if MySQL is not initialized yet
            g.current_user = None

        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            if not validate_csrf():
                if request.path.startswith("/api/"):
                    return jsonify({"error": "Invalid or missing CSRF token"}), 400
                abort(400, description="Invalid or missing CSRF token.")

    @app.context_processor
    def inject_globals():
        user = getattr(g, "current_user", None)
        unread_notifications = []
        unread_count = 0
        if user:
            try:
                unread_notifications = query_all(
                    """
                    SELECT id, title, message, link_url, is_read, created_at
                    FROM notifications
                    WHERE user_id = %s
                    ORDER BY created_at DESC
                    LIMIT 10
                    """,
                    (user["id"],),
                )
                row = query_one(
                    "SELECT COUNT(*) AS cnt FROM notifications WHERE user_id = %s AND is_read = 0",
                    (user["id"],),
                )
                unread_count = row["cnt"] if row else 0
            except Exception:
                unread_notifications = []
                unread_count = 0

        lang = session.get("lang") or (user["preferred_lang"] if user else "en")
        return {
            "current_user": user,
            "csrf_token": get_csrf_token(),
            "current_lang": lang,
            "google_maps_api_key": app.config.get("GOOGLE_MAPS_API_KEY", ""),
            "notifications": unread_notifications,
            "unread_count": unread_count,
            "stage_labels": STAGE_LABELS,
            "tracking_stages_order": TRACKING_STAGES_ORDER,
            "whatsapp_link": whatsapp_link,
            "clean_phone": clean_phone,
        }

    @app.errorhandler(400)
    def bad_request(e):
        return render_template("error.html", code=400, message=getattr(e, "description", "Bad request.")), 400

    @app.errorhandler(403)
    def forbidden(e):
        return render_template("error.html", code=403, message="You do not have permission to access this page."), 403

    @app.errorhandler(404)
    def not_found(e):
        return render_template("error.html", code=404, message="The requested page could not be found."), 404

    @app.errorhandler(pymysql.MySQLError)
    def mysql_error(e):
        return (
            render_template(
                "error.html",
                code="MySQL",
                message=(
                    f"Database connection error: {e}. "
                    "Please make sure .env exists with your correct MYSQL_USER and MYSQL_PASSWORD, "
                    "MySQL Server is running, and you have run 'python -m scripts.init_db'."
                ),
            ),
            500,
        )

    from app.routes.main import main_bp
    from app.routes.auth_routes import auth_bp
    from app.routes.farmer_routes import farmer_bp
    from app.routes.dealer_routes import dealer_bp
    from app.routes.driver_routes import driver_bp
    from app.routes.tracking_routes import tracking_bp
    from app.routes.payment_routes import payment_bp
    from app.routes.admin_routes import admin_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(farmer_bp)
    app.register_blueprint(dealer_bp)
    app.register_blueprint(driver_bp)
    app.register_blueprint(tracking_bp)
    app.register_blueprint(payment_bp)
    app.register_blueprint(admin_bp)

    return app
