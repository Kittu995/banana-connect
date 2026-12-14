from flask import Blueprint, flash, g, redirect, render_template, request, url_for
from app.auth import role_required
from app.db import execute_db, query_all, query_one
from app.utils import calculate_payment_breakdown, create_notification, parse_float_or_none

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.route("/dashboard")
@role_required("admin")
def dashboard():
    stats = {
        "farmers": query_one("SELECT COUNT(*) AS c FROM users WHERE role='farmer'")["c"],
        "dealers": query_one("SELECT COUNT(*) AS c FROM users WHERE role='dealer'")["c"],
        "drivers": query_one("SELECT COUNT(*) AS c FROM users WHERE role='driver'")["c"],
        "total_orders": query_one("SELECT COUNT(*) AS c FROM orders")["c"],
        "total_kg_traded": float(
            query_one(
                "SELECT COALESCE(SUM(requested_kg), 0) AS s FROM orders WHERE status IN ('accepted','purchased','in_transit','completed')"
            )["s"]
            or 0
        ),
        "total_gmv": float(
            query_one(
                "SELECT COALESCE(SUM(gross_amount), 0) AS s FROM orders WHERE status IN ('accepted','purchased','in_transit','completed')"
            )["s"]
            or 0
        ),
        "completed_payouts": float(
            query_one(
                "SELECT COALESCE(SUM(final_farmer_payment), 0) AS s FROM payments WHERE payment_status='completed'"
            )["s"]
            or 0
        ),
        "pending_payouts": float(
            query_one(
                "SELECT COALESCE(SUM(final_farmer_payment), 0) AS s FROM payments WHERE payment_status IN ('pending','partially_paid')"
            )["s"]
            or 0
        ),
        "open_complaints": query_one("SELECT COUNT(*) AS c FROM complaints WHERE status != 'resolved'")["c"],
    }

    users = query_all(
        "SELECT id, role, full_name, mobile, location_text, company_name, vehicle_number, vehicle_type, is_active, is_verified, created_at FROM users WHERE role != 'admin' ORDER BY created_at DESC"
    )
    drivers = [u for u in users if u["role"] == "driver" and u["is_active"]]

    listing_images = query_all(
        """
        SELECT li.*, l.variety, l.quality_grade, l.farm_location, u.full_name AS farmer_name
        FROM listing_images li
        JOIN banana_listings l ON l.id = li.listing_id
        JOIN users u ON u.id = l.farmer_id
        ORDER BY li.uploaded_at DESC
        """
    )

    market_prices = query_all(
        "SELECT * FROM market_prices ORDER BY effective_date DESC, updated_at DESC"
    )

    orders = query_all(
        """
        SELECT o.*, l.variety, l.quality_grade, l.farm_location,
               f.full_name AS farmer_name, f.mobile AS farmer_mobile,
               d.full_name AS dealer_name, d.company_name,
               t.id AS trip_id, t.trip_code, t.stage AS trip_stage, t.driver_id, t.vehicle_number
        FROM orders o
        JOIN banana_listings l ON l.id = o.listing_id
        JOIN users f ON f.id = o.farmer_id
        JOIN users d ON d.id = o.dealer_id
        LEFT JOIN transport_trips t ON t.order_id = o.id
        ORDER BY o.created_at DESC
        """
    )

    trips = query_all(
        """
        SELECT t.*, o.order_code, o.requested_kg, l.variety,
               f.full_name AS farmer_name, f.mobile AS farmer_mobile,
               d.full_name AS dealer_name, d.company_name,
               dr.full_name AS driver_name, dr.mobile AS driver_mobile
        FROM transport_trips t
        JOIN orders o ON o.id = t.order_id
        JOIN banana_listings l ON l.id = o.listing_id
        JOIN users f ON f.id = o.farmer_id
        JOIN users d ON d.id = o.dealer_id
        LEFT JOIN users dr ON dr.id = t.driver_id
        ORDER BY t.updated_at DESC
        """
    )

    payments = query_all(
        """
        SELECT p.*, o.order_code, l.variety,
               f.full_name AS farmer_name, f.mobile AS farmer_mobile,
               d.full_name AS dealer_name, d.company_name
        FROM payments p
        JOIN orders o ON o.id = p.order_id
        JOIN banana_listings l ON l.id = o.listing_id
        JOIN users f ON f.id = p.farmer_id
        JOIN users d ON d.id = p.dealer_id
        ORDER BY p.created_at DESC
        """
    )

    complaints = query_all(
        """
        SELECT c.*, u.full_name, u.mobile, u.role
        FROM complaints c
        JOIN users u ON u.id = c.user_id
        ORDER BY c.created_at DESC
        """
    )

    return render_template(
        "admin/dashboard.html",
        stats=stats,
        users=users,
        drivers=drivers,
        listing_images=listing_images,
        market_prices=market_prices,
        orders=orders,
        trips=trips,
        payments=payments,
        complaints=complaints,
    )


