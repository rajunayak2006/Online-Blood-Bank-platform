"""Online Blood Bank Platform - Flask Application."""

from datetime import date, datetime, timedelta
from functools import wraps
import os
import re

from dotenv import load_dotenv
from flask import (
    Flask,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from database import check_db_connection, db_cursor, execute_query, query_all, query_one

load_dotenv()

app = Flask(__name__)
app.secret_key = os.environ.get(
    "FLASK_SECRET_KEY", "life-pulse-blood-bank-super-secret-key-2026"
)

BLOOD_GROUPS = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]
URGENCY_LEVELS = ["Normal", "Urgent", "Critical"]
REQUEST_STATUSES = ["Pending", "Accepted", "Rejected", "Fulfilled", "Cancelled"]

BLOOD_COMPATIBILITY = [
    {
        "group": "O-",
        "can_donate_to": "All Blood Groups (Universal Red Cell Donor)",
        "can_receive_from": "O-",
    },
    {
        "group": "O+",
        "can_donate_to": "O+, A+, B+, AB+",
        "can_receive_from": "O+, O-",
    },
    {
        "group": "A-",
        "can_donate_to": "A+, A-, AB+, AB-",
        "can_receive_from": "A-, O-",
    },
    {
        "group": "A+",
        "can_donate_to": "A+, AB+",
        "can_receive_from": "A+, A-, O+, O-",
    },
    {
        "group": "B-",
        "can_donate_to": "B+, B-, AB+, AB-",
        "can_receive_from": "B-, O-",
    },
    {
        "group": "B+",
        "can_donate_to": "B+, AB+",
        "can_receive_from": "B+, B-, O+, O-",
    },
    {
        "group": "AB-",
        "can_donate_to": "AB+, AB-",
        "can_receive_from": "AB-, A-, B-, O-",
    },
    {
        "group": "AB+",
        "can_donate_to": "AB+ (Universal Plasma Donor)",
        "can_receive_from": "All Blood Groups (Universal Recipient)",
    },
]

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_REGEX = re.compile(r"^\+?[0-9\s\-]{8,18}$")


# -----------------------------------------------------------------------------
# Validation & Formatting Helpers
# -----------------------------------------------------------------------------
def is_valid_email(email: str) -> bool:
    return bool(email and EMAIL_REGEX.match(email.strip()))


def is_valid_phone(phone: str) -> bool:
    digits = re.sub(r"\D", "", phone or "")
    return bool(PHONE_REGEX.match((phone or "").strip()) and 8 <= len(digits) <= 15)


def parse_int(value, default=None, min_val=None, max_val=None):
    try:
        num = int(value)
    except (TypeError, ValueError):
        return default
    if min_val is not None and num < min_val:
        return None
    if max_val is not None and num > max_val:
        return None
    return num


def parse_float(value, default=None, min_val=None, max_val=None):
    try:
        num = float(value)
    except (TypeError, ValueError):
        return default
    if min_val is not None and num < min_val:
        return None
    if max_val is not None and num > max_val:
        return None
    return num


def parse_date(date_str: str):
    if not date_str:
        return None
    try:
        return datetime.strptime(date_str.strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


def redirect_to_dashboard(role: str):
    routes = {
        "donor": "donor_dashboard",
        "patient": "patient_dashboard",
        "admin": "admin_dashboard",
    }
    return redirect(url_for(routes.get(role, "index")))


# -----------------------------------------------------------------------------
# Authentication & Role Decorators
# -----------------------------------------------------------------------------
def get_logged_in_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    try:
        user = query_one(
            "SELECT id, full_name, email, role, phone, location, is_active, created_at "
            "FROM users WHERE id = %s",
            (user_id,),
        )
    except Exception:
        return None
    if not user or not user["is_active"]:
        session.clear()
        return None
    return user


def login_required(view_func):
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        user = get_logged_in_user()
        if not user:
            flash("Please log in to access this page.", "warning")
            return redirect(url_for("login", next=request.path))
        return view_func(*args, **kwargs)

    return wrapped


def role_required(*allowed_roles):
    def decorator(view_func):
        @wraps(view_func)
        def wrapped(*args, **kwargs):
            user = get_logged_in_user()
            if not user:
                flash("Please log in to continue.", "warning")
                return redirect(url_for("login", next=request.path))
            if user["role"] not in allowed_roles:
                flash("You do not have permission to view that page.", "danger")
                return redirect_to_dashboard(user["role"])
            return view_func(*args, **kwargs)

        return wrapped

    return decorator


# -----------------------------------------------------------------------------
# Shared Data Query Helpers
# -----------------------------------------------------------------------------
def get_blood_availability_summary() -> list[dict]:
    """Return all 8 blood groups with bank inventory units and donor counts."""
    inventory_rows = query_all(
        "SELECT blood_group, units_available, min_threshold, center_name, last_updated "
        "FROM blood_inventory"
    )
    donor_counts = query_all(
        """
        SELECT d.blood_group,
               COUNT(*) AS total_donors,
               SUM(CASE WHEN d.availability = 'Available' THEN 1 ELSE 0 END) AS available_donors,
               SUM(CASE WHEN d.is_verified = 1 AND d.availability = 'Available' THEN 1 ELSE 0 END) AS verified_available
        FROM donors d
        JOIN users u ON u.id = d.user_id
        WHERE u.is_active = 1
        GROUP BY d.blood_group
        """
    )

    inv_map = {row["blood_group"]: row for row in inventory_rows}
    donor_map = {row["blood_group"]: row for row in donor_counts}

    summary = []
    for bg in BLOOD_GROUPS:
        inv = inv_map.get(
            bg,
            {
                "units_available": 0,
                "min_threshold": 5,
                "center_name": "LifePulse Central Blood Bank",
                "last_updated": None,
            },
        )
        dc = donor_map.get(bg, {})
        units = int(inv["units_available"] or 0)
        threshold = int(inv["min_threshold"] or 5)
        if units == 0:
            stock_status = "Out of Stock"
            badge_class = "danger"
        elif units < threshold:
            stock_status = "Low Stock"
            badge_class = "warning"
        else:
            stock_status = "Adequate"
            badge_class = "success"

        summary.append(
            {
                "blood_group": bg,
                "units_available": units,
                "min_threshold": threshold,
                "center_name": inv.get("center_name", "LifePulse Central Blood Bank"),
                "last_updated": inv.get("last_updated"),
                "total_donors": int(dc.get("total_donors") or 0),
                "available_donors": int(dc.get("available_donors") or 0),
                "verified_available": int(dc.get("verified_available") or 0),
                "stock_status": stock_status,
                "badge_class": badge_class,
            }
        )
    return summary


def get_platform_metrics() -> dict:
    """Return high-level metrics for home page and statistics panels."""
    donors_row = query_one(
        """
        SELECT COUNT(*) AS total_donors,
               SUM(CASE WHEN d.availability = 'Available' THEN 1 ELSE 0 END) AS available_donors
        FROM donors d
        JOIN users u ON u.id = d.user_id
        WHERE u.is_active = 1
        """
    )
    patients_row = query_one(
        "SELECT COUNT(*) AS total_patients FROM patients p JOIN users u ON u.id = p.user_id WHERE u.is_active = 1"
    )
    units_row = query_one(
        "SELECT COALESCE(SUM(units_available), 0) AS total_units FROM blood_inventory"
    )
    donations_row = query_one(
        "SELECT COUNT(*) AS total_donations, COALESCE(SUM(units_donated), 0) AS donated_units FROM donations WHERE status = 'Completed'"
    )
    requests_row = query_one(
        """
        SELECT COUNT(*) AS total_requests,
               SUM(CASE WHEN status = 'Pending' THEN 1 ELSE 0 END) AS pending_requests,
               SUM(CASE WHEN status = 'Fulfilled' THEN 1 ELSE 0 END) AS fulfilled_requests
        FROM blood_requests
        """
    )

    total_donated_units = int((donations_row or {}).get("donated_units") or 0)
    return {
        "total_donors": int((donors_row or {}).get("total_donors") or 0),
        "available_donors": int((donors_row or {}).get("available_donors") or 0),
        "total_patients": int((patients_row or {}).get("total_patients") or 0),
        "total_units": int((units_row or {}).get("total_units") or 0),
        "total_donations": int((donations_row or {}).get("total_donations") or 0),
        "lives_impacted": max(total_donated_units * 3, 1),
        "total_requests": int((requests_row or {}).get("total_requests") or 0),
        "pending_requests": int((requests_row or {}).get("pending_requests") or 0),
        "fulfilled_requests": int((requests_row or {}).get("fulfilled_requests") or 0),
    }


def get_donor_profile(user_id: int):
    return query_one(
        """
        SELECT d.*, u.full_name, u.email, u.is_active
        FROM donors d
        JOIN users u ON u.id = d.user_id
        WHERE d.user_id = %s
        """,
        (user_id,),
    )


def get_patient_profile(user_id: int):
    return query_one(
        """
        SELECT p.*, u.full_name, u.email, u.is_active
        FROM patients p
        JOIN users u ON u.id = p.user_id
        WHERE p.user_id = %s
        """,
        (user_id,),
    )


def calculate_donor_eligibility(last_donation_date) -> dict:
    """Calculate 90-day whole-blood donation eligibility status."""
    if not last_donation_date:
        return {
            "eligible": True,
            "days_remaining": 0,
            "next_eligible_date": None,
            "label": "Eligible Now (No prior donation recorded)",
        }
    if isinstance(last_donation_date, datetime):
        last_donation_date = last_donation_date.date()
    next_date = last_donation_date + timedelta(days=90)
    today = date.today()
    days_left = (next_date - today).days
    if days_left <= 0:
        return {
            "eligible": True,
            "days_remaining": 0,
            "next_eligible_date": next_date,
            "label": "Eligible to Donate Now",
        }
    return {
        "eligible": False,
        "days_remaining": days_left,
        "next_eligible_date": next_date,
        "label": f"Eligible in {days_left} day(s) ({next_date.strftime('%d %b %Y')})",
    }


def record_donation_transaction(
    donor_id: int,
    blood_group: str,
    units_donated: int,
    donation_date_val,
    blood_bank_center: str,
    location: str,
    hemoglobin_level: float = 13.8,
    notes: str = "",
    request_id: int | None = None,
    verified_by_admin_id: int | None = None,
    status: str = "Completed",
):
    """Record a donation, update donor stats, and increment bank stock if Completed."""
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            INSERT INTO donations
                (donor_id, request_id, blood_group, units_donated, donation_date,
                 blood_bank_center, location, status, hemoglobin_level, notes, verified_by_admin_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                donor_id,
                request_id,
                blood_group,
                units_donated,
                donation_date_val,
                blood_bank_center,
                location,
                status,
                hemoglobin_level,
                notes,
                verified_by_admin_id,
            ),
        )
        if status == "Completed":
            cursor.execute(
                """
                UPDATE donors
                SET total_donations = total_donations + %s,
                    last_donation_date = GREATEST(COALESCE(last_donation_date, %s), %s)
                WHERE id = %s
                """,
                (units_donated, donation_date_val, donation_date_val, donor_id),
            )
            cursor.execute(
                """
                UPDATE blood_inventory
                SET units_available = units_available + %s
                WHERE blood_group = %s
                """,
                (units_donated, blood_group),
            )
        if request_id is not None:
            cursor.execute(
                "UPDATE blood_requests SET status = 'Fulfilled' WHERE id = %s",
                (request_id,),
            )


