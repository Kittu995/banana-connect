from flask import Blueprint, flash, g, redirect, render_template, request, url_for
from app.auth import role_required
from app.db import execute_db, query_all, query_one
from app.utils import STAGE_LABELS, TRACKING_STAGES_ORDER, create_notification

driver_bp = Blueprint("driver", __name__, url_prefix="/driver")


@driver_bp.route("/dashboard")
@role_required("driver")
def dashboard():
    drid = g.current_user["id"]

    assigned_trips = query_all(
        """
        SELECT t.*, o.order_code, o.requested_kg, l.variety, l.quality_grade,
               f.full_name AS farmer_name, f.mobile AS farmer_mobile,
               d.full_name AS dealer_name, d.mobile AS dealer_mobile, d.company_name
        FROM transport_trips t
        JOIN orders o ON o.id = t.order_id
        JOIN banana_listings l ON l.id = o.listing_id
        JOIN users f ON f.id = o.farmer_id
        JOIN users d ON d.id = o.dealer_id
        WHERE t.driver_id = %s
        ORDER BY t.updated_at DESC
        """,
        (drid,),
    )

    open_requests = query_all(
        """
        SELECT t.*, o.order_code, o.requested_kg, l.variety, l.quality_grade,
               f.full_name AS farmer_name, f.mobile AS farmer_mobile,
               d.full_name AS dealer_name, d.mobile AS dealer_mobile, d.company_name
        FROM transport_trips t
        JOIN orders o ON o.id = t.order_id
        JOIN banana_listings l ON l.id = o.listing_id
        JOIN users f ON f.id = o.farmer_id
        JOIN users d ON d.id = o.dealer_id
        WHERE t.driver_id IS NULL AND t.stage = 'pending_assignment'
        ORDER BY t.created_at DESC
        """
    )

    complaints = query_all(
        "SELECT * FROM complaints WHERE user_id = %s ORDER BY created_at DESC",
        (drid,),
    )

    return render_template(
        "driver/dashboard.html",
        assigned_trips=assigned_trips,
        open_requests=open_requests,
        complaints=complaints,
    )


@driver_bp.route("/trips/<int:trip_id>/accept", methods=["POST"])
@role_required("driver")
def accept_trip(trip_id):
    driver = g.current_user
    trip = query_one(
        """
        SELECT t.*, o.farmer_id, o.dealer_id, o.order_code, o.id AS ord_id
        FROM transport_trips t
        JOIN orders o ON o.id = t.order_id
        WHERE t.id = %s
        """,
        (trip_id,),
    )
    if not trip:
        flash("Transport request not found.", "danger")
        return redirect(url_for("driver.dashboard"))

    if trip["driver_id"] is not None and trip["driver_id"] != driver["id"]:
        flash("This trip is already assigned to another driver.", "warning")
        return redirect(url_for("driver.dashboard"))

    execute_db(
        """
        UPDATE transport_trips
        SET driver_id = %s,
            vehicle_number = %s,
            vehicle_type = COALESCE(%s, vehicle_type),
            driver_accepted = 1,
            stage = CASE WHEN stage = 'pending_assignment' THEN 'vehicle_assigned' ELSE stage END
        WHERE id = %s
        """,
        (driver["id"], driver["vehicle_number"], driver["vehicle_type"], trip_id),
    )

    execute_db("UPDATE orders SET status = 'in_transit' WHERE id = %s AND status = 'purchased'", (trip["ord_id"],))

    for uid in (trip["farmer_id"], trip["dealer_id"]):
        create_notification(
            uid,
            "Driver Accepted Pickup",
            f"Driver {driver['full_name']} ({driver['vehicle_number']}) accepted pickup for {trip['order_code']}.",
            url_for("tracking.view_trip", trip_code=trip["trip_code"]),
        )

    flash(f"Trip {trip['trip_code']} accepted! You can now start live GPS sharing and update stages.", "success")
    return redirect(url_for("driver.dashboard"))


@driver_bp.route("/trips/<int:trip_id>/stage", methods=["POST"])
@role_required("driver")
def update_stage(trip_id):
    new_stage = request.form.get("stage")
    if new_stage not in TRACKING_STAGES_ORDER:
        flash("Invalid transportation stage.", "danger")
        return redirect(url_for("driver.dashboard"))

    trip = query_one(
        """
        SELECT t.*, o.farmer_id, o.dealer_id, o.order_code, o.id AS ord_id
        FROM transport_trips t
        JOIN orders o ON o.id = t.order_id
        WHERE t.id = %s AND t.driver_id = %s
        """,
        (trip_id, g.current_user["id"]),
    )
    if not trip:
        flash("Assigned trip not found.", "danger")
        return redirect(url_for("driver.dashboard"))

    execute_db(
        "UPDATE transport_trips SET stage = %s, driver_accepted = 1 WHERE id = %s",
        (new_stage, trip_id),
    )

    if new_stage == "delivery_completed":
        execute_db("UPDATE orders SET status = 'completed' WHERE id = %s", (trip["ord_id"],))
    else:
        execute_db("UPDATE orders SET status = 'in_transit' WHERE id = %s AND status IN ('accepted', 'purchased')", (trip["ord_id"],))

    stage_text = STAGE_LABELS.get(new_stage, new_stage)
    for uid in (trip["farmer_id"], trip["dealer_id"]):
        create_notification(
            uid,
            f"Transport Update: {stage_text}",
            f"Trip {trip['trip_code']} ({trip['order_code']}) is now at stage: {stage_text}.",
            url_for("tracking.view_trip", trip_code=trip["trip_code"]),
        )

    flash(f"Trip stage updated to: {stage_text}.", "success")
    return redirect(url_for("driver.dashboard"))
