"""Authentication routes: registration, login, and logout."""

from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from app.models import get_store
from app.routes.helpers import (
    get_current_user,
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
            flash("An account with this email already exists.", "warning")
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

        session.clear()
        session["user_id"] = user["user_id"]
        session["user_role"] = user["role"]
        flash(f"Signed in as {user['name']}.", "success")
        return redirect(url_for("main.dashboard"))

    return render_template("login.html")


@auth_bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been signed out.", "info")
    return redirect(url_for("main.index"))