@app.context_processor
def inject_globals():
    user = get_logged_in_user()
    unread_messages = 0
    if user:
        try:
            if user["role"] == "donor":
                row = query_one(
                    """
                    SELECT COUNT(*) AS cnt FROM donor_messages dm
                    JOIN donors d ON d.id = dm.donor_id
                    WHERE d.user_id = %s AND dm.sender_role = 'patient' AND dm.is_read = 0
                    """,
                    (user["id"],),
                )
                unread_messages = int((row or {}).get("cnt") or 0)
            elif user["role"] == "patient":
                row = query_one(
                    """
                    SELECT COUNT(*) AS cnt FROM donor_messages dm
                    JOIN patients p ON p.id = dm.patient_id
                    WHERE p.user_id = %s AND dm.sender_role = 'donor' AND dm.is_read = 0
                    """,
                    (user["id"],),
                )
                unread_messages = int((row or {}).get("cnt") or 0)
        except Exception:
            unread_messages = 0

    return {
        "current_user": user,
        "unread_messages": unread_messages,
        "blood_groups": BLOOD_GROUPS,
        "urgency_levels": URGENCY_LEVELS,
        "request_statuses": REQUEST_STATUSES,
        "current_year": datetime.now().year,
    }


# -----------------------------------------------------------------------------
# Public Pages
# -----------------------------------------------------------------------------
@app.route("/")
def index():
    availability = get_blood_availability_summary()
    metrics = get_platform_metrics()
    emergency_requests = query_all(
        """
        SELECT id, requester_name, blood_group, units_needed, urgency,
               hospital_name, location, required_date, status, created_at
        FROM blood_requests
        WHERE status IN ('Pending', 'Accepted')
        ORDER BY FIELD(urgency, 'Critical', 'Urgent', 'Normal'), required_date ASC, created_at DESC
        LIMIT 6
        """
    )
    featured_donors = query_all(
        """
        SELECT d.id, u.full_name, d.blood_group, d.location, d.availability,
               d.is_verified, d.total_donations
        FROM donors d
        JOIN users u ON u.id = d.user_id
        WHERE u.is_active = 1 AND d.availability = 'Available' AND d.is_verified = 1
        ORDER BY d.total_donations DESC
        LIMIT 4
        """
    )
    return render_template(
        "index.html",
        availability=availability,
        metrics=metrics,
        emergency_requests=emergency_requests,
        featured_donors=featured_donors,
    )


@app.route("/about")
def about():
    metrics = get_platform_metrics()
    return render_template(
        "about.html",
        metrics=metrics,
        compatibility=BLOOD_COMPATIBILITY,
    )


@app.route("/availability")
def availability():
    summary = get_blood_availability_summary()
    metrics = get_platform_metrics()
    return render_template(
        "availability.html",
        summary=summary,
        metrics=metrics,
        compatibility=BLOOD_COMPATIBILITY,
    )


@app.route("/search-donors")
def search_donors():
    blood_group = request.args.get("blood_group", "").strip()
    location = request.args.get("location", "").strip()
    availability_filter = request.args.get("availability", "Available").strip()
    verified_only = request.args.get("verified_only") == "1"

    conditions = ["u.is_active = 1"]
    params = []

    if blood_group in BLOOD_GROUPS:
        conditions.append("d.blood_group = %s")
        params.append(blood_group)
    if location:
        conditions.append("(d.location LIKE %s OR d.address LIKE %s)")
        like_term = f"%{location}%"
        params.extend([like_term, like_term])
    if availability_filter in ("Available", "Unavailable"):
        conditions.append("d.availability = %s")
        params.append(availability_filter)
    if verified_only:
        conditions.append("d.is_verified = 1")

    where_clause = " AND ".join(conditions)
    donors = query_all(
        f"""
        SELECT d.id, d.user_id, u.full_name, u.email, d.blood_group, d.age, d.gender,
               d.location, d.address, d.phone, d.availability, d.last_donation_date,
               d.is_verified, d.total_donations, d.medical_notes
        FROM donors d
        JOIN users u ON u.id = d.user_id
        WHERE {where_clause}
        ORDER BY d.availability = 'Available' DESC, d.is_verified DESC, d.total_donations DESC
        """,
        tuple(params),
    )

    locations_rows = query_all(
        "SELECT DISTINCT location FROM donors ORDER BY location ASC"
    )
    locations = [row["location"] for row in locations_rows]

    return render_template(
        "search_donors.html",
        donors=donors,
        locations=locations,
        filters={
            "blood_group": blood_group,
            "location": location,
            "availability": availability_filter,
            "verified_only": verified_only,
        },
    )


