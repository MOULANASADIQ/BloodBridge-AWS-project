import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent


class Config:
    """Application configuration loaded from environment variables."""

    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-insecure-secret-key-change-me")
    # "dynamodb" (AWS/DynamoDB Local), "sqlite" (local file DB), or "memory" (tests)
    STORAGE_BACKEND = os.environ.get("STORAGE_BACKEND", "dynamodb").lower()
    SQLITE_DB_PATH = os.environ.get(
        "SQLITE_DB_PATH", str(BASE_DIR / "instance" / "bloodbridge.db")
    )

    AWS_REGION = os.environ.get("AWS_REGION", "us-east-1")
    DYNAMODB_ENDPOINT_URL = os.environ.get("DYNAMODB_ENDPOINT_URL") or None

    DDB_USERS_TABLE = os.environ.get("DDB_USERS_TABLE", "BloodBridge_Users")
    DDB_INVENTORY_TABLE = os.environ.get("DDB_INVENTORY_TABLE", "BloodBridge_Inventory")
    DDB_REQUESTS_TABLE = os.environ.get("DDB_REQUESTS_TABLE", "BloodBridge_Requests")
    DDB_SCHEDULES_TABLE = os.environ.get("DDB_SCHEDULES_TABLE", "BloodBridge_Schedules")
    DDB_NOTIFICATIONS_TABLE = os.environ.get(
        "DDB_NOTIFICATIONS_TABLE", "BloodBridge_Notifications"
    )

    SNS_TOPIC_ARN = os.environ.get("SNS_TOPIC_ARN") or None

    # Security settings for HTTPS behind Nginx
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "false").lower() == "true"

    BLOOD_GROUPS = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]
    LOW_STOCK_DEFAULT = 5
