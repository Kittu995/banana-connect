from flask import Blueprint, flash, g, redirect, render_template, request, url_for
from app.auth import role_required
from app.db import execute_db, query_all, query_one
from app.utils import (
    calculate_payment_breakdown,
    create_notification,
    generate_code,
    parse_float_or_none,
    save_uploaded_image,
)

farmer_bp = Blueprint("farmer", __name__, url_prefix="/farmer")


@farmer_bp.route("/dashboard")
@role_required("farmer")
def dashboard():
    fid = g.current_user["id"]

    listings = query_all(
        """
        SELECT l.*
        FROM banana_listings l
        WHERE l.farmer_id = %s AND l.status != 'removed'
        ORDER BY l.created_at DESC
        """,
        (fid,),
    )
    for item in listings:
        item["images"] = query_all(
            "SELECT * FROM listing_images WHERE listing_id = %s ORDER BY id ASC",
            (item["id"],),
        )

    market_prices = query_all(
        "SELECT * FROM market_prices ORDER BY effective_date DESC, updated_at DESC"
    )

    offers = query_all(
        """
        SELECT o.*, l.variety, l.quality_grade, l.farm_location,
               d.full_name AS dealer_name, d.mobile AS dealer_mobile, d.company_name
        FROM orders o
        JOIN banana_listings l ON l.id = o.listing_id
        JOIN users d ON d.id = o.dealer_id
        WHERE o.farmer_id = %s
        ORDER BY o.created_at DESC
        """,
        (fid,),
    )

    payments = query_all(
        """
        SELECT p.*, o.order_code, l.variety, d.full_name AS dealer_name, d.company_name
        FROM payments p
        JOIN orders o ON o.id = p.order_id
        JOIN banana_listings l ON l.id = o.listing_id
        JOIN users d ON d.id = p.dealer_id
        WHERE p.farmer_id = %s
        ORDER BY p.created_at DESC
        """,
        (fid,),
    )

    earned_row = query_one(
        "SELECT COALESCE(SUM(final_farmer_payment), 0) AS total FROM payments WHERE farmer_id = %s AND payment_status = 'completed'",
        (fid,),
    )
    pending_row = query_one(
        "SELECT COALESCE(SUM(final_farmer_payment), 0) AS total FROM payments WHERE farmer_id = %s AND payment_status IN ('pending', 'partially_paid')",
        (fid,),
    )

    trips = query_all(
        """
        SELECT t.*, o.order_code, l.variety, o.requested_kg,
               dr.full_name AS driver_name, dr.mobile AS driver_mobile
        FROM transport_trips t
        JOIN orders o ON o.id = t.order_id
        JOIN banana_listings l ON l.id = o.listing_id
        LEFT JOIN users dr ON dr.id = t.driver_id
        WHERE o.farmer_id = %s
        ORDER BY t.updated_at DESC
        """,
        (fid,),
    )

    complaints = query_all(
        "SELECT * FROM complaints WHERE user_id = %s ORDER BY created_at DESC",
        (fid,),
    )

    return render_template(
        "farmer/dashboard.html",
        listings=listings,
        market_prices=market_prices,
        offers=offers,
        payments=payments,
        total_earned=float(earned_row["total"] or 0),
        total_pending=float(pending_row["total"] or 0),
        trips=trips,
        complaints=complaints,
    )