@app.route("/blood-request", methods=["GET", "POST"])
def blood_request():
    user = get_logged_in_user()
    patient = get_patient_profile(user["id"]) if user and user["role"] == "patient" else None

    target_donor = None
    donor_id_param = parse_int(request.args.get("donor_id"), min_val=1)
    if donor_id_param:
        target_donor = query_one(
            """
            SELECT d.id, u.full_name, d.blood_group, d.location, d.availability
            FROM donors d JOIN users u ON u.id = d.user_id
            WHERE d.id = %s AND u.is_active = 1
            """,
            (donor_id_param,),
        )

    prefill_bg = request.args.get("blood_group", "").strip()
    if target_donor and not prefill_bg:
        prefill_bg = target_donor["blood_group"]

    if request.method == "POST":
        requester_name = request.form.get("requester_name", "").strip()
        requester_email = request.form.get("requester_email", "").strip()
        blood_group = request.form.get("blood_group", "").strip()
        units_needed = parse_int(request.form.get("units_needed"), min_val=1, max_val=10)
        urgency = request.form.get("urgency", "Normal").strip()
        hospital_name = request.form.get("hospital_name", "").strip()
        location = request.form.get("location", "").strip()
        contact_phone = request.form.get("contact_phone", "").strip()
        required_date_val = parse_date(request.form.get("required_date", ""))
        reason = request.form.get("reason", "").strip()
        donor_id = parse_int(request.form.get("donor_id"), min_val=1)

        errors = []
        if len(requester_name) < 2:
            errors.append("Please enter a valid patient or requester name.")
        if not is_valid_email(requester_email):
            errors.append("Please enter a valid email address.")
        if blood_group not in BLOOD_GROUPS:
            errors.append("Please select a valid blood group.")
        if units_needed is None:
            errors.append("Units needed must be between 1 and 10.")
        if urgency not in URGENCY_LEVELS:
            errors.append("Please select a valid urgency level.")
        if len(hospital_name) < 2:
            errors.append("Please provide the hospital or medical center name.")
        if len(location) < 2:
            errors.append("Please provide the city or location.")
        if not is_valid_phone(contact_phone):
            errors.append("Please enter a valid contact phone number (8-15 digits).")
        if required_date_val is None:
            errors.append("Please select a valid required date.")

        if donor_id:
            donor_exists = query_one("SELECT id FROM donors WHERE id = %s", (donor_id,))
            if not donor_exists:
                donor_id = None

        if errors:
            for err in errors:
                flash(err, "danger")
        else:
            request_id = execute_query(
                """
                INSERT INTO blood_requests
                    (patient_id, donor_id, requester_name, requester_email, blood_group,
                     units_needed, urgency, hospital_name, location, contact_phone,
                     required_date, reason, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'Pending')
                """,
                (
                    patient["id"] if patient else None,
                    donor_id,
                    requester_name,
                    requester_email,
                    blood_group,
                    units_needed,
                    urgency,
                    hospital_name,
                    location,
                    contact_phone,
                    required_date_val,
                    reason,
                ),
            )
            flash(
                f"Blood request #{request_id} for {units_needed} unit(s) of {blood_group} "
                "submitted successfully!",
                "success",
            )
            if patient:
                return redirect(url_for("patient_dashboard"))
            return redirect(url_for("blood_request", submitted=request_id))

    recent_urgent = query_all(
        """
        SELECT id, requester_name, blood_group, units_needed, urgency,
               hospital_name, location, required_date, status
        FROM blood_requests
        WHERE status IN ('Pending', 'Accepted')
        ORDER BY FIELD(urgency, 'Critical', 'Urgent', 'Normal'), created_at DESC
        LIMIT 5
        """
    )

    return render_template(
        "blood_request.html",
        patient=patient,
        target_donor=target_donor,
        prefill_bg=prefill_bg,
        today_str=date.today().strftime("%Y-%m-%d"),
        recent_urgent=recent_urgent,
    )


@app.route("/donation-history", methods=["GET", "POST"])
def donation_history():
    user = get_logged_in_user()

    if request.method == "POST":
        if not user or user["role"] not in ("donor", "admin"):
            flash("Only logged-in donors or administrators can record donations.", "warning")
            return redirect(url_for("login", next=url_for("donation_history")))

        blood_bank_center = request.form.get("blood_bank_center", "").strip()
        location = request.form.get("location", "").strip()
        donation_date_val = parse_date(request.form.get("donation_date", ""))
        units_donated = parse_int(request.form.get("units_donated"), min_val=1, max_val=3)
        hemoglobin = parse_float(request.form.get("hemoglobin_level", 13.8), min_val=10.0, max_val=20.0)
        notes = request.form.get("notes", "").strip()
        status = request.form.get("status", "Completed").strip()
        if status not in ("Completed", "Scheduled"):
            status = "Completed"

        if user["role"] == "donor":
            donor = get_donor_profile(user["id"])
            donor_id = donor["id"]
            blood_group = donor["blood_group"]
            verified_admin_id = None
        else:
            donor_id = parse_int(request.form.get("donor_id"), min_val=1)
            donor = query_one("SELECT id, blood_group FROM donors WHERE id = %s", (donor_id,)) if donor_id else None
            if not donor:
                flash("Please select a valid donor.", "danger")
                return redirect(url_for("donation_history"))
            blood_group = donor["blood_group"]
            admin_row = query_one("SELECT id FROM admin WHERE user_id = %s", (user["id"],))
            verified_admin_id = admin_row["id"] if admin_row else None

        if len(blood_bank_center) < 2 or len(location) < 2 or not donation_date_val or not units_donated or hemoglobin is None:
            flash("Please provide valid blood bank center, location, date, units, and hemoglobin level.", "danger")
        else:
            record_donation_transaction(
                donor_id=donor_id,
                blood_group=blood_group,
                units_donated=units_donated,
                donation_date_val=donation_date_val,
                blood_bank_center=blood_bank_center,
                location=location,
                hemoglobin_level=hemoglobin,
                notes=notes,
                verified_by_admin_id=verified_admin_id,
                status=status,
            )
            flash("Donation record saved successfully!", "success")
            return redirect(url_for("donation_history"))

    bg_filter = request.args.get("blood_group", "").strip()
    donor_profile = None
    eligibility = None
    all_donors = []

    if user and user["role"] == "donor":
        donor_profile = get_donor_profile(user["id"])
        eligibility = calculate_donor_eligibility(donor_profile["last_donation_date"])
        donations = query_all(
            """
            SELECT dn.*, u.full_name AS donor_name
            FROM donations dn
            JOIN donors d ON d.id = dn.donor_id
            JOIN users u ON u.id = d.user_id
            WHERE dn.donor_id = %s
            ORDER BY dn.donation_date DESC, dn.id DESC
            """,
            (donor_profile["id"],),
        )
    else:
        conditions = ["1=1"]
        params = []
        if bg_filter in BLOOD_GROUPS:
            conditions.append("dn.blood_group = %s")
            params.append(bg_filter)
        where_sql = " AND ".join(conditions)
        donations = query_all(
            f"""
            SELECT dn.id, dn.donor_id, dn.blood_group, dn.units_donated, dn.donation_date,
                   dn.blood_bank_center, dn.location, dn.status, dn.hemoglobin_level, dn.notes,
                   u.full_name AS donor_name, d.is_verified
            FROM donations dn
            JOIN donors d ON d.id = dn.donor_id
            JOIN users u ON u.id = d.user_id
            WHERE {where_sql}
            ORDER BY dn.donation_date DESC, dn.id DESC
            """,
            tuple(params),
        )
        if user and user["role"] == "admin":
            all_donors = query_all(
                """
                SELECT d.id, u.full_name, d.blood_group, d.location
                FROM donors d JOIN users u ON u.id = d.user_id
                WHERE u.is_active = 1
                ORDER BY u.full_name ASC
                """
            )

    metrics = get_platform_metrics()
    return render_template(
        "donation_history.html",
        donations=donations,
        donor_profile=donor_profile,
        eligibility=eligibility,
        all_donors=all_donors,
        bg_filter=bg_filter,
        metrics=metrics,
        today_str=date.today().strftime("%Y-%m-%d"),
    )