@admin_bp.route("/users/<int:user_id>/toggle", methods=["POST"])
@role_required("admin")
def toggle_user(user_id):
    action = request.form.get("action")
    user = query_one("SELECT * FROM users WHERE id = %s AND role != 'admin'", (user_id,))
    if not user:
        flash("User not found.", "danger")
        return redirect(url_for("admin.dashboard"))

    if action == "toggle_active":
        new_val = 0 if user["is_active"] else 1
        execute_db("UPDATE users SET is_active = %s WHERE id = %s", (new_val, user_id))
        flash(f"Updated active status for {user['full_name']}.", "success")
    elif action == "toggle_verify":
        new_val = 0 if user["is_verified"] else 1
        execute_db("UPDATE users SET is_verified = %s WHERE id = %s", (new_val, user_id))
        flash(f"Updated verification status for {user['full_name']}.", "success")

    return redirect(url_for("admin.dashboard"))


@admin_bp.route("/images/<int:image_id>/moderate", methods=["POST"])
@role_required("admin")
def moderate_image(image_id):
    action = request.form.get("action")
    if action == "toggle":
        img = query_one("SELECT * FROM listing_images WHERE id = %s", (image_id,))
        if img:
            new_val = 0 if img["is_approved"] else 1
            execute_db("UPDATE listing_images SET is_approved = %s WHERE id = %s", (new_val, image_id))
            flash("Image visibility updated.", "success")
    elif action == "delete":
        execute_db("DELETE FROM listing_images WHERE id = %s", (image_id,))
        flash("Image deleted.", "info")
    return redirect(url_for("admin.dashboard"))


