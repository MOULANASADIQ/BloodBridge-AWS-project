"""Public landing, health check, and role-based dashboard dispatcher."""

from flask import Blueprint, jsonify, redirect, render_template, url_for

from app.models import get_store
from app.routes.helpers import get_current_user, get_effective_role, login_required

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
def index():
    store = get_store()
    inventory = store.list_inventory()
    emergency_requests = [
        r
        for r in store.list_blood_requests(status="pending")
        if r.get("urgency") == "emergency"
    ][:5]
    return render_template(
        "index.html",
        inventory=inventory,
        emergency_requests=emergency_requests,
    )


@main_bp.route("/dashboard")
@login_required
def dashboard():
    user = get_current_user()
    if not user:
        return redirect(url_for("auth.login"))
    role = get_effective_role(user)
    if role == "admin":
        return redirect(url_for("admin.dashboard"))
    if role == "donor":
        return redirect(url_for("donor.dashboard"))
    return redirect(url_for("recipient.dashboard"))


@main_bp.route("/health")
def health():
    """Health check endpoint for EC2 / Nginx / AWS Target Group."""
    return jsonify({"status": "healthy", "service": "bloodbridge"}), 200