@app.route("/contact", methods=["GET", "POST"])
def contact():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        phone = request.form.get("phone", "").strip()
        subject = request.form.get("subject", "").strip()
        message = request.form.get("message", "").strip()

        errors = []
        if len(name) < 2:
            errors.append("Please enter your full name.")
        if not is_valid_email(email):
            errors.append("Please enter a valid email address.")
        if phone and not is_valid_phone(phone):
            errors.append("Please enter a valid phone number.")
        if len(subject) < 3:
            errors.append("Please enter a subject.")
        if len(message) < 10:
            errors.append("Please write a message of at least 10 characters.")

        if errors:
            for err in errors:
                flash(err, "danger")
        else:
            execute_query(
                """
                INSERT INTO contact_messages (name, email, phone, subject, message)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (name, email, phone, subject, message),
            )
            flash(
                "Thank you for reaching out! Our blood bank coordination team will respond shortly.",
                "success",
            )
            return redirect(url_for("contact"))

    return render_template("contact.html")


# -----------------------------------------------------------------------------
# Authentication Routes (Register & Login)
# -----------------------------------------------------------------------------
@app.route("/register", methods=["GET", "POST"])
@app.route("/register/<default_role>", methods=["GET", "POST"])
def register(default_role=None):
    user = get_logged_in_user()
    if user:
        return redirect_to_dashboard(user["role"])

    selected_role = (
        request.form.get("role")
        or default_role
        or request.args.get("role")
        or "donor"
    ).strip().lower()
    if selected_role not in ("donor", "patient"):
        selected_role = "donor"

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        phone = request.form.get("phone", "").strip()
        location = request.form.get("location", "").strip()

        errors = []
        if len(full_name) < 2:
            errors.append("Full name must be at least 2 characters.")
        if not is_valid_email(email):
            errors.append("Please enter a valid email address.")
        if len(password) < 6:
            errors.append("Password must be at least 6 characters long.")
        if password != confirm_password:
            errors.append("Passwords do not match.")
        if not is_valid_phone(phone):
            errors.append("Please enter a valid phone number (8-15 digits).")
        if len(location) < 2:
            errors.append("Please enter your city or location.")

        existing = query_one("SELECT id FROM users WHERE email = %s", (email,))
        if existing:
            errors.append("An account with this email already exists.")

        if selected_role == "donor":
            blood_group = request.form.get("blood_group", "").strip()
            age = parse_int(request.form.get("age"), min_val=18, max_val=65)
            gender = request.form.get("gender", "Other").strip()
            weight_kg = parse_float(request.form.get("weight_kg", 60), min_val=45, max_val=200)
            address = request.form.get("address", "").strip()
            availability_val = request.form.get("availability", "Available").strip()
            last_donation_raw = request.form.get("last_donation_date", "").strip()
            last_donation_val = parse_date(last_donation_raw) if last_donation_raw else None
            medical_notes = request.form.get("medical_notes", "").strip()

            if blood_group not in BLOOD_GROUPS:
                errors.append("Please select a valid blood group.")
            if age is None:
                errors.append("Donor age must be between 18 and 65 years.")
            if gender not in ("Male", "Female", "Other"):
                gender = "Other"
            if weight_kg is None:
                errors.append("Donor weight must be at least 45 kg.")
            if availability_val not in ("Available", "Unavailable"):
                availability_val = "Available"
            if last_donation_raw and last_donation_val is None:
                errors.append("Invalid last donation date format.")
        else:
            patient_bg = request.form.get("blood_group", "").strip()
            if patient_bg and patient_bg not in BLOOD_GROUPS:
                errors.append("Invalid blood group selected.")
            age_raw = request.form.get("age", "").strip()
            age = parse_int(age_raw, min_val=1, max_val=120) if age_raw else None
            if age_raw and age is None:
                errors.append("Please enter a valid age between 1 and 120.")
            gender = request.form.get("gender", "Other").strip()
            if gender not in ("Male", "Female", "Other"):
                gender = "Other"
            hospital_name = request.form.get("hospital_name", "").strip()
            emergency_contact = request.form.get("emergency_contact", "").strip()
            medical_condition = request.form.get("medical_condition", "").strip()

        if errors:
            for err in errors:
                flash(err, "danger")
        else:
            pwd_hash = generate_password_hash(password)
            with db_cursor(commit=True) as cursor:
                cursor.execute(
                    """
                    INSERT INTO users (full_name, email, password_hash, role, phone, location, is_active)
                    VALUES (%s, %s, %s, %s, %s, %s, 1)
                    """,
                    (full_name, email, pwd_hash, selected_role, phone, location),
                )
                new_user_id = cursor.lastrowid

                if selected_role == "donor":
                    cursor.execute(
                        """
                        INSERT INTO donors
                            (user_id, blood_group, age, gender, weight_kg, location, address,
                             phone, availability, last_donation_date, medical_notes, is_verified)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 0)
                        """,
                        (
                            new_user_id,
                            blood_group,
                            age,
                            gender,
                            weight_kg,
                            location,
                            address,
                            phone,
                            availability_val,
                            last_donation_val,
                            medical_notes,
                        ),
                    )
                else:
                    cursor.execute(
                        """
                        INSERT INTO patients
                            (user_id, blood_group, age, gender, location, hospital_name,
                             phone, emergency_contact, medical_condition)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            new_user_id,
                            patient_bg or None,
                            age,
                            gender,
                            location,
                            hospital_name,
                            phone,
                            emergency_contact,
                            medical_condition,
                        ),
                    )

            flash(
                f"{selected_role.capitalize()} account created successfully! Please sign in.",
                "success",
            )
            return redirect(url_for("login", role=selected_role, email=email))

    return render_template("register.html", selected_role=selected_role)