@farmer_bp.route("/listings", methods=["POST"])
@role_required("farmer")
def create_listing():
    variety = (request.form.get("variety") or "").strip()
    quality_grade = (request.form.get("quality_grade") or "").strip()
    qty_val = parse_float_or_none(request.form.get("quantity_value"))
    qty_unit = request.form.get("quantity_unit", "kg")
    price_val = parse_float_or_none(request.form.get("price_value"))
    price_unit = request.form.get("price_unit", "kg")
    harvest_date = (request.form.get("harvest_date") or "").strip()
    farm_location = (request.form.get("farm_location") or "").strip()
    farm_lat = parse_float_or_none(request.form.get("farm_latitude"))
    farm_lng = parse_float_or_none(request.form.get("farm_longitude"))
    description = (request.form.get("description") or "").strip() or None

    if not variety or not quality_grade or not qty_val or qty_val <= 0 or not price_val or price_val <= 0 or not harvest_date or not farm_location:
        flash("Please fill in variety, quality, positive quantity, expected price, harvest date, and farm location.", "danger")
        return redirect(url_for("farmer.dashboard"))

    quantity_kg = qty_val * 1000.0 if qty_unit == "tonne" else qty_val
    price_per_kg = price_val / 1000.0 if price_unit == "tonne" else price_val

    listing_id = execute_db(
        """
        INSERT INTO banana_listings
        (farmer_id, variety, quality_grade, quantity_kg, available_kg,
         expected_price_per_kg, harvest_date, farm_location, farm_latitude, farm_longitude, description)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            g.current_user["id"],
            variety,
            quality_grade,
            round(quantity_kg, 2),
            round(quantity_kg, 2),
            round(price_per_kg, 2),
            harvest_date,
            farm_location,
            farm_lat,
            farm_lng,
            description,
        ),
    )

    uploaded_count = 0
    for file_item in request.files.getlist("images"):
        saved_rel = save_uploaded_image(file_item)
        if saved_rel:
            execute_db(
                "INSERT INTO listing_images (listing_id, image_path) VALUES (%s, %s)",
                (listing_id, saved_rel),
            )
            uploaded_count += 1

    flash(f"Banana listing published with {uploaded_count} photo(s).", "success")
    return redirect(url_for("farmer.dashboard"))


@farmer_bp.route("/listings/<int:listing_id>/delete", methods=["POST"])
@role_required("farmer")
def delete_listing(listing_id):
    listing = query_one(
        "SELECT * FROM banana_listings WHERE id = %s AND farmer_id = %s",
        (listing_id, g.current_user["id"]),
    )
    if not listing:
        flash("Listing not found.", "danger")
        return redirect(url_for("farmer.dashboard"))

    active_orders = query_one(
        "SELECT COUNT(*) AS cnt FROM orders WHERE listing_id = %s AND status IN ('accepted', 'purchased', 'in_transit')",
        (listing_id,),
    )
    if active_orders and active_orders["cnt"] > 0:
        flash("Cannot remove listing while confirmed or active orders exist.", "warning")
        return redirect(url_for("farmer.dashboard"))

    execute_db("UPDATE banana_listings SET status = 'removed' WHERE id = %s", (listing_id,))
    flash("Listing removed.", "info")
    return redirect(url_for("farmer.dashboard"))


@farmer_bp.route("/offers/<int:order_id>/respond", methods=["POST"])
@role_required("farmer")
def respond_offer(order_id):
    action = request.form.get("action")
    order = query_one(
        """
        SELECT o.*, l.available_kg, l.variety
        FROM orders o
        JOIN banana_listings l ON l.id = o.listing_id
        WHERE o.id = %s AND o.farmer_id = %s
        """,
        (order_id, g.current_user["id"]),
    )
    if not order or order["status"] != "offer_pending":
        flash("Offer is no longer pending.", "warning")
        return redirect(url_for("farmer.dashboard"))

    if action == "reject":
        execute_db("UPDATE orders SET status = 'rejected' WHERE id = %s", (order_id,))
        create_notification(
            order["dealer_id"],
            "Offer Declined",
            f"Farmer declined your offer ({order['order_code']}) for {order['variety']}.",
            url_for("dealer.dashboard"),
        )
        flash("Offer rejected.", "info")
        return redirect(url_for("farmer.dashboard"))

    if action == "accept":
        if float(order["requested_kg"]) > float(order["available_kg"]):
            flash("Insufficient available banana quantity remaining for this listing.", "danger")
            return redirect(url_for("farmer.dashboard"))

        new_available = max(0.0, float(order["available_kg"]) - float(order["requested_kg"]))
        new_listing_status = "sold" if new_available <= 0 else "available"

        breakdown = calculate_payment_breakdown(
            quantity_kg=order["requested_kg"],
            price_per_kg=order["offered_price_per_kg"],
            transport_charges=order["transport_charges"],
            transport_paid_by=order["transport_paid_by"],
            other_deductions=order["other_deductions"],
        )

        execute_db("UPDATE orders SET status = 'accepted' WHERE id = %s", (order_id,))
        execute_db(
            "UPDATE banana_listings SET available_kg = %s, status = %s WHERE id = %s",
            (round(new_available, 2), new_listing_status, order["listing_id"]),
        )

        existing_payment = query_one("SELECT id FROM payments WHERE order_id = %s", (order_id,))
        if not existing_payment:
            execute_db(
                """
                INSERT INTO payments
                (receipt_number, order_id, farmer_id, dealer_id, quantity_kg,
                 agreed_price_per_kg, price_per_tonne, total_banana_amount,
                 transportation_charges, transport_paid_by, other_deductions, final_farmer_payment)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    generate_code("RCP"),
                    order_id,
                    order["farmer_id"],
                    order["dealer_id"],
                    breakdown["quantity_kg"],
                    breakdown["price_per_kg"],
                    breakdown["price_per_tonne"],
                    breakdown["total_banana_amount"],
                    breakdown["transportation_charges"],
                    breakdown["transport_paid_by"],
                    breakdown["other_deductions"],
                    breakdown["final_farmer_payment"],
                ),
            )

        create_notification(
            order["dealer_id"],
            "Offer Accepted!",
            f"Farmer accepted your offer {order['order_code']} ({order['requested_kg']} kg {order['variety']}). Please confirm purchase & arrange pickup.",
            url_for("dealer.dashboard"),
        )
        flash("Offer accepted! Dealer has been notified to confirm purchase and arrange transport.", "success")
        return redirect(url_for("farmer.dashboard"))

    flash("Invalid response action.", "danger")
    return redirect(url_for("farmer.dashboard"))