@admin_bp.route("/market-prices", methods=["POST"])
@role_required("admin")
def save_market_price():
    variety = (request.form.get("variety") or "").strip()
    quality_grade = (request.form.get("quality_grade") or "").strip()
    market_name = (request.form.get("market_name") or "").strip()
    price_per_kg = parse_float_or_none(request.form.get("price_per_kg"))
    verified_source = (request.form.get("verified_source") or "").strip()
    effective_date = (request.form.get("effective_date") or "").strip()

    if not variety or not quality_grade or not market_name or not price_per_kg or price_per_kg <= 0 or not verified_source or not effective_date:
        flash("All market price fields including verified source and effective date are required.", "danger")
        return redirect(url_for("admin.dashboard"))

    price_per_tonne = round(price_per_kg * 1000.0, 2)
    execute_db(
        """
        INSERT INTO market_prices
        (variety, quality_grade, market_name, price_per_kg, price_per_tonne, verified_source, updated_by, effective_date)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            variety,
            quality_grade,
            market_name,
            round(price_per_kg, 2),
            price_per_tonne,
            verified_source,
            g.current_user["id"],
            effective_date,
        ),
    )
    flash(f"Market price published for {variety} ({market_name}).", "success")
    return redirect(url_for("admin.dashboard"))


@admin_bp.route("/market-prices/<int:price_id>/delete", methods=["POST"])
@role_required("admin")
def delete_market_price(price_id):
    execute_db("DELETE FROM market_prices WHERE id = %s", (price_id,))
    flash("Market price entry removed.", "info")
    return redirect(url_for("admin.dashboard"))


@admin_bp.route("/trips/<int:trip_id>/assign", methods=["POST"])
@role_required("admin")
def assign_driver(trip_id):
    driver_id = request.form.get("driver_id")
    driver = query_one("SELECT * FROM users WHERE id = %s AND role = 'driver' AND is_active = 1", (driver_id,))
    trip = query_one(
        """
        SELECT t.*, o.farmer_id, o.dealer_id, o.order_code
        FROM transport_trips t
        JOIN orders o ON o.id = t.order_id
        WHERE t.id = %s
        """,
        (trip_id,),
    )
    if not driver or not trip:
        flash("Valid trip and active driver are required.", "danger")
        return redirect(url_for("admin.dashboard"))

    execute_db(
        """
        UPDATE transport_trips
        SET driver_id = %s,
            vehicle_number = %s,
            vehicle_type = COALESCE(%s, vehicle_type),
            stage = 'vehicle_assigned',
            assigned_by = %s
        WHERE id = %s
        """,
        (driver["id"], driver["vehicle_number"], driver["vehicle_type"], g.current_user["id"], trip_id),
    )

    create_notification(
        driver["id"],
        "New Pickup Assigned",
        f"Admin assigned trip {trip['trip_code']} ({trip['order_code']}) from {trip['pickup_location']} to {trip['delivery_location']}.",
        url_for("driver.dashboard"),
    )
    for uid in (trip["farmer_id"], trip["dealer_id"]):
        create_notification(
            uid,
            "Vehicle Assigned for Pickup",
            f"Vehicle {driver['vehicle_number']} (Driver: {driver['full_name']}) has been assigned to {trip['order_code']}.",
            url_for("tracking.view_trip", trip_code=trip["trip_code"]),
        )

    flash(f"Assigned {driver['full_name']} ({driver['vehicle_number']}) to {trip['trip_code']}.", "success")
    return redirect(url_for("admin.dashboard"))


@admin_bp.route("/payments/<int:payment_id>/update", methods=["POST"])
@role_required("admin")
def update_payment(payment_id):
    payment = query_one("SELECT * FROM payments WHERE id = %s", (payment_id,))
    if not payment:
        flash("Payment record not found.", "danger")
        return redirect(url_for("admin.dashboard"))

    transport_charges = parse_float_or_none(request.form.get("transportation_charges"))
    if transport_charges is None:
        transport_charges = float(payment["transportation_charges"])
    transport_paid_by = request.form.get("transport_paid_by", payment["transport_paid_by"])
    if transport_paid_by not in ("farmer", "dealer"):
        transport_paid_by = "farmer"
    other_deductions = parse_float_or_none(request.form.get("other_deductions"))
    if other_deductions is None:
        other_deductions = float(payment["other_deductions"])
    payment_status = request.form.get("payment_status", payment["payment_status"])
    if payment_status not in ("pending", "partially_paid", "completed"):
        payment_status = "pending"
    payment_method = (request.form.get("payment_method") or "").strip() or None
    transaction_ref = (request.form.get("transaction_ref") or "").strip() or None

    breakdown = calculate_payment_breakdown(
        quantity_kg=payment["quantity_kg"],
        price_per_kg=payment["agreed_price_per_kg"],
        transport_charges=transport_charges,
        transport_paid_by=transport_paid_by,
        other_deductions=other_deductions,
    )

    execute_db(
        """
        UPDATE payments
        SET transportation_charges = %s,
            transport_paid_by = %s,
            other_deductions = %s,
            final_farmer_payment = %s,
            payment_status = %s,
            payment_method = %s,
            transaction_ref = %s,
            paid_at = CASE WHEN %s = 'completed' AND paid_at IS NULL THEN NOW() ELSE paid_at END
        WHERE id = %s
        """,
        (
            breakdown["transportation_charges"],
            breakdown["transport_paid_by"],
            breakdown["other_deductions"],
            breakdown["final_farmer_payment"],
            payment_status,
            payment_method,
            transaction_ref,
            payment_status,
            payment_id,
        ),
    )

    create_notification(
        payment["farmer_id"],
        "Payment Record Updated",
        f"Receipt {payment['receipt_number']} status is now '{payment_status.replace('_', ' ').title()}' (Net: INR {breakdown['final_farmer_payment']:,.2f}).",
        url_for("payment.view_receipt", payment_id=payment_id),
    )

    flash(f"Payment {payment['receipt_number']} updated.", "success")
    return redirect(url_for("admin.dashboard"))


@admin_bp.route("/complaints/<int:complaint_id>/resolve", methods=["POST"])
@role_required("admin")
def handle_complaint(complaint_id):
    complaint = query_one("SELECT * FROM complaints WHERE id = %s", (complaint_id,))
    if not complaint:
        flash("Complaint not found.", "danger")
        return redirect(url_for("admin.dashboard"))

    status = request.form.get("status", "resolved")
    if status not in ("open", "in_progress", "resolved"):
        status = "resolved"
    admin_response = (request.form.get("admin_response") or "").strip() or None

    execute_db(
        """
        UPDATE complaints
        SET status = %s, admin_response = %s, handled_by = %s
        WHERE id = %s
        """,
        (status, admin_response, g.current_user["id"], complaint_id),
    )

    create_notification(
        complaint["user_id"],
        "Complaint Status Updated",
        f"Your complaint '{complaint['subject']}' is now {status.replace('_', ' ')}.",
        url_for("main.my_dashboard"),
    )
    flash("Complaint updated.", "success")
    return redirect(url_for("admin.dashboard"))
