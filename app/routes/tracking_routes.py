from flask import Blueprint, g, jsonify, render_template, request
from app.auth import login_required, role_required
from app.db import execute_db, query_all, query_one
from app.utils import STAGE_LABELS, estimate_eta_minutes, haversine_km, parse_float_or_none

tracking_bp = Blueprint("tracking", __name__)


def _serialize_trip(trip):
    if not trip:
        return None
    target_lat = None
    target_lng = None
    target_label = trip["delivery_location"]

    if trip["stage"] in ("pending_assignment", "vehicle_assigned", "travelling_to_farm"):
        target_lat = trip["pickup_latitude"]
        target_lng = trip["pickup_longitude"]
        target_label = trip["pickup_location"]
    else:
        target_lat = trip["delivery_latitude"]
        target_lng = trip["delivery_longitude"]
        target_label = trip["delivery_location"]

    dist_km = haversine_km(
        trip["current_latitude"],
        trip["current_longitude"],
        target_lat,
        target_lng,
    )
    eta_min = estimate_eta_minutes(dist_km) if trip["stage"] != "delivery_completed" else 0

    return {
        "id": trip["id"],
        "trip_code": trip["trip_code"],
        "order_code": trip["order_code"],
        "variety": trip["variety"],
        "requested_kg": float(trip["requested_kg"]),
        "vehicle_number": trip["vehicle_number"] or "Pending assignment",
        "vehicle_type": trip["vehicle_type"] or "-",
        "driver_name": trip["driver_name"] or "Not assigned yet",
        "driver_mobile": trip["driver_mobile"] or "",
        "farmer_name": trip["farmer_name"],
        "farmer_mobile": trip["farmer_mobile"],
        "pickup_location": trip["pickup_location"],
        "pickup_latitude": float(trip["pickup_latitude"]) if trip["pickup_latitude"] is not None else None,
        "pickup_longitude": float(trip["pickup_longitude"]) if trip["pickup_longitude"] is not None else None,
        "delivery_location": trip["delivery_location"],
        "delivery_latitude": float(trip["delivery_latitude"]) if trip["delivery_latitude"] is not None else None,
        "delivery_longitude": float(trip["delivery_longitude"]) if trip["delivery_longitude"] is not None else None,
        "current_latitude": float(trip["current_latitude"]) if trip["current_latitude"] is not None else None,
        "current_longitude": float(trip["current_longitude"]) if trip["current_longitude"] is not None else None,
        "gps_accuracy_m": float(trip["gps_accuracy_m"]) if trip["gps_accuracy_m"] is not None else None,
        "last_gps_at": str(trip["last_gps_at"]) if trip["last_gps_at"] else None,
        "stage": trip["stage"],
        "stage_label": STAGE_LABELS.get(trip["stage"], trip["stage"]),
        "target_label": target_label,
        "distance_remaining_km": dist_km,
        "eta_minutes": eta_min,
    }


def _fetch_trip_query(where_clause, params):
    return query_one(
        f"""
        SELECT t.*, o.order_code, o.requested_kg, o.farmer_id, o.dealer_id,
               l.variety,
               f.full_name AS farmer_name, f.mobile AS farmer_mobile,
               dr.full_name AS driver_name, dr.mobile AS driver_mobile
        FROM transport_trips t
        JOIN orders o ON o.id = t.order_id
        JOIN banana_listings l ON l.id = o.listing_id
        JOIN users f ON f.id = o.farmer_id
        LEFT JOIN users dr ON dr.id = t.driver_id
        WHERE {where_clause}
        """,
        params,
    )


def _user_can_view_trip(user, trip):
    if user["role"] == "admin":
        return True
    return user["id"] in (trip["farmer_id"], trip["dealer_id"], trip["driver_id"])