@app.route("/login", methods=["GET", "POST"])
def login():
    user = get_logged_in_user()
    if user:
        return redirect_to_dashboard(user["role"])

    selected_role = request.args.get("role", "").strip().lower()
    prefill_email = request.args.get("email", "").strip()

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        expected_role = request.form.get("expected_role", "").strip().lower()

        if not email or not password:
            flash("Please enter both email and password.", "danger")
            return render_template(
                "login.html", selected_role=expected_role, prefill_email=email
            )

        user_row = query_one(
            "SELECT id, full_name, email, password_hash, role, is_active FROM users WHERE email = %s",
            (email,),
        )
        if not user_row or not check_password_hash(user_row["password_hash"], password):
            flash("Invalid email or password.", "danger")
            return render_template(
                "login.html", selected_role=expected_role, prefill_email=email
            )

        if not user_row["is_active"]:
            flash(
                "Your account has been suspended by the administrator. Contact support.",
                "danger",
            )
            return render_template(
                "login.html", selected_role=expected_role, prefill_email=email
            )

        if expected_role in ("donor", "patient", "admin") and user_row["role"] != expected_role:
            flash(
                f"This account is registered as '{user_row['role'].capitalize()}', not '{expected_role.capitalize()}'.",
                "warning",
            )
            return render_template(
                "login.html", selected_role=user_row["role"], prefill_email=email
            )

        session.clear()
        session["user_id"] = user_row["id"]
        session["role"] = user_row["role"]
        session["full_name"] = user_row["full_name"]
        session["email"] = user_row["email"]

        if user_row["role"] == "admin":
            execute_query(
                "UPDATE admin SET last_login = NOW() WHERE user_id = %s",
                (user_row["id"],),
            )

        flash(f"Welcome back, {user_row['full_name']}!", "success")
        next_url = request.args.get("next", "")
        if next_url and next_url.startswith("/") and not next_url.startswith("//"):
            return redirect(next_url)
        return redirect_to_dashboard(user_row["role"])

    return render_template(
        "login.html", selected_role=selected_role, prefill_email=prefill_email
    )


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out securely.", "info")
    return redirect(url_for("login"))


# -----------------------------------------------------------------------------
# Donor Dashboard & Actions
# -----------------------------------------------------------------------------
@app.route("/donor/dashboard")
@role_required("donor")
def donor_dashboard():
    user = get_logged_in_user()
    donor = get_donor_profile(user["id"])
    eligibility = calculate_donor_eligibility(donor["last_donation_date"])

    direct_requests = query_all(
        """
        SELECT br.*, pu.full_name AS patient_account_name
        FROM blood_requests br
        LEFT JOIN patients p ON p.id = br.patient_id
        LEFT JOIN users pu ON pu.id = p.user_id
        WHERE br.donor_id = %s
        ORDER BY FIELD(br.status, 'Pending', 'Accepted', 'Fulfilled', 'Rejected', 'Cancelled'),
                 FIELD(br.urgency, 'Critical', 'Urgent', 'Normal'),
                 br.created_at DESC
        """,
        (donor["id"],),
    )

    matching_open_requests = query_all(
        """
        SELECT br.*
        FROM blood_requests br
        WHERE br.donor_id IS NULL
          AND br.status = 'Pending'
          AND br.blood_group = %s
        ORDER BY FIELD(br.urgency, 'Critical', 'Urgent', 'Normal'),
                 (br.location = %s) DESC,
                 br.required_date ASC
        """,
        (donor["blood_group"], donor["location"]),
    )

    donations = query_all(
        """
        SELECT * FROM donations
        WHERE donor_id = %s
        ORDER BY donation_date DESC, id DESC
        LIMIT 8
        """,
        (donor["id"],),
    )

    messages = query_all(
        """
        SELECT dm.*, u.full_name AS patient_name, u.phone AS patient_phone,
               u.location AS patient_location
        FROM donor_messages dm
        JOIN patients p ON p.id = dm.patient_id
        JOIN users u ON u.id = p.user_id
        WHERE dm.donor_id = %s
        ORDER BY dm.created_at DESC
        """,
        (donor["id"],),
    )

    # Mark unread patient messages as read when viewed on dashboard
    execute_query(
        "UPDATE donor_messages SET is_read = 1 WHERE donor_id = %s AND sender_role = 'patient' AND is_read = 0",
        (donor["id"],),
    )

    return render_template(
        "donor_dashboard.html",
        donor=donor,
        eligibility=eligibility,
        direct_requests=direct_requests,
        matching_open_requests=matching_open_requests,
        donations=donations,
        messages=messages,
    )


@app.route("/donor/profile/update", methods=["POST"])
@role_required("donor")
def donor_update_profile():
    user = get_logged_in_user()
    donor = get_donor_profile(user["id"])

    full_name = request.form.get("full_name", "").strip()
    blood_group = request.form.get("blood_group", "").strip()
    age = parse_int(request.form.get("age"), min_val=18, max_val=65)
    gender = request.form.get("gender", "Other").strip()
    weight_kg = parse_float(request.form.get("weight_kg"), min_val=45, max_val=200)
    location = request.form.get("location", "").strip()
    address = request.form.get("address", "").strip()
    phone = request.form.get("phone", "").strip()
    availability_val = request.form.get("availability", "Available").strip()
    last_donation_raw = request.form.get("last_donation_date", "").strip()
    last_donation_val = parse_date(last_donation_raw) if last_donation_raw else None
    medical_notes = request.form.get("medical_notes", "").strip()

    errors = []
    if len(full_name) < 2:
        errors.append("Full name must be at least 2 characters.")
    if blood_group not in BLOOD_GROUPS:
        errors.append("Invalid blood group.")
    if age is None:
        errors.append("Donor age must be between 18 and 65.")
    if weight_kg is None:
        errors.append("Weight must be at least 45 kg.")
    if len(location) < 2:
        errors.append("Location is required.")
    if not is_valid_phone(phone):
        errors.append("Please enter a valid phone number.")
    if availability_val not in ("Available", "Unavailable"):
        availability_val = "Available"
    if gender not in ("Male", "Female", "Other"):
        gender = "Other"
    if last_donation_raw and last_donation_val is None:
        errors.append("Invalid last donation date.")

    if errors:
        for err in errors:
            flash(err, "danger")
        return redirect(url_for("donor_dashboard"))

    with db_cursor(commit=True) as cursor:
        cursor.execute(
            "UPDATE users SET full_name = %s, phone = %s, location = %s WHERE id = %s",
            (full_name, phone, location, user["id"]),
        )
        cursor.execute(
            """
            UPDATE donors
            SET blood_group = %s, age = %s, gender = %s, weight_kg = %s,
                location = %s, address = %s, phone = %s, availability = %s,
                last_donation_date = %s, medical_notes = %s
            WHERE id = %s
            """,
            (
                blood_group,
                age,
                gender,
                weight_kg,
                location,
                address,
                phone,
                availability_val,
                last_donation_val,
                medical_notes,
                donor["id"],
            ),
        )
    session["full_name"] = full_name
    flash("Donor profile updated successfully!", "success")
    return redirect(url_for("donor_dashboard"))


@app.route("/donor/toggle-availability", methods=["POST"])
@role_required("donor")
def donor_toggle_availability():
    user = get_logged_in_user()
    donor = get_donor_profile(user["id"])
    new_status = "Unavailable" if donor["availability"] == "Available" else "Available"
    execute_query(
        "UPDATE donors SET availability = %s WHERE id = %s",
        (new_status, donor["id"]),
    )
    flash(f"Your availability status is now set to '{new_status}'.", "success")
    return redirect(url_for("donor_dashboard"))


@app.route("/donor/request/<int:request_id>/respond", methods=["POST"])
@role_required("donor")
def donor_respond_request(request_id: int):
    user = get_logged_in_user()
    donor = get_donor_profile(user["id"])
    action = request.form.get("action", "").strip().lower()
    note = request.form.get("response_note", "").strip()

    req_row = query_one("SELECT * FROM blood_requests WHERE id = %s", (request_id,))
    if not req_row:
        flash("Blood request not found.", "danger")
        return redirect(url_for("donor_dashboard"))

    if req_row["donor_id"] not in (None, donor["id"]):
        flash("This request is already assigned to another donor.", "warning")
        return redirect(url_for("donor_dashboard"))

    if action == "accept":
        execute_query(
            """
            UPDATE blood_requests
            SET donor_id = %s, status = 'Accepted', donor_response_note = %s
            WHERE id = %s
            """,
            (donor["id"], note or "Accepted by donor via dashboard.", request_id),
        )
        flash(f"You accepted blood request #{request_id}. Thank you for saving a life!", "success")
    elif action == "reject":
        if req_row["donor_id"] == donor["id"]:
            execute_query(
                """
                UPDATE blood_requests
                SET status = 'Rejected', donor_response_note = %s
                WHERE id = %s
                """,
                (note or "Donor unavailable at this time.", request_id),
            )
        flash(f"Request #{request_id} marked as declined.", "info")
    else:
        flash("Invalid action.", "danger")

    return redirect(url_for("donor_dashboard"))


