"""Automated test suite for BloodBridge Flask application."""

import pytest

from app import create_app
from app.models import get_store


@pytest.fixture()
def app():
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret",
            "STORAGE_BACKEND": "memory",
        }
    )
    with app.app_context():
        store = get_store()
        store.create_user(
            {
                "name": "Admin User",
                "email": "admin@bloodbridge.org",
                "password": "AdminPassword123!",
                "role": "admin",
                "blood_group": "",
                "city": "HQ",
            }
        )
    return app


@pytest.fixture()
def client(app):
    return app.test_client()


def _login(client, email: str, password: str):
    return client.post(
        "/auth/login",
        data={"email": email, "password": password},
        follow_redirects=True,
    )


def test_health_and_home(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.get_json()["status"] == "healthy"

    home = client.get("/")
    assert home.status_code == 200
    assert b"Live Blood Bank Inventory" in home.data
    assert b"O-" in home.data


def test_donor_registration_scheduling_and_rbac(client):
    res = client.post(
        "/auth/register",
        data={
            "role": "donor",
            "name": "Alice Donor",
            "email": "alice@example.com",
            "blood_group": "O-",
            "phone": "9876543210",
            "city": "Seattle",
            "password": "Secret@123",
        },
        follow_redirects=True,
    )
    assert res.status_code == 200
    assert b"Donor Portal" in res.data

    # RBAC: donor cannot access admin dashboard
    admin_attempt = client.get("/admin/dashboard", follow_redirects=True)
    assert b"You do not have permission" in admin_attempt.data

    # Schedule donation
    sched = client.post(
        "/donor/schedule",
        data={
            "scheduled_date": "2026-12-20",
            "time_slot": "09:00 - 11:00",
            "center_name": "Downtown Blood Center",
        },
        follow_redirects=True,
    )
    assert b"Donation appointment scheduled successfully" in sched.data
    assert b"Downtown Blood Center" in sched.data

    # Toggle availability
    avail = client.post("/donor/availability", follow_redirects=True)
    assert b"Unavailable" in avail.data


def test_emergency_request_and_admin_fulfillment_flow(client):
    # Register donor with matching blood group O+
    client.post(
        "/auth/register",
        data={
            "role": "donor",
            "name": "Bob Donor",
            "email": "bob@example.com",
            "blood_group": "O+",
            "phone": "9876543211",
            "city": "Austin",
            "password": "Secret@123",
        },
    )
    client.post("/auth/logout")

    # Register recipient and submit emergency request
    client.post(
        "/auth/register",
        data={
            "role": "recipient",
            "name": "City Hospital",
            "email": "hospital@example.com",
            "blood_group": "O+",
            "phone": "9876543212",
            "city": "Austin",
            "password": "Secret@123",
        },
    )
    req_res = client.post(
        "/recipient/request",
        data={
            "blood_group": "O+",
            "units_needed": "2",
            "urgency": "emergency",
            "hospital_name": "Austin General",
            "city": "Austin",
            "contact_phone": "9876543212",
            "notes": "ER Trauma",
        },
        follow_redirects=True,
    )
    assert b"Emergency blood request submitted" in req_res.data
    assert b"Austin General" in req_res.data
    client.post("/auth/logout")

    # Matching donor sees emergency notification
    _login(client, "bob@example.com", "Secret@123")
    donor_dash = client.get("/donor/dashboard")
    assert b"URGENT: O+ Blood Needed" in donor_dash.data
    client.post("/auth/logout")

    # Admin updates inventory and fulfills the request
    _login(client, "admin@bloodbridge.org", "AdminPassword123!")
    client.post(
        "/admin/inventory/update",
        data={"blood_group": "O+", "units_available": "10", "min_threshold": "3"},
        follow_redirects=True,
    )

    api_inv = client.get("/api/inventory").get_json()["inventory"]
    o_pos = next(item for item in api_inv if item["blood_group"] == "O+")
    assert o_pos["units_available"] == 10

    # Find request ID via store
    with client.application.app_context():
        reqs = get_store().list_blood_requests()
        req_id = reqs[0]["request_id"]

    fulfill_res = client.post(
        f"/admin/requests/{req_id}/status",
        data={"status": "fulfilled"},
        follow_redirects=True,
    )
    assert b"Blood request marked as fulfilled" in fulfill_res.data

    # Inventory should be deducted by 2 -> 8 units remaining
    api_inv_after = client.get("/api/inventory").get_json()["inventory"]
    o_pos_after = next(item for item in api_inv_after if item["blood_group"] == "O+")
    assert o_pos_after["units_available"] == 8


def test_stale_session_does_not_loop(client):
    with client.session_transaction() as sess:
        sess["user_id"] = "non-existent-user-id"
        sess["user_role"] = "admin"

    login_res = client.get("/auth/login", follow_redirects=True)
    assert login_res.status_code == 200
    assert b"Sign In to BloodBridge" in login_res.data

    dash_res = client.get("/dashboard", follow_redirects=True)
    assert dash_res.status_code == 200
    assert b"Sign In to BloodBridge" in dash_res.data


def test_sqlite_store_persistence(tmp_path):
    from app.models.db import _SQLITE_STORES

    db_file = str(tmp_path / "test_bloodbridge.db")

    app1 = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret",
            "STORAGE_BACKEND": "sqlite",
            "SQLITE_DB_PATH": db_file,
        }
    )
    c1 = app1.test_client()
    c1.post(
        "/auth/register",
        data={
            "role": "donor",
            "name": "Persistent Donor",
            "email": "persist@example.com",
            "blood_group": "B+",
            "phone": "9876543213",
            "city": "Portland",
            "password": "Secret@123",
        },
        follow_redirects=True,
    )
    with app1.app_context():
        get_store().update_inventory("B+", 22, 5, "test-admin")

    # Simulate server restart by clearing cached SQLiteStore instance
    _SQLITE_STORES.pop(db_file, None)

    app2 = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret",
            "STORAGE_BACKEND": "sqlite",
            "SQLITE_DB_PATH": db_file,
        }
    )
    c2 = app2.test_client()
    login_res = _login(c2, "persist@example.com", "Secret@123")
    assert b"Donor Portal" in login_res.data

    inv = c2.get("/api/inventory").get_json()["inventory"]
    b_pos = next(item for item in inv if item["blood_group"] == "B+")
    assert b_pos["units_available"] == 22


