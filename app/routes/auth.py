"""Authentication routes: registration, login, and logout."""

from __future__ import annotations

from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from app.models import get_store
from app.routes.helpers import (
    get_current_user,
    get_effective_role,
    login_required,
    validate_mobile_number,
    validate_password_strength,
)

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if get_current_user():
        return redirect(url_for("main.dashboard"))

    blood_groups = current_app.config["BLOOD_GROUPS"]
    form_data: dict[str, str] = {}

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        role = request.form.get("role", "donor")
        blood_group = request.form.get("blood_group", "")
        phone = request.form.get("phone", "").strip()
        city = request.form.get("city", "").strip()

        form_data = {
            "name": name,
            "email": email,
            "role": role,
            "blood_group": blood_group,
            "phone": phone,
            "city": city,
        }

        if role not in ("donor", "recipient"):
            flash("Self-registration is available for donors and recipients.", "danger")
            return render_template("register.html", blood_groups=blood_groups, form_data=form_data)

        if not name or not email:
            flash("Full name and email address are required.", "danger")
            return render_template("register.html", blood_groups=blood_groups, form_data=form_data)

        if not validate_mobile_number(phone):
            flash("Mobile number must be an exact 10-digit number (digits only).", "danger")
            return render_template("register.html", blood_groups=blood_groups, form_data=form_data)

        missing_pw = validate_password_strength(password)
        if missing_pw:
            flash(
                "Password must contain: " + ", ".join(missing_pw) + ".",
                "danger",
            )
            return render_template("register.html", blood_groups=blood_groups, form_data=form_data)

        if blood_group not in blood_groups:
            flash("Please select a valid blood group.", "danger")
            return render_template("register.html", blood_groups=blood_groups, form_data=form_data)

        store = get_store()
        if store.get_user_by_email(email):
            flash(
                "An account with this email already exists. Please sign in — you can both donate and request blood from one account.",
                "warning",
            )
            return render_template("register.html", blood_groups=blood_groups, form_data=form_data)

        user = store.create_user(
            {
                "name": name,
                "email": email,
                "password": password,
                "role": role,
                "blood_group": blood_group,
                "phone": phone,
                "city": city,
                "is_available": True,
            }
        )
        session.clear()
        session["user_id"] = user["user_id"]
        session["user_role"] = user["role"]
        session["active_role"] = user["role"]
        flash(f"Welcome to BloodBridge, {user['name']}!", "success")
        return redirect(url_for("main.dashboard"))

    return render_template("register.html", blood_groups=blood_groups, form_data=form_data)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if get_current_user():
        return redirect(url_for("main.dashboard"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        store = get_store()
        user = store.get_user_by_email(email)

        if not user or not check_password_hash(user["password_hash"], password):
            flash("Invalid email or password.", "danger")
            return render_template("login.html")

        if user.get("is_blocked"):
            flash("Your account has been suspended by an administrator.", "danger")
            return render_template("login.html")

        session.clear()
        session["user_id"] = user["user_id"]
        session["user_role"] = user["role"]
        session["active_role"] = user["role"]
        flash(f"Signed in as {user['name']}.", "success")
        return redirect(url_for("main.dashboard"))

    return render_template("login.html")


@auth_bp.route("/switch-role", methods=["POST"])
@login_required
def switch_role():
    """Allow donors and recipients to switch between Donor and Recipient portals."""
    user = get_current_user()
    if not user or user["role"] == "admin":
        flash("Role switching is available for donor and recipient accounts only.", "warning")
        return redirect(url_for("main.dashboard"))

    current_role = get_effective_role(user)
    target = request.form.get("target_role", "").strip().lower()
    if target not in ("donor", "recipient"):
        target = "recipient" if current_role == "donor" else "donor"

    session["active_role"] = target
    if target == "recipient":
        flash("Switched to Recipient Mode — you can now submit blood requests.", "info")
    else:
        flash("Switched to Donor Mode — you can schedule blood donations.", "info")
    return redirect(url_for("main.dashboard"))


@auth_bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been signed out.", "info")
    return redirect(url_for("main.index"))
