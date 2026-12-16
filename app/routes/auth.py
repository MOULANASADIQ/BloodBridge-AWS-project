"""Authentication routes: registration, login, and logout."""

from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from app.models import get_store
from app.routes.helpers import get_current_user

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if get_current_user():
        return redirect(url_for("main.dashboard"))

    blood_groups = current_app.config["BLOOD_GROUPS"]
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        role = request.form.get("role", "donor")
        blood_group = request.form.get("blood_group", "")
        phone = request.form.get("phone", "").strip()
        city = request.form.get("city", "").strip()

        if role not in ("donor", "recipient"):
            flash("Self-registration is available for donors and recipients.", "danger")
            return render_template("register.html", blood_groups=blood_groups)

        if not name or not email or len(password) < 6:
            flash("Name, valid email, and password (min 6 chars) are required.", "danger")
            return render_template("register.html", blood_groups=blood_groups)

        if blood_group not in blood_groups:
            flash("Please select a valid blood group.", "danger")
            return render_template("register.html", blood_groups=blood_groups)

        store = get_store()
        if store.get_user_by_email(email):
            flash("An account with this email already exists.", "warning")
            return render_template("register.html", blood_groups=blood_groups)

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

    return render_template("register.html", blood_groups=blood_groups)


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
