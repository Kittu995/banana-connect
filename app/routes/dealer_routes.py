from flask import Blueprint, flash, g, redirect, render_template, request, url_for
from app.auth import role_required
from app.db import execute_db, query_all, query_one
from app.utils import (
    calculate_payment_breakdown,
    create_notification,
    generate_code,
    parse_float_or_none,
)

dealer_bp = Blueprint("dealer", __name__, url_prefix="/dealer")


@dealer_bp.route("/dashboard")
@role_required("dealer")
def dashboard():
    did = g.current_user["id"]
    variety_filter = (request.args.get("variety") or "").strip()
    location_filter = (request.args.get("location") or "").strip()
    quality_filter = (request.args.get("quality") or "").strip()
    max_price = parse_float_or_none(request.args.get("max_price"))

    sql = """
        SELECT l.*, u.full_name AS farmer_name, u.mobile AS farmer_mobile
        FROM banana_listings l
        JOIN users u ON u.id = l.farmer_id
        WHERE l.status = 'available' AND l.available_kg > 0
    """
    params = []
    if variety_filter:
        sql += " AND l.variety LIKE %s"
        params.append(f"%{variety_filter}%")
    if location_filter:
        sql += " AND l.farm_location LIKE %s"
        params.append(f"%{location_filter}%")
    if quality_filter:
        sql += " AND l.quality_grade = %s"
        params.append(quality_filter)
    if max_price is not None and max_price > 0:
        sql += " AND l.expected_price_per_kg <= %s"
        params.append(max_price)

    sql += " ORDER BY l.created_at DESC"
    listings = query_all(sql, params)
    for item in listings:
        item["images"] = query_all(
            "SELECT * FROM listing_images WHERE listing_id = %s AND is_approved = 1 ORDER BY id ASC",
            (item["id"],),
        )

    orders = query_all(
        """
        SELECT o.*, l.variety, l.quality_grade, l.farm_location, l.farm_latitude, l.farm_longitude,
               f.full_name AS farmer_name, f.mobile AS farmer_mobile,
               p.id AS payment_id, p.receipt_number, p.payment_status, p.final_farmer_payment,
               t.id AS trip_id, t.trip_code, t.stage AS trip_stage, t.vehicle_number
        FROM orders o
        JOIN banana_listings l ON l.id = o.listing_id
        JOIN users f ON f.id = o.farmer_id
        LEFT JOIN payments p ON p.order_id = o.id
        LEFT JOIN transport_trips t ON t.order_id = o.id
        WHERE o.dealer_id = %s
        ORDER BY o.created_at DESC
        """,
        (did,),
    )

    market_prices = query_all(
        "SELECT * FROM market_prices ORDER BY effective_date DESC, updated_at DESC LIMIT 10"
    )
    complaints = query_all(
        "SELECT * FROM complaints WHERE user_id = %s ORDER BY created_at DESC",
        (did,),
    )

    return render_template(
        "dealer/dashboard.html",
        listings=listings,
        orders=orders,
        market_prices=market_prices,
        complaints=complaints,
        filters={
            "variety": variety_filter,
            "location": location_filter,
            "quality": quality_filter,
            "max_price": request.args.get("max_price", ""),
        },
    )