@tracking_bp.route("/tracking")
@tracking_bp.route("/tracking/<trip_code>")
@login_required
def view_trip(trip_code=None):
    user = g.current_user
    if user["role"] == "admin":
        trips = query_all(
            """
            SELECT t.id, t.trip_code, t.stage, t.vehicle_number, o.order_code, l.variety
            FROM transport_trips t
            JOIN orders o ON o.id = t.order_id
            JOIN banana_listings l ON l.id = o.listing_id
            ORDER BY t.updated_at DESC
            """
        )
    else:
        trips = query_all(
            """
            SELECT t.id, t.trip_code, t.stage, t.vehicle_number, o.order_code, l.variety
            FROM transport_trips t
            JOIN orders o ON o.id = t.order_id
            JOIN banana_listings l ON l.id = o.listing_id
            WHERE o.farmer_id = %s OR o.dealer_id = %s OR t.driver_id = %s
            ORDER BY t.updated_at DESC
            """,
            (user["id"], user["id"], user["id"]),
        )

    selected_trip = None
    if trip_code:
        raw = _fetch_trip_query("t.trip_code = %s", (trip_code,))
        if raw and _user_can_view_trip(user, raw):
            selected_trip = _serialize_trip(raw)
    elif trips:
        raw = _fetch_trip_query("t.id = %s", (trips[0]["id"],))
        if raw:
            selected_trip = _serialize_trip(raw)

    return render_template("tracking.html", trips=trips, selected_trip=selected_trip)


@tracking_bp.route("/api/tracking/<int:trip_id>", methods=["GET"])
@login_required
def api_get_trip(trip_id):
    raw = _fetch_trip_query("t.id = %s", (trip_id,))
    if not raw:
        return jsonify({"error": "Trip not found"}), 404
    if not _user_can_view_trip(g.current_user, raw):
        return jsonify({"error": "Forbidden"}), 403

    breadcrumbs = query_all(
        """
        SELECT latitude, longitude, accuracy_m, recorded_at
        FROM trip_gps_logs
        WHERE trip_id = %s
        ORDER BY recorded_at ASC
        LIMIT 200
        """,
        (trip_id,),
    )
    data = _serialize_trip(raw)
    data["breadcrumbs"] = [
        {
            "lat": float(b["latitude"]),
            "lng": float(b["longitude"]),
            "accuracy_m": float(b["accuracy_m"]) if b["accuracy_m"] is not None else None,
            "recorded_at": str(b["recorded_at"]),
        }
        for b in breadcrumbs
    ]
    return jsonify(data)


@tracking_bp.route("/api/tracking/<int:trip_id>/location", methods=["POST"])
@role_required("driver")
def api_update_location(trip_id):
    trip = query_one(
        "SELECT * FROM transport_trips WHERE id = %s AND driver_id = %s",
        (trip_id, g.current_user["id"]),
    )
    if not trip:
        return jsonify({"error": "Assigned trip not found"}), 404

    payload = request.get_json(silent=True) or request.form
    lat = parse_float_or_none(payload.get("latitude"))
    lng = parse_float_or_none(payload.get("longitude"))
    acc = parse_float_or_none(payload.get("accuracy"))
    spd = parse_float_or_none(payload.get("speed"))

    if lat is None or lng is None or not (-90 <= lat <= 90) or not (-180 <= lng <= 180):
        return jsonify({"error": "Valid GPS latitude and longitude are required"}), 400

    execute_db(
        """
        UPDATE transport_trips
        SET current_latitude = %s,
            current_longitude = %s,
            gps_accuracy_m = %s,
            last_gps_at = NOW()
        WHERE id = %s
        """,
        (round(lat, 7), round(lng, 7), acc, trip_id),
    )

    execute_db(
        """
        INSERT INTO trip_gps_logs (trip_id, latitude, longitude, accuracy_m, speed_mps)
        VALUES (%s, %s, %s, %s, %s)
        """,
        (trip_id, round(lat, 7), round(lng, 7), acc, spd),
    )

    return jsonify({"ok": True, "latitude": lat, "longitude": lng})
