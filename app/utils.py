import math
import os
import re
import uuid
from decimal import Decimal, ROUND_HALF_UP
from io import BytesIO
from flask import current_app
from fpdf import FPDF
from werkzeug.utils import secure_filename
from app.db import execute_db


STAGE_LABELS = {
    "pending_assignment": "Pending Vehicle Assignment",
    "vehicle_assigned": "Vehicle assigned",
    "travelling_to_farm": "Vehicle travelling to farm",
    "bananas_collected": "Bananas collected",
    "travelling_to_warehouse": "Travelling to export warehouse",
    "reached_warehouse": "Reached warehouse or port",
    "delivery_completed": "Delivery completed",
}

TRACKING_STAGES_ORDER = [
    "vehicle_assigned",
    "travelling_to_farm",
    "bananas_collected",
    "travelling_to_warehouse",
    "reached_warehouse",
    "delivery_completed",
]


def allowed_file(filename: str) -> bool:
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower()
        in current_app.config["ALLOWED_EXTENSIONS"]
    )


def save_uploaded_image(file_storage) -> str | None:
    if not file_storage or not file_storage.filename:
        return None
    if not allowed_file(file_storage.filename):
        return None
    os.makedirs(current_app.config["UPLOAD_FOLDER"], exist_ok=True)
    safe_name = secure_filename(file_storage.filename)
    ext = safe_name.rsplit(".", 1)[1].lower()
    unique_name = f"{uuid.uuid4().hex}.{ext}"
    dest = os.path.join(current_app.config["UPLOAD_FOLDER"], unique_name)
    file_storage.save(dest)
    return f"uploads/bananas/{unique_name}"


def clean_phone(mobile: str) -> str:
    digits = re.sub(r"[^\d+]", "", mobile or "")
    return digits


def whatsapp_link(mobile: str, message: str = "") -> str:
    digits = re.sub(r"\D", "", mobile or "")
    if len(digits) == 10:
        digits = "91" + digits
    from urllib.parse import quote

    return f"https://wa.me/{digits}?text={quote(message)}"


def round_money(value) -> Decimal:
    return Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def calculate_payment_breakdown(
    quantity_kg,
    price_per_kg,
    transport_charges=0,
    transport_paid_by="farmer",
    other_deductions=0,
):
    qty = Decimal(str(quantity_kg or 0))
    unit_price = Decimal(str(price_per_kg or 0))
    transport = Decimal(str(transport_charges or 0))
    deductions = Decimal(str(other_deductions or 0))

    price_per_tonne = round_money(unit_price * Decimal("1000"))
    total_banana_amount = round_money(qty * unit_price)
    transport_deduction = transport if transport_paid_by == "farmer" else Decimal("0.00")
    final_farmer_payment = max(
        Decimal("0.00"),
        round_money(total_banana_amount - transport_deduction - deductions),
    )

    return {
        "quantity_kg": float(round_money(qty)),
        "quantity_tonnes": float((qty / Decimal("1000")).quantize(Decimal("0.001"))),
        "price_per_kg": float(round_money(unit_price)),
        "price_per_tonne": float(price_per_tonne),
        "total_banana_amount": float(total_banana_amount),
        "transportation_charges": float(round_money(transport)),
        "transport_paid_by": transport_paid_by,
        "other_deductions": float(round_money(deductions)),
        "final_farmer_payment": float(final_farmer_payment),
    }