@dealer_bp.route("/offers", methods=["POST"])
@role_required("dealer")
def make_offer():
    listing_id = request.form.get("listing_id")
    requested_kg = parse_float_or_none(request.form.get("requested_kg"))
    price_val = parse_float_or_none(request.form.get("offered_price"))
    price_unit = request.form.get("price_unit", "kg")
    transport_charges = parse_float_or_none(request.form.get("transport_charges")) or 0.0
    transport_paid_by = request.form.get("transport_paid_by", "farmer")
    if transport_paid_by not in ("farmer", "dealer"):
        transport_paid_by = "farmer"
    other_deductions = parse_float_or_none(request.form.get("other_deductions")) or 0.0
    export_destination = (request.form.get("export_destination") or "").strip() or None
    dest_lat = parse_float_or_none(request.form.get("dest_latitude"))
    dest_lng = parse_float_or_none(request.form.get("dest_longitude"))
    requested_vehicle_type = (request.form.get("requested_vehicle_type") or "").strip() or None
    dealer_notes = (request.form.get("dealer_notes") or "").strip() or None

    listing = query_one("SELECT * FROM banana_listings WHERE id = %s AND status = 'available'", (listing_id,))
    if not listing:
        flash("Selected banana listing is no longer available.", "danger")
        return redirect(url_for("dealer.dashboard"))

    if not requested_kg or requested_kg <= 0 or requested_kg > float(listing["available_kg"]):
        flash(f"Please enter a valid quantity up to {listing['available_kg']} kg.", "danger")
        return redirect(url_for("dealer.dashboard"))

    if not price_val or price_val <= 0:
        flash("Please enter a valid offered price.", "danger")
        return redirect(url_for("dealer.dashboard"))

    offered_price_per_kg = price_val / 1000.0 if price_unit == "tonne" else price_val

    breakdown = calculate_payment_breakdown(
        quantity_kg=requested_kg,
        price_per_kg=offered_price_per_kg,
        transport_charges=transport_charges,
        transport_paid_by=transport_paid_by,
        other_deductions=other_deductions,
    )

    order_code = generate_code("ORD")
    execute_db(
        """
        INSERT INTO orders
        (order_code, listing_id, farmer_id, dealer_id, requested_kg, offered_price_per_kg,
         gross_amount, transport_charges, transport_paid_by, other_deductions,
         farmer_net_amount, export_destination, dest_latitude, dest_longitude,
         requested_vehicle_type, dealer_notes)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            order_code,
            listing["id"],
            listing["farmer_id"],
            g.current_user["id"],
            breakdown["quantity_kg"],
            breakdown["price_per_kg"],
            breakdown["total_banana_amount"],
            breakdown["transportation_charges"],
            breakdown["transport_paid_by"],
            breakdown["other_deductions"],
            breakdown["final_farmer_payment"],
            export_destination,
            dest_lat,
            dest_lng,
            requested_vehicle_type,
            dealer_notes,
        ),
    )

    create_notification(
        listing["farmer_id"],
        "New Purchase Offer Received",
        f"{g.current_user.get('company_name') or g.current_user['full_name']} offered INR {breakdown['price_per_kg']}/kg for {breakdown['quantity_kg']} kg of {listing['variety']} ({order_code}).",
        url_for("farmer.dashboard"),
    )

    flash(f"Offer {order_code} sent to the farmer!", "success")
    return redirect(url_for("dealer.dashboard"))


@dealer_bp.route("/orders/<int:order_id>/confirm-purchase", methods=["POST"])
@role_required("dealer")
def confirm_purchase_and_arrange_transport(order_id):
    order = query_one(
        """
        SELECT o.*, l.farm_location, l.farm_latitude, l.farm_longitude, l.variety
        FROM orders o
        JOIN banana_listings l ON l.id = o.listing_id
        WHERE o.id = %s AND o.dealer_id = %s
        """,
        (order_id, g.current_user["id"]),
    )
    if not order or order["status"] != "accepted":
        flash("Order must be accepted by the farmer before confirming purchase and transport.", "warning")
        return redirect(url_for("dealer.dashboard"))

    vehicle_type = (request.form.get("vehicle_type") or order["requested_vehicle_type"] or "Mini Truck").strip()
    delivery_location = (request.form.get("export_destination") or order["export_destination"] or "").strip()
    dest_lat = parse_float_or_none(request.form.get("dest_latitude")) or order["dest_latitude"]
    dest_lng = parse_float_or_none(request.form.get("dest_longitude")) or order["dest_longitude"]

    if not delivery_location:
        flash("Please specify the export warehouse or port destination.", "danger")
        return redirect(url_for("dealer.dashboard"))

    execute_db(
        """
        UPDATE orders
        SET status = 'purchased', requested_vehicle_type = %s, export_destination = %s,
            dest_latitude = %s, dest_longitude = %s
        WHERE id = %s
        """,
        (vehicle_type, delivery_location, dest_lat, dest_lng, order_id),
    )

    existing_trip = query_one("SELECT id FROM transport_trips WHERE order_id = %s", (order_id,))
    if not existing_trip:
        trip_code = generate_code("TRP")
        execute_db(
            """
            INSERT INTO transport_trips
            (trip_code, order_id, vehicle_type, pickup_location, pickup_latitude, pickup_longitude,
             delivery_location, delivery_latitude, delivery_longitude, stage)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'pending_assignment')
            """,
            (
                trip_code,
                order_id,
                vehicle_type,
                order["farm_location"],
                order["farm_latitude"],
                order["farm_longitude"],
                delivery_location,
                dest_lat,
                dest_lng,
            ),
        )

    # Notify admins and active drivers about new pickup request
    admins_and_drivers = query_all(
        "SELECT id, role FROM users WHERE role IN ('admin', 'driver') AND is_active = 1"
    )
    for u in admins_and_drivers:
        target = url_for("admin.dashboard") if u["role"] == "admin" else url_for("driver.dashboard")
        create_notification(
            u["id"],
            "New Banana Pickup Request",
            f"Order {order['order_code']} ({order['requested_kg']} kg {order['variety']}) needs a {vehicle_type} from {order['farm_location']} to {delivery_location}.",
            target,
        )

    create_notification(
        order["farmer_id"],
        "Purchase Confirmed & Transport Requested",
        f"Dealer confirmed purchase for {order['order_code']} and requested a {vehicle_type} for pickup.",
        url_for("farmer.dashboard"),
    )

    flash("Purchase confirmed and vehicle pickup request created!", "success")
    return redirect(url_for("dealer.dashboard"))
