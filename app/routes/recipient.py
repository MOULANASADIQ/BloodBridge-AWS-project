"""Recipient routes: submit standard or emergency blood requests and track inventory."""

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for

from app.models import get_store
from app.routes.helpers import get_current_user, role_required, validate_mobile_number
from app.services.notifications import publish_emergency_alert

recipient_bp = Blueprint("recipient", __name__, url_prefix="/recipient")


@recipient_bp.route("/dashboard")
@role_required("recipient")
def dashboard():
    user = get_current_user()
    store = get_store()
    my_requests = store.list_blood_requests(recipient_id=user["user_id"])
    inventory = store.list_inventory()
    notifications = store.list_notifications(role="recipient", limit=10)
    return render_template(
        "recipient_dashboard.html",
        recipient=user,
        my_requests=my_requests,
        inventory=inventory,
        notifications=notifications,
        blood_groups=current_app.config["BLOOD_GROUPS"],
    )


@recipient_bp.route("/request", methods=["POST"])
@role_required("recipient")
def create_request():
    user = get_current_user()
    blood_group = request.form.get("blood_group", "")
    urgency = request.form.get("urgency", "normal")
    hospital_name = request.form.get("hospital_name", "").strip()
    city = request.form.get("city", "").strip() or user.get("city", "")
    contact_phone = request.form.get("contact_phone", "").strip() or user.get("phone", "")
    notes = request.form.get("notes", "").strip()

    if blood_group not in current_app.config["BLOOD_GROUPS"]:
        flash("Please select a valid blood group.", "danger")
        return redirect(url_for("recipient.dashboard"))

    if urgency not in ("normal", "emergency"):
        urgency = "normal"

    try:
        units_needed = int(request.form.get("units_needed", 1))
        if units_needed < 1 or units_needed > 20:
            raise ValueError
    except ValueError:
        flash("Units needed must be between 1 and 20.", "danger")
        return redirect(url_for("recipient.dashboard"))

    if not hospital_name:
        flash("Hospital or clinic name is required.", "danger")
        return redirect(url_for("recipient.dashboard"))

    if not validate_mobile_number(contact_phone):
        flash("Contact mobile number must be a valid 10-digit number.", "danger")
        return redirect(url_for("recipient.dashboard"))

    store = get_store()
    req_item = store.create_blood_request(
        {
            "recipient_id": user["user_id"],
            "recipient_name": user["name"],
            "blood_group": blood_group,
            "units_needed": units_needed,
            "urgency": urgency,
            "hospital_name": hospital_name,
            "city": city,
            "contact_phone": contact_phone,
            "notes": notes,
        }
    )

    if urgency == "emergency":
        publish_emergency_alert(store, req_item)
        flash(
            "Emergency blood request submitted! Matching donors and admins have been alerted.",
            "warning",
        )
    else:
        flash("Blood request submitted successfully.", "success")

    return redirect(url_for("recipient.dashboard"))
