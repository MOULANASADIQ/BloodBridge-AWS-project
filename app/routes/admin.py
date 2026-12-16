"""Administrator routes: inventory management, blood requests, schedules, and alerts."""

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for

from app.models import get_store
from app.routes.helpers import get_current_user, role_required
from app.services.notifications import publish_low_stock_alert

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.route("/dashboard")
@role_required("admin")
def dashboard():
    store = get_store()
    inventory = store.list_inventory()
    requests_list = store.list_blood_requests()
    schedules = store.list_schedules()
    donors = store.list_users(role="donor")
    recipients = store.list_users(role="recipient")
    notifications = store.list_notifications(role="admin", limit=10)

    stats = {
        "total_units": sum(int(item["units_available"]) for item in inventory),
        "pending_requests": sum(1 for r in requests_list if r["status"] == "pending"),
        "emergency_pending": sum(
            1 for r in requests_list if r["status"] == "pending" and r["urgency"] == "emergency"
        ),
        "active_donors": sum(1 for d in donors if d.get("is_available")),
        "scheduled_donations": sum(1 for s in schedules if s["status"] == "scheduled"),
    }

    return render_template(
        "admin_dashboard.html",
        inventory=inventory,
        requests_list=requests_list,
        schedules=schedules,
        donors=donors,
        recipients=recipients,
        notifications=notifications,
        stats=stats,
    )


@admin_bp.route("/inventory/update", methods=["POST"])
@role_required("admin")
def update_inventory():
    user = get_current_user()
    blood_group = request.form.get("blood_group", "")
    if blood_group not in current_app.config["BLOOD_GROUPS"]:
        flash("Invalid blood group.", "danger")
        return redirect(url_for("admin.dashboard"))

    try:
        units = int(request.form.get("units_available", 0))
        threshold = int(request.form.get("min_threshold", 5))
    except ValueError:
        flash("Units and threshold must be valid numbers.", "danger")
        return redirect(url_for("admin.dashboard"))

    store = get_store()
    updated = store.update_inventory(blood_group, units, threshold, user["email"])
    publish_low_stock_alert(store, updated)
    flash(f"Updated {blood_group} inventory to {updated['units_available']} units.", "success")
    return redirect(url_for("admin.dashboard"))


@admin_bp.route("/requests/<request_id>/status", methods=["POST"])
@role_required("admin")
def update_request_status(request_id: str):
    user = get_current_user()
    new_status = request.form.get("status", "")
    if new_status not in ("approved", "fulfilled", "rejected"):
        flash("Invalid status transition.", "danger")
        return redirect(url_for("admin.dashboard"))

    store = get_store()
    blood_req = store.get_blood_request(request_id)
    if not blood_req:
        flash("Blood request not found.", "danger")
        return redirect(url_for("admin.dashboard"))

    # When fulfilling a request, check and deduct inventory units
    if new_status == "fulfilled" and blood_req["status"] != "fulfilled":
        inv = store.get_inventory_item(blood_req["blood_group"])
        available = int(inv["units_available"]) if inv else 0
        needed = int(blood_req["units_needed"])
        if available < needed:
            flash(
                f"Insufficient {blood_req['blood_group']} inventory "
                f"(available: {available}, needed: {needed}).",
                "danger",
            )
            return redirect(url_for("admin.dashboard"))
        updated_inv = store.adjust_inventory_delta(
            blood_req["blood_group"], -needed, user["email"]
        )
        publish_low_stock_alert(store, updated_inv)

    store.update_blood_request_status(request_id, new_status, user["email"])
    store.create_notification(
        {
            "target_role": "recipient",
            "blood_group": blood_req["blood_group"],
            "title": f"Request {new_status.title()}: {blood_req['blood_group']}",
            "message": (
                f"Your request for {blood_req['units_needed']} unit(s) of "
                f"{blood_req['blood_group']} has been marked {new_status}."
            ),
            "urgency": "normal",
            "request_id": request_id,
        }
    )
    flash(f"Blood request marked as {new_status}.", "success")
    return redirect(url_for("admin.dashboard"))


@admin_bp.route("/schedules/<schedule_id>/status", methods=["POST"])
@role_required("admin")
def update_schedule_status(schedule_id: str):
    user = get_current_user()
    new_status = request.form.get("status", "")
    if new_status not in ("completed", "cancelled"):
        flash("Invalid schedule status.", "danger")
        return redirect(url_for("admin.dashboard"))

    store = get_store()
    schedule = store.get_schedule(schedule_id)
    if not schedule:
        flash("Schedule not found.", "danger")
        return redirect(url_for("admin.dashboard"))

    if new_status == "completed" and schedule["status"] != "completed":
        store.adjust_inventory_delta(schedule["blood_group"], 1, user["email"])

    store.update_schedule_status(schedule_id, new_status)
    flash(f"Donation appointment marked {new_status}.", "success")
    return redirect(url_for("admin.dashboard"))


@admin_bp.route("/alerts/broadcast", methods=["POST"])
@role_required("admin")
def broadcast_alert():
    title = request.form.get("title", "").strip()
    message = request.form.get("message", "").strip()
    blood_group = request.form.get("blood_group", "").strip()

    if not title or not message:
        flash("Alert title and message are required.", "danger")
        return redirect(url_for("admin.dashboard"))

    store = get_store()
    store.create_notification(
        {
            "target_role": "donor",
            "blood_group": blood_group,
            "title": title,
            "message": message,
            "urgency": "emergency",
        }
    )
    flash("Emergency alert sent to donors.", "success")
    return redirect(url_for("admin.dashboard"))