def test_registration_validation_rules(client):
    # Invalid 2-digit mobile number rejected
    bad_phone = client.post(
        "/auth/register",
        data={
            "role": "donor",
            "name": "Test User",
            "email": "badphone@example.com",
            "blood_group": "AB-",
            "phone": "45",
            "city": "Seattle",
            "password": "Strong@123",
        },
        follow_redirects=True,
    )
    assert b"Mobile number must be an exact 10-digit number" in bad_phone.data

    # Weak passwords rejected (missing uppercase, number, special char, etc.)
    for weak_pw in ("sadiqr", "abcdefgh", "Abcdefgh", "Abcdefg1", "abc@1234"):
        bad_pw = client.post(
            "/auth/register",
            data={
                "role": "donor",
                "name": "Test User",
                "email": "weakpw@example.com",
                "blood_group": "AB-",
                "phone": "9876543210",
                "city": "Seattle",
                "password": weak_pw,
            },
            follow_redirects=True,
        )
        assert b"Password must contain:" in bad_pw.data

    # Strong password + 10-digit phone succeeds
    ok = client.post(
        "/auth/register",
        data={
            "role": "donor",
            "name": "Test User",
            "email": "valid@example.com",
            "blood_group": "AB-",
            "phone": "9876543210",
            "city": "Seattle",
            "password": "Strong@123",
        },
        follow_redirects=True,
    )
    assert b"Donor Portal" in ok.data


def test_dual_role_switch_between_donor_and_recipient(client):
    # Register once as donor
    reg = client.post(
        "/auth/register",
        data={
            "role": "donor",
            "name": "Dual User",
            "email": "dual@example.com",
            "blood_group": "A+",
            "phone": "9876543219",
            "city": "Boston",
            "password": "Strong@123",
        },
        follow_redirects=True,
    )
    assert b"Donor Portal" in reg.data

    # Switch to recipient mode using the same account
    sw = client.post("/auth/switch-role", data={"target_role": "recipient"}, follow_redirects=True)
    assert b"Recipient Portal" in sw.data
    assert b"Switched to Recipient Mode" in sw.data

    # Submit blood request from the same account
    req_res = client.post(
        "/recipient/request",
        data={
            "blood_group": "A+",
            "units_needed": "1",
            "urgency": "normal",
            "hospital_name": "Boston Medical",
            "city": "Boston",
            "contact_phone": "9876543219",
        },
        follow_redirects=True,
    )
    assert b"Blood request submitted successfully" in req_res.data
    assert b"Boston Medical" in req_res.data

    # Cannot switch to admin
    admin_try = client.get("/admin/dashboard", follow_redirects=True)
    assert b"You do not have permission" in admin_try.data

    # Switch back to donor mode
    back = client.post("/auth/switch-role", data={"target_role": "donor"}, follow_redirects=True)
    assert b"Donor Portal" in back.data
    client.post("/auth/logout")

    # Admin cannot switch away from admin role
    _login(client, "admin@bloodbridge.org", "AdminPassword123!")
    admin_sw = client.post("/auth/switch-role", data={"target_role": "donor"}, follow_redirects=True)
    assert b"Administrator Control Center" in admin_sw.data


