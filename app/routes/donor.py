"""Donor routes: donation scheduling, availability toggle, and matching emergency alerts."""

from flask import Blueprint, flash, redirect, render_template, request, url_for

from app.models import get_store
from app.routes.helpers import get_current_user, role_required

donor_bp = Blueprint("donor", __name__, url_prefix="/donor")


@donor_bp.route("/dashboard")
@role_required("donor")
def dashboard():
    user = get_current_user()
    store = get_store()
    schedules = store.list_schedules(donor_id=user["user_id"])
    notifications = store.list_notifications(
        role="donor", blood_group=user.get("blood_group"), limit=15
    )
    matching_requests = [
        r
        for r in store.list_blood_requests(status="pending")
        if r["blood_group"] == user.get("blood_group")
    ]
    return render_template(
        "donor_dashboard.html",
        donor=user,
        schedules=schedules,
        notifications=notifications,
        matching_requests=matching_requests,
    )


@donor_bp.route("/availability", methods=["POST"])
@role_required("donor")
def toggle_availability():
    user = get_current_user()
    store = get_store()
    new_state = not bool(user.get("is_available", True))
    store.update_user_availability(user["user_id"], new_state)
    flash(
        f"Donation availability set to {'Available' if new_state else 'Unavailable'}.",
        "success",
    )
    return redirect(url_for("donor.dashboard"))


@donor_bp.route("/schedule", methods=["POST"])
@role_required("donor")
def create_schedule():
    user = get_current_user()
    scheduled_date = request.form.get("scheduled_date", "").strip()
    time_slot = request.form.get("time_slot", "").strip()
    center_name = request.form.get("center_name", "").strip()

    if not scheduled_date or not time_slot or not center_name:
        flash("Date, time slot, and blood center are required.", "danger")
        return redirect(url_for("donor.dashboard"))

    store = get_store()
    store.create_schedule(
        {
            "donor_id": user["user_id"],
            "donor_name": user["name"],
            "blood_group": user["blood_group"],
            "scheduled_date": scheduled_date,
            "time_slot": time_slot,
            "center_name": center_name,
        }
    )
    flash("Donation appointment scheduled successfully.", "success")
    return redirect(url_for("donor.dashboard"))


@donor_bp.route("/schedule/<schedule_id>/cancel", methods=["POST"])
@role_required("donor")
def cancel_schedule(schedule_id: str):
    user = get_current_user()
    store = get_store()
    schedule = store.get_schedule(schedule_id)
    if not schedule or schedule["donor_id"] != user["user_id"]:
        flash("Appointment not found.", "danger")
        return redirect(url_for("donor.dashboard"))

    if schedule["status"] == "scheduled":
        store.update_schedule_status(schedule_id, "cancelled")
        flash("Appointment cancelled.", "info")
    return redirect(url_for("donor.dashboard"))
