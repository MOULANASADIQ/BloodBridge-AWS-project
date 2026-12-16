"""Authentication and role-based authorization helpers."""

from functools import wraps
from typing import Any, Callable

from flask import flash, redirect, session, url_for

from app.models import get_store


def get_current_user() -> dict[str, Any] | None:
    """Return the currently logged-in user record from the store, or None."""
    user_id = session.get("user_id")
    if not user_id:
        return None
    user = get_store().get_user_by_id(user_id)
    if user is None:
        # Clear stale session cookie (e.g., after local server restart or deleted user)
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


def role_required(*roles: str) -> Callable:
    """Restrict access to users matching one of the allowed roles."""

    def decorator(view: Callable) -> Callable:
        @wraps(view)
        def wrapped(*args: Any, **kwargs: Any) -> Any:
            user = get_current_user()
            if not user:
                flash("Please log in to continue.", "warning")
                return redirect(url_for("auth.login"))
            if user["role"] not in roles:
                flash("You do not have permission to access that page.", "danger")
                return redirect(url_for("main.dashboard"))
            return view(*args, **kwargs)

        return wrapped

    return decorator