@app.route("/donor/request/<int:request_id>/complete", methods=["POST"])
@role_required("donor")
def donor_complete_request(request_id: int):
    user = get_logged_in_user()
    donor = get_donor_profile(user["id"])
    req_row = query_one(
        "SELECT * FROM blood_requests WHERE id = %s AND donor_id = %s",
        (request_id, donor["id"]),
    )
    if not req_row:
        flash("Assigned blood request not found.", "danger")
        return redirect(url_for("donor_dashboard"))

    if req_row["status"] == "Fulfilled":
        flash("This request has already been marked as fulfilled.", "info")
        return redirect(url_for("donor_dashboard"))

    record_donation_transaction(
        donor_id=donor["id"],
        blood_group=req_row["blood_group"],
        units_donated=req_row["units_needed"],
        donation_date_val=date.today(),
        blood_bank_center=req_row["hospital_name"],
        location=req_row["location"],
        notes=f"Fulfilled request #{request_id} for {req_row['requester_name']}",
        request_id=request_id,
        status="Completed",
    )
    flash(
        f"Donation recorded and request #{request_id} marked as Fulfilled! Thank you!",
        "success",
    )
    return redirect(url_for("donor_dashboard"))


@app.route("/donor/messages/reply", methods=["POST"])
@role_required("donor")
def donor_reply_message():
    user = get_logged_in_user()
    donor = get_donor_profile(user["id"])
    patient_id = parse_int(request.form.get("patient_id"), min_val=1)
    subject = request.form.get("subject", "Reply from Donor").strip()
    message = request.form.get("message", "").strip()

    if not patient_id or len(message) < 3:
        flash("Please enter a valid message reply.", "danger")
        return redirect(url_for("donor_dashboard"))

    execute_query(
        """
        INSERT INTO donor_messages (patient_id, donor_id, sender_role, subject, message)
        VALUES (%s, %s, 'donor', %s, %s)
        """,
        (patient_id, donor["id"], subject[:150], message),
    )
    flash("Reply sent to the patient.", "success")
    return redirect(url_for("donor_dashboard"))


# -----------------------------------------------------------------------------
# Patient Dashboard & Donor Contact Actions
# -----------------------------------------------------------------------------
@app.route("/patient/dashboard")
@role_required("patient")
def patient_dashboard():
    user = get_logged_in_user()
    patient = get_patient_profile(user["id"])

    my_requests = query_all(
        """
        SELECT br.*, du.full_name AS donor_name, d.phone AS donor_phone, d.blood_group AS donor_blood_group
        FROM blood_requests br
        LEFT JOIN donors d ON d.id = br.donor_id
        LEFT JOIN users du ON du.id = d.user_id
        WHERE br.patient_id = %s
        ORDER BY br.created_at DESC
        """,
        (patient["id"],),
    )

    matching_donors = query_all(
        """
        SELECT d.id, u.full_name, d.blood_group, d.location, d.phone, d.is_verified, d.total_donations
        FROM donors d
        JOIN users u ON u.id = d.user_id
        WHERE u.is_active = 1 AND d.availability = 'Available'
          AND (%s IS NULL OR d.blood_group = %s OR d.location LIKE %s)
        ORDER BY (d.blood_group = %s) DESC, (d.location = %s) DESC, d.is_verified DESC
        LIMIT 6
        """,
        (
            patient["blood_group"],
            patient["blood_group"],
            f"%{patient['location']}%",
            patient["blood_group"],
            patient["location"],
        ),
    )

    messages = query_all(
        """
        SELECT dm.*, du.full_name AS donor_name, d.blood_group AS donor_blood_group,
               d.phone AS donor_phone, d.location AS donor_location
        FROM donor_messages dm
        JOIN donors d ON d.id = dm.donor_id
        JOIN users du ON du.id = d.user_id
        WHERE dm.patient_id = %s
        ORDER BY dm.created_at DESC
        """,
        (patient["id"],),
    )

    execute_query(
        "UPDATE donor_messages SET is_read = 1 WHERE patient_id = %s AND sender_role = 'donor' AND is_read = 0",
        (patient["id"],),
    )

    stats = {
        "total": len(my_requests),
        "pending": sum(1 for r in my_requests if r["status"] == "Pending"),
        "accepted": sum(1 for r in my_requests if r["status"] == "Accepted"),
        "fulfilled": sum(1 for r in my_requests if r["status"] == "Fulfilled"),
    }

    return render_template(
        "patient_dashboard.html",
        patient=patient,
        my_requests=my_requests,
        matching_donors=matching_donors,
        messages=messages,
        stats=stats,
    )


@app.route("/patient/profile/update", methods=["POST"])
@role_required("patient")
def patient_update_profile():
    user = get_logged_in_user()
    patient = get_patient_profile(user["id"])

    full_name = request.form.get("full_name", "").strip()
    blood_group = request.form.get("blood_group", "").strip()
    age_raw = request.form.get("age", "").strip()
    age = parse_int(age_raw, min_val=1, max_val=120) if age_raw else None
    gender = request.form.get("gender", "Other").strip()
    location = request.form.get("location", "").strip()
    hospital_name = request.form.get("hospital_name", "").strip()
    phone = request.form.get("phone", "").strip()
    emergency_contact = request.form.get("emergency_contact", "").strip()
    medical_condition = request.form.get("medical_condition", "").strip()

    errors = []
    if len(full_name) < 2:
        errors.append("Full name must be at least 2 characters.")
    if blood_group and blood_group not in BLOOD_GROUPS:
        errors.append("Invalid blood group selected.")
    if age_raw and age is None:
        errors.append("Please enter a valid age between 1 and 120.")
    if len(location) < 2:
        errors.append("Location is required.")
    if not is_valid_phone(phone):
        errors.append("Please enter a valid phone number.")
    if gender not in ("Male", "Female", "Other"):
        gender = "Other"

    if errors:
        for err in errors:
            flash(err, "danger")
        return redirect(url_for("patient_dashboard"))

    with db_cursor(commit=True) as cursor:
        cursor.execute(
            "UPDATE users SET full_name = %s, phone = %s, location = %s WHERE id = %s",
            (full_name, phone, location, user["id"]),
        )
        cursor.execute(
            """
            UPDATE patients
            SET blood_group = %s, age = %s, gender = %s, location = %s,
                hospital_name = %s, phone = %s, emergency_contact = %s, medical_condition = %s
            WHERE id = %s
            """,
            (
                blood_group or None,
                age,
                gender,
                location,
                hospital_name,
                phone,
                emergency_contact,
                medical_condition,
                patient["id"],
            ),
        )
    session["full_name"] = full_name
    flash("Patient profile updated successfully!", "success")
    return redirect(url_for("patient_dashboard"))