def test_admin_block_and_unblock_user(app):
    abuser_client = app.test_client()
    admin_client = app.test_client()

    # Register abusive recipient in one browser session
    reg = abuser_client.post(
        "/auth/register",
        data={
            "role": "recipient",
            "name": "Spam User",
            "email": "abuser@example.com",
            "blood_group": "O+",
            "phone": "9876543218",
            "city": "Miami",
            "password": "Strong@123",
        },
        follow_redirects=True,
    )
    assert b"Recipient Portal" in reg.data

    with app.app_context():
        abuser = get_store().get_user_by_email("abuser@example.com")
        admin = get_store().get_user_by_email("admin@bloodbridge.org")
        abuser_id = abuser["user_id"]
        admin_id = admin["user_id"]

    # Admin blocks abuser
    _login(admin_client, "admin@bloodbridge.org", "AdminPassword123!")
    blk = admin_client.post(
        f"/admin/users/{abuser_id}/block",
        data={"action": "block"},
        follow_redirects=True,
    )
    assert b"has been blocked" in blk.data

    # Admin cannot block an admin account
    self_blk = admin_client.post(
        f"/admin/users/{admin_id}/block",
        data={"action": "block"},
        follow_redirects=True,
    )
    assert b"Cannot modify that account" in self_blk.data

    # Abuser's active session is immediately terminated when trying to submit a request
    spam_attempt = abuser_client.post(
        "/recipient/request",
        data={
            "blood_group": "O+",
            "units_needed": "1",
            "urgency": "emergency",
            "hospital_name": "Fake Hospital",
            "city": "Miami",
            "contact_phone": "9876543218",
        },
        follow_redirects=True,
    )
    assert b"Sign In to BloodBridge" in spam_attempt.data

    # Abuser cannot log back in while blocked
    relogin = _login(abuser_client, "abuser@example.com", "Strong@123")
    assert b"Your account has been suspended by an administrator" in relogin.data

    # Admin unblocks abuser
    unblk = admin_client.post(
        f"/admin/users/{abuser_id}/block",
        data={"action": "unblock"},
        follow_redirects=True,
    )
    assert b"has been unblocked" in unblk.data

    # Abuser can now sign in again
    ok_login = _login(abuser_client, "abuser@example.com", "Strong@123")
    assert b"Recipient Portal" in ok_login.data


def test_admin_live_api_reflects_new_requests(app):
    recipient_client = app.test_client()
    admin_client = app.test_client()

    # Non-admin cannot access /admin/api/live
    recipient_client.post(
        "/auth/register",
        data={
            "role": "recipient",
            "name": "Live Clinic",
            "email": "clinic@example.com",
            "blood_group": "A-",
            "phone": "9876543222",
            "city": "Denver",
            "password": "Strong@123",
        },
    )
    denied = recipient_client.get("/admin/api/live")
    assert denied.status_code == 302

    _login(admin_client, "admin@bloodbridge.org", "AdminPassword123!")
    initial = admin_client.get("/admin/api/live").get_json()
    assert initial["stats"]["pending_requests"] == 0
    assert initial["stats"]["emergency_pending"] == 0
    assert all("password_hash" not in u for u in initial["managed_users"])

    # Recipient submits an emergency request
    recipient_client.post(
        "/recipient/request",
        data={
            "blood_group": "A-",
            "units_needed": "3",
            "urgency": "emergency",
            "hospital_name": "Denver ER",
            "city": "Denver",
            "contact_phone": "9876543222",
        },
    )

    updated = admin_client.get("/admin/api/live").get_json()
    assert updated["stats"]["pending_requests"] == 1
    assert updated["stats"]["emergency_pending"] == 1
    assert updated["requests_list"][0]["hospital_name"] == "Denver ER"





