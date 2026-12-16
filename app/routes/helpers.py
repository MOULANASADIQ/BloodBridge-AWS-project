"""Authentication, validation, and role-based authorization helpers."""

from __future__ import annotations

import re
from functools import wraps
from typing import Any, Callable

from flask import flash, redirect, session, url_for

from app.models import get_store

MOBILE_REGEX = re.compile(r"^\d{10}$")


def validate_mobile_number(phone: str) -> bool:
    """Return True if phone is an exact 10-digit numeric mobile number."""
    return bool(MOBILE_REGEX.fullmatch(phone.strip()))


def validate_password_strength(password: str) -> list[str]:
    """Return missing password strength requirements; empty list means strong."""
    missing: list[str] = []
    if len(password) < 8:
        missing.append("at least 8 characters")
    if not any(c.isupper() for c in password):
        missing.append("1 uppercase letter (A-Z)")
    if not any(c.islower() for c in password):
        missing.append("1 lowercase letter (a-z)")
    if not any(c.isdigit() for c in password):
        missing.append("1 number (0-9)")
    if not any(not c.isalnum() and not c.isspace() for c in password):
        missing.append("1 special character (@#$%^&*...)")
    return missing


def get_current_user() -> dict[str, Any] | None:
    """Return the currently logged-in user record from the store, or None."""
    user_id = session.get("user_id")
    if not user_id:
        return None
    user = get_store().get_user_by_id(user_id)
    if user is None or user.get("is_blocked"):
        # Clear stale or suspended user session immediately
        session.clear()
        return None
    return user


def login_required(view: Callable) -> Callable:
    """Require an authenticated user session."""

    @wraps(view)
    def wrapped(*args: Any, **kwargs: Any) -> Any:
        if not get_current_user():
            flash("Please log in to continue.", "warning")
            return redirect(url_for("auth.login"))
        return view(*args, **kwargs)

    return wrapped


def get_effective_role(user: dict[str, Any] | None) -> str | None:
    """Return active session role for donor/recipient switching; admin is locked."""
    if not user:
        return None
    if user["role"] == "admin":
        return "admin"
    active = session.get("active_role")
    if active in ("donor", "recipient"):
        return active
    return user["role"]


def role_required(*roles: str) -> Callable:
    """Restrict access to users matching one of the allowed roles."""

    def decorator(view: Callable) -> Callable:
        @wraps(view)
        def wrapped(*args: Any, **kwargs: Any) -> Any:
            user = get_current_user()
            if not user:
                flash("Please log in to continue.", "warning")
                return redirect(url_for("auth.login"))
            if get_effective_role(user) not in roles:
                flash("You do not have permission to access that page.", "danger")
                return redirect(url_for("main.dashboard"))
            return view(*args, **kwargs)

        return wrapped

    return decorator