@app.route("/patient/request/<int:request_id>/cancel", methods=["POST"])
@role_required("patient")
def patient_cancel_request(request_id: int):
    user = get_logged_in_user()
    patient = get_patient_profile(user["id"])
    req_row = query_one(
        "SELECT id, status FROM blood_requests WHERE id = %s AND patient_id = %s",
        (request_id, patient["id"]),
    )
    if not req_row:
        flash("Blood request not found.", "danger")
        return redirect(url_for("patient_dashboard"))
    if req_row["status"] != "Pending":
        flash("Only pending blood requests can be cancelled.", "warning")
        return redirect(url_for("patient_dashboard"))

    execute_query(
        "UPDATE blood_requests SET status = 'Cancelled' WHERE id = %s",
        (request_id,),
    )
    flash(f"Blood request #{request_id} cancelled.", "info")
    return redirect(url_for("patient_dashboard"))


@app.route("/contact-donor/<int:donor_id>", methods=["POST"])
@login_required
def contact_donor(donor_id: int):
    user = get_logged_in_user()
    if user["role"] != "patient":
        flash("Please sign in with a Patient account to contact donors through the platform.", "warning")
        return redirect(url_for("search_donors"))

    patient = get_patient_profile(user["id"])
    donor = query_one(
        """
        SELECT d.*, u.full_name, u.is_active
        FROM donors d JOIN users u ON u.id = d.user_id
        WHERE d.id = %s AND u.is_active = 1
        """,
        (donor_id,),
    )
    if not donor:
        flash("Selected donor was not found.", "danger")
        return redirect(url_for("search_donors"))

    subject = request.form.get("subject", "").strip() or f"Blood Requirement ({donor['blood_group']})"
    message = request.form.get("message", "").strip()
    also_create_request = request.form.get("create_request") == "1"

    if len(message) < 5:
        flash("Please write a short message (at least 5 characters) for the donor.", "danger")
        return redirect(url_for("search_donors"))

    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            INSERT INTO donor_messages (patient_id, donor_id, sender_role, subject, message)
            VALUES (%s, %s, 'patient', %s, %s)
            """,
            (patient["id"], donor["id"], subject[:150], message),
        )
        if also_create_request:
            units = parse_int(request.form.get("units_needed", 1), min_val=1, max_val=5) or 1
            urgency = request.form.get("urgency", "Urgent").strip()
            if urgency not in URGENCY_LEVELS:
                urgency = "Urgent"
            hospital = request.form.get("hospital_name", "").strip() or patient["hospital_name"] or "City Hospital"
            req_date = parse_date(request.form.get("required_date", "")) or date.today()
            cursor.execute(
                """
                INSERT INTO blood_requests
                    (patient_id, donor_id, requester_name, requester_email, blood_group,
                     units_needed, urgency, hospital_name, location, contact_phone,
                     required_date, reason, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'Pending')
                """,
                (
                    patient["id"],
                    donor["id"],
                    patient["full_name"],
                    patient["email"],
                    donor["blood_group"],
                    units,
                    urgency,
                    hospital,
                    patient["location"],
                    patient["phone"],
                    req_date,
                    message,
                ),
            )

    flash(
        f"Your message has been sent to {donor['full_name']} ({donor['blood_group']})!",
        "success",
    )
    return redirect(url_for("patient_dashboard"))


@app.route("/patient/messages/send", methods=["POST"])
@role_required("patient")
def patient_send_message():
    user = get_logged_in_user()
    patient = get_patient_profile(user["id"])
    donor_id = parse_int(request.form.get("donor_id"), min_val=1)
    subject = request.form.get("subject", "Follow-up Message").strip()
    message = request.form.get("message", "").strip()

    if not donor_id or len(message) < 3:
        flash("Please select a donor and enter a message.", "danger")
        return redirect(url_for("patient_dashboard"))

    execute_query(
        """
        INSERT INTO donor_messages (patient_id, donor_id, sender_role, subject, message)
        VALUES (%s, %s, 'patient', %s, %s)
        """,
        (patient["id"], donor_id, subject[:150], message),
    )
    flash("Message sent to donor.", "success")
    return redirect(url_for("patient_dashboard"))


# -----------------------------------------------------------------------------
# Admin Dashboard & Management Routes
# -----------------------------------------------------------------------------
@app.route("/admin/dashboard")
@role_required("admin")
def admin_dashboard():
    metrics = get_platform_metrics()
    availability = get_blood_availability_summary()

    donors = query_all(
        """
        SELECT d.*, u.full_name, u.email, u.is_active, u.created_at AS user_created_at
        FROM donors d
        JOIN users u ON u.id = d.user_id
        ORDER BY d.is_verified ASC, d.created_at DESC
        """
    )

    patients = query_all(
        """
        SELECT p.*, u.full_name, u.email, u.is_active, u.created_at AS user_created_at,
               (SELECT COUNT(*) FROM blood_requests br WHERE br.patient_id = p.id) AS request_count
        FROM patients p
        JOIN users u ON u.id = p.user_id
        ORDER BY p.created_at DESC
        """
    )

    requests_list = query_all(
        """
        SELECT br.*, du.full_name AS donor_name
        FROM blood_requests br
        LEFT JOIN donors d ON d.id = br.donor_id
        LEFT JOIN users du ON du.id = d.user_id
        ORDER BY FIELD(br.status, 'Pending', 'Accepted', 'Fulfilled', 'Rejected', 'Cancelled'),
                 FIELD(br.urgency, 'Critical', 'Urgent', 'Normal'),
                 br.created_at DESC
        """
    )

    contact_inquiries = query_all(
        "SELECT * FROM contact_messages ORDER BY FIELD(status, 'New', 'Reviewed', 'Resolved'), created_at DESC"
    )

    unverified_count = sum(1 for d in donors if not d["is_verified"])

    return render_template(
        "admin_dashboard.html",
        metrics=metrics,
        availability=availability,
        donors=donors,
        patients=patients,
        requests_list=requests_list,
        contact_inquiries=contact_inquiries,
        unverified_count=unverified_count,
    )


@app.route("/admin/donor/<int:donor_id>/verify", methods=["POST"])
@role_required("admin")
def admin_verify_donor(donor_id: int):
    donor = query_one("SELECT id, is_verified FROM donors WHERE id = %s", (donor_id,))
    if not donor:
        flash("Donor not found.", "danger")
        return redirect(url_for("admin_dashboard"))

    new_val = 0 if donor["is_verified"] else 1
    execute_query("UPDATE donors SET is_verified = %s WHERE id = %s", (new_val, donor_id))
    flash(
        f"Donor #{donor_id} marked as {'Verified' if new_val else 'Unverified'}.",
        "success",
    )
    return redirect(url_for("admin_dashboard") + "#donors-section")


@app.route("/admin/donor/<int:donor_id>/update", methods=["POST"])
@role_required("admin")
def admin_update_donor(donor_id: int):
    donor = query_one("SELECT id, user_id FROM donors WHERE id = %s", (donor_id,))
    if not donor:
        flash("Donor not found.", "danger")
        return redirect(url_for("admin_dashboard"))

    blood_group = request.form.get("blood_group", "").strip()
    availability_val = request.form.get("availability", "Available").strip()
    location = request.form.get("location", "").strip()
    phone = request.form.get("phone", "").strip()
    is_verified = 1 if request.form.get("is_verified") == "1" else 0
    medical_notes = request.form.get("medical_notes", "").strip()

    if blood_group not in BLOOD_GROUPS or len(location) < 2 or not is_valid_phone(phone):
        flash("Please enter valid donor blood group, location, and phone.", "danger")
        return redirect(url_for("admin_dashboard") + "#donors-section")

    if availability_val not in ("Available", "Unavailable"):
        availability_val = "Available"

    with db_cursor(commit=True) as cursor:
        cursor.execute(
            "UPDATE users SET location = %s, phone = %s WHERE id = %s",
            (location, phone, donor["user_id"]),
        )
        cursor.execute(
            """
            UPDATE donors
            SET blood_group = %s, availability = %s, location = %s, phone = %s,
                is_verified = %s, medical_notes = %s
            WHERE id = %s
            """,
            (blood_group, availability_val, location, phone, is_verified, medical_notes, donor_id),
        )
    flash(f"Donor #{donor_id} details updated.", "success")
    return redirect(url_for("admin_dashboard") + "#donors-section")


@app.route("/admin/user/<int:user_id>/toggle-active", methods=["POST"])
@role_required("admin")
def admin_toggle_user_active(user_id: int):
    user_row = query_one("SELECT id, full_name, role, is_active FROM users WHERE id = %s", (user_id,))
    if not user_row or user_row["role"] == "admin":
        flash("User account cannot be modified.", "danger")
        return redirect(url_for("admin_dashboard"))

    new_status = 0 if user_row["is_active"] else 1
    execute_query("UPDATE users SET is_active = %s WHERE id = %s", (new_status, user_id))
    state_label = "activated" if new_status else "suspended"
    flash(f"Account for {user_row['full_name']} has been {state_label}.", "success")
    anchor = "#donors-section" if user_row["role"] == "donor" else "#patients-section"
    return redirect(url_for("admin_dashboard") + anchor)


@app.route("/admin/user/<int:user_id>/delete", methods=["POST"])
@role_required("admin")
def admin_delete_user(user_id: int):
    user_row = query_one("SELECT id, full_name, role FROM users WHERE id = %s", (user_id,))
    if not user_row or user_row["role"] == "admin":
        flash("Account cannot be deleted.", "danger")
        return redirect(url_for("admin_dashboard"))

    execute_query("DELETE FROM users WHERE id = %s", (user_id,))
    flash(f"Account for {user_row['full_name']} removed.", "info")
    anchor = "#donors-section" if user_row["role"] == "donor" else "#patients-section"
    return redirect(url_for("admin_dashboard") + anchor)


@app.route("/admin/request/<int:request_id>/update", methods=["POST"])
@role_required("admin")
def admin_update_request(request_id: int):
    req_row = query_one("SELECT * FROM blood_requests WHERE id = %s", (request_id,))
    if not req_row:
        flash("Blood request not found.", "danger")
        return redirect(url_for("admin_dashboard"))

    new_status = request.form.get("status", "").strip()
    admin_note = request.form.get("admin_note", "").strip()
    if new_status not in REQUEST_STATUSES:
        flash("Invalid status value.", "danger")
        return redirect(url_for("admin_dashboard") + "#requests-section")

    with db_cursor(commit=True) as cursor:
        cursor.execute(
            "UPDATE blood_requests SET status = %s, admin_note = %s WHERE id = %s",
            (new_status, admin_note, request_id),
        )
        # If transitioning to Fulfilled from non-Fulfilled, adjust inventory stock safely
        if new_status == "Fulfilled" and req_row["status"] != "Fulfilled":
            cursor.execute(
                """
                UPDATE blood_inventory
                SET units_available = GREATEST(0, units_available - %s)
                WHERE blood_group = %s
                """,
                (req_row["units_needed"], req_row["blood_group"]),
            )
    flash(f"Request #{request_id} updated to '{new_status}'.", "success")
    return redirect(url_for("admin_dashboard") + "#requests-section")


@app.route("/admin/request/<int:request_id>/delete", methods=["POST"])
@role_required("admin")
def admin_delete_request(request_id: int):
    execute_query("DELETE FROM blood_requests WHERE id = %s", (request_id,))
    flash(f"Blood request #{request_id} deleted.", "info")
    return redirect(url_for("admin_dashboard") + "#requests-section")


@app.route("/admin/inventory/update", methods=["POST"])
@role_required("admin")
def admin_update_inventory():
    blood_group = request.form.get("blood_group", "").strip()
    units = parse_int(request.form.get("units_available"), min_val=0, max_val=1000)
    threshold = parse_int(request.form.get("min_threshold"), min_val=1, max_val=200)

    if blood_group not in BLOOD_GROUPS or units is None or threshold is None:
        flash("Invalid inventory values.", "danger")
        return redirect(url_for("admin_dashboard") + "#inventory-section")

    execute_query(
        """
        UPDATE blood_inventory
        SET units_available = %s, min_threshold = %s
        WHERE blood_group = %s
        """,
        (units, threshold, blood_group),
    )
    flash(f"Blood bank inventory for {blood_group} updated to {units} unit(s).", "success")
    return redirect(url_for("admin_dashboard") + "#inventory-section")


@app.route("/admin/contact/<int:msg_id>/status", methods=["POST"])
@role_required("admin")
def admin_update_contact_status(msg_id: int):
    new_status = request.form.get("status", "Reviewed").strip()
    if new_status not in ("New", "Reviewed", "Resolved"):
        new_status = "Reviewed"
    execute_query("UPDATE contact_messages SET status = %s WHERE id = %s", (new_status, msg_id))
    flash(f"Inquiry #{msg_id} marked as '{new_status}'.", "success")
    return redirect(url_for("admin_dashboard") + "#inquiries-section")


# -----------------------------------------------------------------------------
# JSON API Endpoints (Charts & Live Availability)
# -----------------------------------------------------------------------------
@app.route("/api/availability")
def api_availability():
    summary = get_blood_availability_summary()
    return jsonify({"blood_groups": summary})


@app.route("/api/admin/stats")
@role_required("admin")
def api_admin_stats():
    summary = get_blood_availability_summary()
    request_breakdown = query_all(
        "SELECT status, COUNT(*) AS total FROM blood_requests GROUP BY status"
    )
    monthly_donations = query_all(
        """
        SELECT DATE_FORMAT(donation_date, '%b %Y') AS month_label,
               DATE_FORMAT(donation_date, '%Y-%m') AS month_sort,
               COUNT(*) AS donation_count,
               COALESCE(SUM(units_donated), 0) AS units_total
        FROM donations
        WHERE status = 'Completed'
        GROUP BY month_sort, month_label
        ORDER BY month_sort ASC
        LIMIT 8
        """
    )

    return jsonify(
        {
            "availability": summary,
            "request_breakdown": request_breakdown,
            "monthly_donations": monthly_donations,
        }
    )


@app.route("/api/donors/search")
def api_search_donors():
    blood_group = request.args.get("blood_group", "").strip()
    location = request.args.get("location", "").strip()

    conditions = ["u.is_active = 1", "d.availability = 'Available'"]
    params = []
    if blood_group in BLOOD_GROUPS:
        conditions.append("d.blood_group = %s")
        params.append(blood_group)
    if location:
        conditions.append("d.location LIKE %s")
        params.append(f"%{location}%")

    rows = query_all(
        f"""
        SELECT d.id, u.full_name, d.blood_group, d.location, d.availability, d.is_verified, d.total_donations
        FROM donors d JOIN users u ON u.id = d.user_id
        WHERE {' AND '.join(conditions)}
        ORDER BY d.is_verified DESC, d.total_donations DESC
        """,
        tuple(params),
    )
    return jsonify({"donors": rows})


# -----------------------------------------------------------------------------
# Error Handlers
# -----------------------------------------------------------------------------
@app.errorhandler(404)
def page_not_found(_err):
    return render_template("error.html", code=404, title="Page Not Found", message="The page you requested could not be found."), 404


@app.errorhandler(500)
def internal_error(err):
    ok, db_msg = check_db_connection()
    msg = (
        f"Database connection issue: {db_msg}. Verify MySQL is running and credentials in .env are correct."
        if not ok
        else "An unexpected server error occurred. Please try again."
    )
    return render_template("error.html", code=500, title="Server Error", message=msg), 500


if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
