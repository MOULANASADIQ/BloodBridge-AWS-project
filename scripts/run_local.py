"""Run BloodBridge locally with persistent SQLite database storage."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

# Use persistent local SQLite database so changes survive restarts without AWS/Docker
os.environ["STORAGE_BACKEND"] = "sqlite"
os.environ.setdefault("FLASK_ENV", "development")

from app import create_app
from app.models import get_store
from app.services.notifications import publish_emergency_alert


def seed_demo_data(app) -> None:
    """Seed demo inventory, accounts, and sample emergency request on first run only."""
    with app.app_context():
        store = get_store()
        admin_email = os.environ.get("ADMIN_EMAIL", "admin@bloodbridge.org").strip().lower()
        admin_password = os.environ.get("ADMIN_PASSWORD", "ChangeMe123!")

        # Only populate initial demo stock if the database has no units yet
        current_inventory = store.list_inventory()
        if sum(int(item["units_available"]) for item in current_inventory) == 0 and not store.list_users(
            role="admin"
        ):
            initial_stock = {
                "A+": (14, 5),
                "A-": (4, 5),
                "B+": (11, 5),
                "B-": (3, 5),
                "AB+": (7, 4),
                "AB-": (2, 4),
                "O+": (18, 6),
                "O-": (3, 6),
            }
            for bg, (units, threshold) in initial_stock.items():
                store.update_inventory(bg, units, threshold, "seed")

        if not store.get_user_by_email(admin_email) and not store.list_users(role="admin"):
            store.create_user(
                {
                    "user_id": "demo-admin",
                    "name": "BloodBridge Admin",
                    "email": admin_email,
                    "password": admin_password,
                    "role": "admin",
                    "blood_group": "",
                    "city": "HQ",
                    "is_available": False,
                }
            )

        if not store.get_user_by_email("donor@bloodbridge.org"):
            donor = store.create_user(
                {
                    "user_id": "demo-donor",
                    "name": "Alex Rivera",
                    "email": "donor@bloodbridge.org",
                    "password": "DonorPass123!",
                    "role": "donor",
                    "blood_group": "O-",
                    "phone": "9876543210",
                    "city": "Seattle",
                    "is_available": True,
                }
            )
            store.create_schedule(
                {
                    "donor_id": donor["user_id"],
                    "donor_name": donor["name"],
                    "blood_group": donor["blood_group"],
                    "scheduled_date": "2026-12-20",
                    "time_slot": "09:00 - 11:00",
                    "center_name": "Seattle Central Blood Bank",
                }
            )

        if not store.get_user_by_email("recipient@bloodbridge.org"):
            recipient = store.create_user(
                {
                    "user_id": "demo-recipient",
                    "name": "Metro General Hospital",
                    "email": "recipient@bloodbridge.org",
                    "password": "RecipientPass123!",
                    "role": "recipient",
                    "blood_group": "O-",
                    "phone": "9876543211",
                    "city": "Seattle",
                }
            )
            req = store.create_blood_request(
                {
                    "recipient_id": recipient["user_id"],
                    "recipient_name": recipient["name"],
                    "blood_group": "O-",
                    "units_needed": 2,
                    "urgency": "emergency",
                    "hospital_name": "Metro General Hospital",
                    "city": "Seattle",
                    "contact_phone": "9876543211",
                    "notes": "Urgent Trauma ICU requirement",
                }
            )
            publish_emergency_alert(store, req)


def _get_lan_ip() -> str | None:
    """Detect the active local LAN IPv4 address for mobile/same-Wi-Fi access."""
    import socket

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))
            return sock.getsockname()[0]
    except OSError:
        return None


def main() -> None:
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "5000"))
    app = create_app({"STORAGE_BACKEND": "sqlite"})
    seed_demo_data(app)
    print(f"Local SQLite database: {app.config['SQLITE_DB_PATH']}")
    print(f"BloodBridge running locally at http://127.0.0.1:{port}")
    lan_ip = _get_lan_ip()
    if lan_ip:
        print(f"Open on mobile (same Wi-Fi/hotspot): http://{lan_ip}:{port}")
    app.run(host=host, port=port, debug=False, use_reloader=False)


if __name__ == "__main__":
    main()
