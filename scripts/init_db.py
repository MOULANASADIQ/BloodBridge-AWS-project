"""Initialize Amazon DynamoDB tables (if missing) and seed default inventory + admin user."""

import os
import sys
from pathlib import Path

# Allow running directly as `python scripts/init_db.py`
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from botocore.exceptions import ClientError

from app import create_app
from app.aws_clients import get_dynamodb_client
from app.models import get_store


def create_tables_if_not_exist(app) -> None:
    """Create the 5 BloodBridge DynamoDB tables and wait for them to become ACTIVE."""
    client = get_dynamodb_client()

    definitions = [
        {
            "TableName": app.config["DDB_USERS_TABLE"],
            "BillingMode": "PAY_PER_REQUEST",
            "AttributeDefinitions": [
                {"AttributeName": "user_id", "AttributeType": "S"},
                {"AttributeName": "email", "AttributeType": "S"},
                {"AttributeName": "role", "AttributeType": "S"},
            ],
            "KeySchema": [{"AttributeName": "user_id", "KeyType": "HASH"}],
            "GlobalSecondaryIndexes": [
                {
                    "IndexName": "email-index",
                    "KeySchema": [{"AttributeName": "email", "KeyType": "HASH"}],
                    "Projection": {"ProjectionType": "ALL"},
                },
                {
                    "IndexName": "role-index",
                    "KeySchema": [{"AttributeName": "role", "KeyType": "HASH"}],
                    "Projection": {"ProjectionType": "ALL"},
                },
            ],
        },
        {
            "TableName": app.config["DDB_INVENTORY_TABLE"],
            "BillingMode": "PAY_PER_REQUEST",
            "AttributeDefinitions": [{"AttributeName": "blood_group", "AttributeType": "S"}],
            "KeySchema": [{"AttributeName": "blood_group", "KeyType": "HASH"}],
        },
        {
            "TableName": app.config["DDB_REQUESTS_TABLE"],
            "BillingMode": "PAY_PER_REQUEST",
            "AttributeDefinitions": [
                {"AttributeName": "request_id", "AttributeType": "S"},
                {"AttributeName": "recipient_id", "AttributeType": "S"},
                {"AttributeName": "status", "AttributeType": "S"},
            ],
            "KeySchema": [{"AttributeName": "request_id", "KeyType": "HASH"}],
            "GlobalSecondaryIndexes": [
                {
                    "IndexName": "recipient-index",
                    "KeySchema": [{"AttributeName": "recipient_id", "KeyType": "HASH"}],
                    "Projection": {"ProjectionType": "ALL"},
                },
                {
                    "IndexName": "status-index",
                    "KeySchema": [{"AttributeName": "status", "KeyType": "HASH"}],
                    "Projection": {"ProjectionType": "ALL"},
                },
            ],
        },
        {
            "TableName": app.config["DDB_SCHEDULES_TABLE"],
            "BillingMode": "PAY_PER_REQUEST",
            "AttributeDefinitions": [
                {"AttributeName": "schedule_id", "AttributeType": "S"},
                {"AttributeName": "donor_id", "AttributeType": "S"},
            ],
            "KeySchema": [{"AttributeName": "schedule_id", "KeyType": "HASH"}],
            "GlobalSecondaryIndexes": [
                {
                    "IndexName": "donor-index",
                    "KeySchema": [{"AttributeName": "donor_id", "KeyType": "HASH"}],
                    "Projection": {"ProjectionType": "ALL"},
                }
            ],
        },
        {
            "TableName": app.config["DDB_NOTIFICATIONS_TABLE"],
            "BillingMode": "PAY_PER_REQUEST",
            "AttributeDefinitions": [{"AttributeName": "notification_id", "AttributeType": "S"}],
            "KeySchema": [{"AttributeName": "notification_id", "KeyType": "HASH"}],
        },
    ]

    for table_def in definitions:
        name = table_def["TableName"]
        try:
            client.describe_table(TableName=name)
            print(f"[OK] Table already exists: {name}")
            continue
        except ClientError as exc:
            if exc.response["Error"]["Code"] != "ResourceNotFoundException":
                print(f"[ERROR] Failed checking {name}: {exc}")
                raise
        try:
            client.create_table(**table_def)
            print(f"[CREATED] Waiting for table {name} to become ACTIVE...")
            waiter = client.get_waiter("table_exists")
            waiter.wait(TableName=name)
            print(f"[ACTIVE] {name}")
        except ClientError as exc:
            print(f"[ERROR] Failed creating {name}: {exc}")
            raise


def seed_initial_data(app) -> None:
    """Seed all 8 blood groups and a default administrator account."""
    store = get_store()
    store.ensure_default_inventory(app.config["BLOOD_GROUPS"], app.config["LOW_STOCK_DEFAULT"])
    print("[OK] Seeded default blood group inventory.")

    admin_email = os.environ.get("ADMIN_EMAIL", "admin@bloodbridge.org").strip().lower()
    admin_password = os.environ.get("ADMIN_PASSWORD", "ChangeMe123!")
    if not store.get_user_by_email(admin_email):
        store.create_user(
            {
                "name": "BloodBridge Admin",
                "email": admin_email,
                "password": admin_password,
                "role": "admin",
                "blood_group": "",
                "phone": "",
                "city": "HQ",
                "is_available": False,
            }
        )
        print(f"[SEEDED] Admin user created: {admin_email}")
    else:
        print(f"[OK] Admin user already exists: {admin_email}")


def main() -> None:
    app = create_app()
    with app.app_context():
        if app.config["STORAGE_BACKEND"] == "dynamodb":
            create_tables_if_not_exist(app)
        seed_initial_data(app)


if __name__ == "__main__":
    main()