def haversine_km(lat1, lon1, lat2, lon2):
    """Calculate real great-circle distance in km between two valid GPS points."""
    if None in (lat1, lon1, lat2, lon2):
        return None
    r = 6371.0
    p1 = math.radians(float(lat1))
    p2 = math.radians(float(lat2))
    dp = math.radians(float(lat2) - float(lat1))
    dl = math.radians(float(lon2) - float(lon1))
    a = (
        math.sin(dp / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return round(r * c, 2)


def estimate_eta_minutes(distance_km, avg_speed_kmh=40.0):
    if distance_km is None:
        return None
    if distance_km <= 0.05:
        return 0
    return max(1, round((distance_km / avg_speed_kmh) * 60))


def create_notification(user_id: int, title: str, message: str, link_url: str = None):
    execute_db(
        """
        INSERT INTO notifications (user_id, title, message, link_url)
        VALUES (%s, %s, %s, %s)
        """,
        (user_id, title, message, link_url),
    )


def generate_code(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8].upper()}"


def parse_float_or_none(val):
    if val is None or str(val).strip() == "":
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def build_payment_receipt_pdf(payment: dict) -> bytes:
    """Generate a downloadable PDF receipt for a payment record."""
    pdf = FPDF()
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=15)

    # Header band
    pdf.set_fill_color(27, 94, 32)  # Deep green
    pdf.rect(0, 0, 210, 34, style="F")
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 18)
    pdf.set_xy(14, 9)
    pdf.cell(0, 8, "Banana Connect - Farmer to Export Market", ln=True)
    pdf.set_font("Helvetica", "", 11)
    pdf.set_x(14)
    pdf.set_text_color(255, 213, 79)  # Banana yellow
    pdf.cell(0, 6, "Official Banana Trade & Payment Receipt", ln=True)

    pdf.set_text_color(33, 37, 41)
    pdf.ln(14)

    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(95, 8, f"Receipt No: {payment['receipt_number']}")
    pdf.cell(95, 8, f"Order Code: {payment['order_code']}", ln=True, align="R")

    pdf.set_font("Helvetica", "", 10)
    status_label = str(payment["payment_status"]).replace("_", " ").title()
    pdf.cell(95, 6, f"Payment Status: {status_label}")
    created_str = str(payment.get("paid_at") or payment.get("created_at") or "")
    pdf.cell(95, 6, f"Date: {created_str}", ln=True, align="R")
    pdf.ln(4)

    # Parties box
    pdf.set_fill_color(244, 249, 244)
    pdf.set_draw_color(200, 230, 201)
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(95, 8, "Farmer Details", border=1, fill=True)
    pdf.cell(95, 8, "Dealer / Exporter Details", border=1, fill=True, ln=True)

    pdf.set_font("Helvetica", "", 10)
    farmer_info = f"Name: {payment['farmer_name']}\nMobile: {payment['farmer_mobile']}\nFarm: {payment.get('farm_location') or '-'}"
    dealer_name = payment.get("company_name") or payment["dealer_name"]
    dealer_info = f"Name: {dealer_name}\nContact: {payment['dealer_mobile']}\nDestination: {payment.get('export_destination') or '-'}"

    y_before = pdf.get_y()
    pdf.multi_cell(95, 6, farmer_info, border=1)
    y_after_left = pdf.get_y()
    pdf.set_xy(105, y_before)
    pdf.multi_cell(95, 6, dealer_info, border=1)
    y_after_right = pdf.get_y()
    pdf.set_y(max(y_after_left, y_after_right) + 6)

    # Produce & financial breakdown
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_fill_color(255, 248, 225)
    pdf.cell(125, 8, "Description", border=1, fill=True)
    pdf.cell(65, 8, "Value / Amount (INR)", border=1, fill=True, ln=True, align="R")

    rows = [
        ("Banana Variety & Grade", f"{payment['variety']} ({payment['quality_grade']})"),
        ("Quantity Supplied", f"{float(payment['quantity_kg']):,.2f} kg ({float(payment['quantity_kg'])/1000:,.3f} tonnes)"),
        ("Agreed Price per kg", f"INR {float(payment['agreed_price_per_kg']):,.2f}"),
        ("Price per Tonne", f"INR {float(payment['price_per_tonne']):,.2f}"),
        ("Total Banana Amount", f"INR {float(payment['total_banana_amount']):,.2f}"),
        (
            f"Transportation Charges (Paid by {payment['transport_paid_by'].title()})",
            f"INR {float(payment['transportation_charges']):,.2f}",
        ),
        ("Other Agreed Deductions", f"INR {float(payment['other_deductions']):,.2f}"),
    ]

    pdf.set_font("Helvetica", "", 10)
    for label, val in rows:
        pdf.cell(125, 8, label, border=1)
        pdf.cell(65, 8, val, border=1, ln=True, align="R")

    pdf.set_font("Helvetica", "B", 12)
    pdf.set_fill_color(232, 245, 233)
    pdf.cell(125, 10, "Final Farmer Net Payment", border=1, fill=True)
    pdf.cell(
        65,
        10,
        f"INR {float(payment['final_farmer_payment']):,.2f}",
        border=1,
        fill=True,
        ln=True,
        align="R",
    )

    pdf.ln(6)
    pdf.set_font("Helvetica", "", 9)
    method = payment.get("payment_method") or "Not specified yet"
    tx_ref = payment.get("transaction_ref") or "Pending"
    pdf.cell(0, 6, f"Payment Method: {method}   |   Transaction Reference: {tx_ref}", ln=True)
    pdf.ln(4)
    pdf.set_text_color(100, 100, 100)
    pdf.cell(
        0,
        6,
        "Generated electronically by Banana Connect. Verified database transaction record.",
        ln=True,
    )

    buf = BytesIO()
    pdf.output(buf)
    return buf.getvalue()
