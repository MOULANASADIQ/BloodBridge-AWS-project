"""Lightweight JSON API endpoints for inventory and emergency alerts."""

from flask import Blueprint, jsonify

from app.models import get_store
from app.routes.helpers import login_required

api_bp = Blueprint("api", __name__, url_prefix="/api")


@api_bp.route("/inventory")
def get_inventory():
    store = get_store()
    return jsonify({"inventory": store.list_inventory()})


@api_bp.route("/alerts")
@login_required
def get_alerts():
    store = get_store()
    return jsonify({"alerts": store.list_notifications(limit=15)})
