"""Flask application factory for BloodBridge."""

from __future__ import annotations

from flask import Flask
from werkzeug.middleware.proxy_fix import ProxyFix

from app.config import Config
from app.routes.admin import admin_bp
from app.routes.api import api_bp
from app.routes.auth import auth_bp
from app.routes.donor import donor_bp
from app.routes.helpers import get_current_user, get_effective_role
from app.routes.main import main_bp
from app.routes.recipient import recipient_bp


def create_app(test_config: dict | None = None) -> Flask:
    """Create and configure the Flask application instance."""
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config.from_object(Config)

    if test_config:
        app.config.update(test_config)

    # Respect X-Forwarded-* headers from Nginx HTTPS gateway on EC2
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)  # type: ignore[method-assign]

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(donor_bp)
    app.register_blueprint(recipient_bp)
    app.register_blueprint(api_bp)

    @app.context_processor
    def inject_user():
        user = get_current_user()
        return {
            "current_user": user,
            "active_role": get_effective_role(user),
        }

    return app
