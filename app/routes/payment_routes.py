from flask import Blueprint, Response, abort, g, jsonify, render_template, request
from app.auth import login_required
from app.db import query_all, query_one
from app.utils import build_payment_receipt_pdf, calculate_payment_breakdown, parse_float_or_none

payment_bp = Blueprint("payment", __name__)


@payment_bp.route("/calculator")
def calculator():
    market_prices = []
    payments = []
    try:
        market_prices = query_all(
            "SELECT * FROM market_prices ORDER BY effective_date DESC, updated_at DESC"
        )
        if g.current_user:
            user = g.current_user
            if user["role"] == "farmer":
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
                    (user["id"],),
                )
            elif user["role"] == "dealer":
                payments = query_all(
                    """
                    SELECT p.*, o.order_code, l.variety, f.full_name AS farmer_name
                    FROM payments p
                    JOIN orders o ON o.id = p.order_id
                    JOIN banana_listings l ON l.id = o.listing_id
                    JOIN users f ON f.id = p.farmer_id
                    WHERE p.dealer_id = %s
                    ORDER BY p.created_at DESC
                    """,
                    (user["id"],),
                )
            elif user["role"] == "admin":
                payments = query_all(
                    """
                    SELECT p.*, o.order_code, l.variety,
                           f.full_name AS farmer_name, d.full_name AS dealer_name, d.company_name
                    FROM payments p
                    JOIN orders o ON o.id = p.order_id
                    JOIN banana_listings l ON l.id = o.listing_id
                    JOIN users f ON f.id = p.farmer_id
                    JOIN users d ON d.id = p.dealer_id
                    ORDER BY p.created_at DESC
                    """
                )
    except Exception:
        pass

    return render_template(
        "calculator.html",
        market_prices=market_prices,
        payments=payments,
    )


@payment_bp.route("/api/market-prices")
def api_market_prices():
    rows = query_all(
        "SELECT id, variety, quality_grade, market_name, price_per_kg, price_per_tonne, verified_source, effective_date, updated_at FROM market_prices ORDER BY effective_date DESC, updated_at DESC"
    )
    return jsonify(
        [
            {
                **r,
                "price_per_kg": float(r["price_per_kg"]),
                "price_per_tonne": float(r["price_per_tonne"]),
                "effective_date": str(r["effective_date"]),
                "updated_at": str(r["updated_at"]),
            }
            for r in rows
        ]
    )


@payment_bp.route("/api/calculate-payment", methods=["POST"])
def api_calculate_payment():
    data = request.get_json(silent=True) or request.form
    qty = parse_float_or_none(data.get("quantity_kg")) or 0.0
    price = parse_float_or_none(data.get("price_per_kg")) or 0.0
    transport = parse_float_or_none(data.get("transport_charges")) or 0.0
    paid_by = data.get("transport_paid_by", "farmer")
    if paid_by not in ("farmer", "dealer"):
        paid_by = "farmer"
    deductions = parse_float_or_none(data.get("other_deductions")) or 0.0

    return jsonify(
        calculate_payment_breakdown(
            quantity_kg=qty,
            price_per_kg=price,
            transport_charges=transport,
            transport_paid_by=paid_by,
            other_deductions=deductions,
        )
    )


def _get_authorized_payment(payment_id: int):
    payment = query_one(
        """
        SELECT p.*, o.order_code, o.export_destination,
               l.variety, l.quality_grade, l.farm_location,
               f.full_name AS farmer_name, f.mobile AS farmer_mobile,
               d.full_name AS dealer_name, d.mobile AS dealer_mobile, d.company_name
        FROM payments p
        JOIN orders o ON o.id = p.order_id
        JOIN banana_listings l ON l.id = o.listing_id
        JOIN users f ON f.id = p.farmer_id
        JOIN users d ON d.id = p.dealer_id
        WHERE p.id = %s
        """,
        (payment_id,),
    )
    if not payment:
        abort(404)
    user = g.current_user
    if user["role"] != "admin" and user["id"] not in (payment["farmer_id"], payment["dealer_id"]):
        abort(403)
    return payment


@payment_bp.route("/payments/<int:payment_id>/receipt")
@login_required
def view_receipt(payment_id):
    payment = _get_authorized_payment(payment_id)
    return render_template("receipt.html", payment=payment)


@payment_bp.route("/payments/<int:payment_id>/receipt.pdf")
@login_required
def download_receipt_pdf(payment_id):
    payment = _get_authorized_payment(payment_id)
    pdf_bytes = build_payment_receipt_pdf(payment)
    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename=BananaConnect_{payment['receipt_number']}.pdf"
        },
    )
