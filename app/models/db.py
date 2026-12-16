"""Repository layer supporting Amazon DynamoDB and an in-memory fallback for local tests."""

from __future__ import annotations

import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from boto3.dynamodb.conditions import Key
from flask import current_app
from werkzeug.security import generate_password_hash

from app.aws_clients import get_dynamodb_resource


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


def _normalize_item(item: dict[str, Any] | None) -> dict[str, Any] | None:
    """Convert DynamoDB Decimal values into Python int/float recursively."""
    if item is None:
        return None
    normalized: dict[str, Any] = {}
    for k, v in item.items():
        if isinstance(v, Decimal):
            normalized[k] = int(v) if v % 1 == 0 else float(v)
        elif isinstance(v, list):
            normalized[k] = [
                int(x) if isinstance(x, Decimal) and x % 1 == 0 else (
                    float(x) if isinstance(x, Decimal) else x
                )
                for x in v
            ]
        else:
            normalized[k] = v
    return normalized


class BaseStore:
    """Interface for BloodBridge persistence operations."""

    def ensure_default_inventory(self, blood_groups: list[str], low_stock: int = 5) -> None:
        raise NotImplementedError

    def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        raise NotImplementedError

    def get_user_by_id(self, user_id: str) -> dict[str, Any] | None:
        raise NotImplementedError

    def create_user(self, user_data: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError

    def list_users(self, role: str | None = None) -> list[dict[str, Any]]:
        raise NotImplementedError

    def update_user_availability(self, user_id: str, is_available: bool) -> dict[str, Any] | None:
        raise NotImplementedError

    def update_user_block_status(self, user_id: str, is_blocked: bool) -> dict[str, Any] | None:
        raise NotImplementedError

    def list_inventory(self) -> list[dict[str, Any]]:
        raise NotImplementedError

    def get_inventory_item(self, blood_group: str) -> dict[str, Any] | None:
        raise NotImplementedError

    def update_inventory(
        self, blood_group: str, units_available: int, min_threshold: int, updated_by: str
    ) -> dict[str, Any]:
        raise NotImplementedError

    def adjust_inventory_delta(
        self, blood_group: str, delta: int, updated_by: str
    ) -> dict[str, Any]:
        raise NotImplementedError

    def create_blood_request(self, data: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError

    def list_blood_requests(
        self, recipient_id: str | None = None, status: str | None = None
    ) -> list[dict[str, Any]]:
        raise NotImplementedError

    def get_blood_request(self, request_id: str) -> dict[str, Any] | None:
        raise NotImplementedError

    def update_blood_request_status(
        self, request_id: str, status: str, updated_by: str
    ) -> dict[str, Any] | None:
        raise NotImplementedError

    def create_schedule(self, data: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError

    def list_schedules(self, donor_id: str | None = None) -> list[dict[str, Any]]:
        raise NotImplementedError

    def get_schedule(self, schedule_id: str) -> dict[str, Any] | None:
        raise NotImplementedError

    def update_schedule_status(self, schedule_id: str, status: str) -> dict[str, Any] | None:
        raise NotImplementedError

    def create_notification(self, data: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError

    def list_notifications(
        self, role: str | None = None, blood_group: str | None = None, limit: int = 20
    ) -> list[dict[str, Any]]:
        raise NotImplementedError


class DynamoDBStore(BaseStore):
    """Production data store backed by Amazon DynamoDB."""

    def __init__(self, config: dict[str, Any]) -> None:
        self.config = config
        self.ddb = get_dynamodb_resource()
        self.users = self.ddb.Table(config["DDB_USERS_TABLE"])
        self.inventory = self.ddb.Table(config["DDB_INVENTORY_TABLE"])
        self.requests = self.ddb.Table(config["DDB_REQUESTS_TABLE"])
        self.schedules = self.ddb.Table(config["DDB_SCHEDULES_TABLE"])
        self.notifications = self.ddb.Table(config["DDB_NOTIFICATIONS_TABLE"])

    def ensure_default_inventory(self, blood_groups: list[str], low_stock: int = 5) -> None:
        for group in blood_groups:
            existing = self.get_inventory_item(group)
            if not existing:
                self.inventory.put_item(
                    Item={
                        "blood_group": group,
                        "units_available": 0,
                        "min_threshold": low_stock,
                        "last_updated": utc_now_iso(),
                        "updated_by": "system",
                    }
                )

    def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        resp = self.users.query(
            IndexName="email-index",
            KeyConditionExpression=Key("email").eq(email.strip().lower()),
            Limit=1,
        )
        items = resp.get("Items", [])
        return _normalize_item(items[0]) if items else None

    def get_user_by_id(self, user_id: str) -> dict[str, Any] | None:
        resp = self.users.get_item(Key={"user_id": user_id})
        return _normalize_item(resp.get("Item"))

    def create_user(self, user_data: dict[str, Any]) -> dict[str, Any]:
        item = {
            "user_id": user_data.get("user_id") or str(uuid.uuid4()),
            "name": user_data["name"].strip(),
            "email": user_data["email"].strip().lower(),
            "password_hash": generate_password_hash(user_data["password"]),
            "role": user_data["role"],
            "blood_group": user_data.get("blood_group", ""),
            "phone": user_data.get("phone", "").strip(),
            "city": user_data.get("city", "").strip(),
            "is_available": bool(user_data.get("is_available", True)),
            "is_blocked": bool(user_data.get("is_blocked", False)),
            "created_at": utc_now_iso(),
        }
        self.users.put_item(Item=item)
        return _normalize_item(item)  # type: ignore[return-value]

    def list_users(self, role: str | None = None) -> list[dict[str, Any]]:
        if role:
            resp = self.users.query(
                IndexName="role-index",
                KeyConditionExpression=Key("role").eq(role),
            )
            items = resp.get("Items", [])
        else:
            items = self.users.scan().get("Items", [])
        normalized = [_normalize_item(i) for i in items if i]
        normalized.sort(key=lambda x: x.get("created_at", ""), reverse=True)  # type: ignore[union-attr]
        return normalized  # type: ignore[return-value]

    def update_user_availability(self, user_id: str, is_available: bool) -> dict[str, Any] | None:
        resp = self.users.update_item(
            Key={"user_id": user_id},
            UpdateExpression="SET is_available = :avail",
            ExpressionAttributeValues={":avail": is_available},
            ReturnValues="ALL_NEW",
        )
        return _normalize_item(resp.get("Attributes"))

    def update_user_block_status(self, user_id: str, is_blocked: bool) -> dict[str, Any] | None:
        resp = self.users.update_item(
            Key={"user_id": user_id},
            UpdateExpression="SET is_blocked = :blk",
            ExpressionAttributeValues={":blk": is_blocked},
            ReturnValues="ALL_NEW",
        )
        return _normalize_item(resp.get("Attributes"))

    def list_inventory(self) -> list[dict[str, Any]]:
        items = self.inventory.scan().get("Items", [])
        order = self.config["BLOOD_GROUPS"]
        normalized = [_normalize_item(i) for i in items if i]
        normalized.sort(
            key=lambda x: order.index(x["blood_group"]) if x and x["blood_group"] in order else 99
        )
        return normalized  # type: ignore[return-value]

    def get_inventory_item(self, blood_group: str) -> dict[str, Any] | None:
        resp = self.inventory.get_item(Key={"blood_group": blood_group})
        return _normalize_item(resp.get("Item"))

    def update_inventory(
        self, blood_group: str, units_available: int, min_threshold: int, updated_by: str
    ) -> dict[str, Any]:
        item = {
            "blood_group": blood_group,
            "units_available": max(0, int(units_available)),
            "min_threshold": max(1, int(min_threshold)),
            "last_updated": utc_now_iso(),
            "updated_by": updated_by,
        }
        self.inventory.put_item(Item=item)
        return item

    def adjust_inventory_delta(
        self, blood_group: str, delta: int, updated_by: str
    ) -> dict[str, Any]:
        current = self.get_inventory_item(blood_group)
        if not current:
            return self.update_inventory(
                blood_group,
                max(0, delta),
                self.config.get("LOW_STOCK_DEFAULT", 5),
                updated_by,
            )
        new_units = max(0, int(current["units_available"]) + int(delta))
        return self.update_inventory(
            blood_group,
            new_units,
            int(current.get("min_threshold", 5)),
            updated_by,
        )

    def create_blood_request(self, data: dict[str, Any]) -> dict[str, Any]:
        now = utc_now_iso()
        item = {
            "request_id": str(uuid.uuid4()),
            "recipient_id": data["recipient_id"],
            "recipient_name": data["recipient_name"],
            "blood_group": data["blood_group"],
            "units_needed": int(data["units_needed"]),
            "urgency": data.get("urgency", "normal"),
            "hospital_name": data.get("hospital_name", "").strip(),
            "city": data.get("city", "").strip(),
            "contact_phone": data.get("contact_phone", "").strip(),
            "notes": data.get("notes", "").strip(),
            "status": "pending",
            "created_at": now,
            "updated_at": now,
            "updated_by": data["recipient_id"],
        }
        self.requests.put_item(Item=item)
        return item

    def list_blood_requests(
        self, recipient_id: str | None = None, status: str | None = None
    ) -> list[dict[str, Any]]:
        if recipient_id:
            resp = self.requests.query(
                IndexName="recipient-index",
                KeyConditionExpression=Key("recipient_id").eq(recipient_id),
            )
            items = resp.get("Items", [])
        elif status:
            resp = self.requests.query(
                IndexName="status-index",
                KeyConditionExpression=Key("status").eq(status),
            )
            items = resp.get("Items", [])
        else:
            items = self.requests.scan().get("Items", [])
        normalized = [_normalize_item(i) for i in items if i]
        if status and recipient_id:
            normalized = [i for i in normalized if i and i.get("status") == status]
        normalized.sort(
            key=lambda x: (0 if x.get("urgency") == "emergency" else 1, x.get("created_at", "")),
            reverse=False,
        )
        # Keep newest first within urgency groups
        emergency = sorted(
            [i for i in normalized if i and i.get("urgency") == "emergency"],
            key=lambda x: x["created_at"],
            reverse=True,
        )
        normal = sorted(
            [i for i in normalized if i and i.get("urgency") != "emergency"],
            key=lambda x: x["created_at"],
            reverse=True,
        )
        return emergency + normal  # type: ignore[return-value]

    def get_blood_request(self, request_id: str) -> dict[str, Any] | None:
        resp = self.requests.get_item(Key={"request_id": request_id})
        return _normalize_item(resp.get("Item"))

    def update_blood_request_status(
        self, request_id: str, status: str, updated_by: str
    ) -> dict[str, Any] | None:
        resp = self.requests.update_item(
            Key={"request_id": request_id},
            UpdateExpression="SET #s = :status, updated_at = :u, updated_by = :by",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={
                ":status": status,
                ":u": utc_now_iso(),
                ":by": updated_by,
            },
            ReturnValues="ALL_NEW",
        )
        return _normalize_item(resp.get("Attributes"))

    def create_schedule(self, data: dict[str, Any]) -> dict[str, Any]:
        item = {
            "schedule_id": str(uuid.uuid4()),
            "donor_id": data["donor_id"],
            "donor_name": data["donor_name"],
            "blood_group": data["blood_group"],
            "scheduled_date": data["scheduled_date"],
            "time_slot": data["time_slot"],
            "center_name": data["center_name"].strip(),
            "status": "scheduled",
            "created_at": utc_now_iso(),
        }
        self.schedules.put_item(Item=item)
        return item

    def list_schedules(self, donor_id: str | None = None) -> list[dict[str, Any]]:
        if donor_id:
            resp = self.schedules.query(
                IndexName="donor-index",
                KeyConditionExpression=Key("donor_id").eq(donor_id),
            )
            items = resp.get("Items", [])
        else:
            items = self.schedules.scan().get("Items", [])
        normalized = [_normalize_item(i) for i in items if i]
        normalized.sort(key=lambda x: x.get("scheduled_date", ""), reverse=True)  # type: ignore[union-attr]
        return normalized  # type: ignore[return-value]

    def get_schedule(self, schedule_id: str) -> dict[str, Any] | None:
        resp = self.schedules.get_item(Key={"schedule_id": schedule_id})
        return _normalize_item(resp.get("Item"))

    def update_schedule_status(self, schedule_id: str, status: str) -> dict[str, Any] | None:
        resp = self.schedules.update_item(
            Key={"schedule_id": schedule_id},
            UpdateExpression="SET #s = :status",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":status": status},
            ReturnValues="ALL_NEW",
        )
        return _normalize_item(resp.get("Attributes"))

    def create_notification(self, data: dict[str, Any]) -> dict[str, Any]:
        item = {
            "notification_id": str(uuid.uuid4()),
            "target_role": data.get("target_role", "all"),
            "blood_group": data.get("blood_group", ""),
            "title": data["title"],
            "message": data["message"],
            "urgency": data.get("urgency", "normal"),
            "request_id": data.get("request_id", ""),
            "created_at": utc_now_iso(),
        }
        self.notifications.put_item(Item=item)
        return item

    def list_notifications(
        self, role: str | None = None, blood_group: str | None = None, limit: int = 20
    ) -> list[dict[str, Any]]:
        items = [_normalize_item(i) for i in self.notifications.scan().get("Items", []) if i]
        filtered = []
        for item in items:
            if not item:
                continue
            target = item.get("target_role", "all")
            bg = item.get("blood_group", "")
            if role and target not in ("all", role):
                continue
            if blood_group and bg and bg != blood_group and role == "donor":
                continue
            filtered.append(item)
        filtered.sort(key=lambda x: x.get("created_at", ""), reverse=True)
        return filtered[:limit]


class InMemoryStore(BaseStore):
    """Thread-safe in-memory store mirroring DynamoDB schema for offline local development & pytest."""

    def __init__(self, blood_groups: list[str], low_stock: int = 5) -> None:
        self._lock = threading.RLock()
        self.blood_groups = blood_groups
        self.users: dict[str, dict[str, Any]] = {}
        self.inventory: dict[str, dict[str, Any]] = {}
        self.requests: dict[str, dict[str, Any]] = {}
        self.schedules: dict[str, dict[str, Any]] = {}
        self.notifications: dict[str, dict[str, Any]] = {}
        self.ensure_default_inventory(blood_groups, low_stock)

    def ensure_default_inventory(self, blood_groups: list[str], low_stock: int = 5) -> None:
        with self._lock:
            for group in blood_groups:
                if group not in self.inventory:
                    self.inventory[group] = {
                        "blood_group": group,
                        "units_available": 0,
                        "min_threshold": low_stock,
                        "last_updated": utc_now_iso(),
                        "updated_by": "system",
                    }

    def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        norm = email.strip().lower()
        with self._lock:
            for user in self.users.values():
                if user["email"] == norm:
                    return dict(user)
        return None

    def get_user_by_id(self, user_id: str) -> dict[str, Any] | None:
        with self._lock:
            user = self.users.get(user_id)
            return dict(user) if user else None

    def create_user(self, user_data: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            uid = user_data.get("user_id") or str(uuid.uuid4())
            item = {
                "user_id": uid,
                "name": user_data["name"].strip(),
                "email": user_data["email"].strip().lower(),
                "password_hash": generate_password_hash(user_data["password"]),
                "role": user_data["role"],
                "blood_group": user_data.get("blood_group", ""),
                "phone": user_data.get("phone", "").strip(),
                "city": user_data.get("city", "").strip(),
                "is_available": bool(user_data.get("is_available", True)),
                "is_blocked": bool(user_data.get("is_blocked", False)),
                "created_at": utc_now_iso(),
            }
            self.users[uid] = item
            return dict(item)

    def list_users(self, role: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            items = [dict(u) for u in self.users.values() if not role or u["role"] == role]
        items.sort(key=lambda x: x["created_at"], reverse=True)
        return items

    def update_user_availability(self, user_id: str, is_available: bool) -> dict[str, Any] | None:
        with self._lock:
            if user_id not in self.users:
                return None
            self.users[user_id]["is_available"] = is_available
            return dict(self.users[user_id])

    def update_user_block_status(self, user_id: str, is_blocked: bool) -> dict[str, Any] | None:
        with self._lock:
            if user_id not in self.users:
                return None
            self.users[user_id]["is_blocked"] = is_blocked
            return dict(self.users[user_id])

    def list_inventory(self) -> list[dict[str, Any]]:
        with self._lock:
            items = [dict(i) for i in self.inventory.values()]
        items.sort(
            key=lambda x: self.blood_groups.index(x["blood_group"])
            if x["blood_group"] in self.blood_groups
            else 99
        )
        return items

    def get_inventory_item(self, blood_group: str) -> dict[str, Any] | None:
        with self._lock:
            item = self.inventory.get(blood_group)
            return dict(item) if item else None

    def update_inventory(
        self, blood_group: str, units_available: int, min_threshold: int, updated_by: str
    ) -> dict[str, Any]:
        with self._lock:
            item = {
                "blood_group": blood_group,
                "units_available": max(0, int(units_available)),
                "min_threshold": max(1, int(min_threshold)),
                "last_updated": utc_now_iso(),
                "updated_by": updated_by,
            }
            self.inventory[blood_group] = item
            return dict(item)

    def adjust_inventory_delta(
        self, blood_group: str, delta: int, updated_by: str
    ) -> dict[str, Any]:
        with self._lock:
            current = self.inventory.get(blood_group)
            if not current:
                return self.update_inventory(blood_group, max(0, delta), 5, updated_by)
            return self.update_inventory(
                blood_group,
                max(0, int(current["units_available"]) + int(delta)),
                int(current.get("min_threshold", 5)),
                updated_by,
            )

    def create_blood_request(self, data: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            now = utc_now_iso()
            rid = str(uuid.uuid4())
            item = {
                "request_id": rid,
                "recipient_id": data["recipient_id"],
                "recipient_name": data["recipient_name"],
                "blood_group": data["blood_group"],
                "units_needed": int(data["units_needed"]),
                "urgency": data.get("urgency", "normal"),
                "hospital_name": data.get("hospital_name", "").strip(),
                "city": data.get("city", "").strip(),
                "contact_phone": data.get("contact_phone", "").strip(),
                "notes": data.get("notes", "").strip(),
                "status": "pending",
                "created_at": now,
                "updated_at": now,
                "updated_by": data["recipient_id"],
            }
            self.requests[rid] = item
            return dict(item)

    def list_blood_requests(
        self, recipient_id: str | None = None, status: str | None = None
    ) -> list[dict[str, Any]]:
        with self._lock:
            items = [dict(r) for r in self.requests.values()]
        if recipient_id:
            items = [r for r in items if r["recipient_id"] == recipient_id]
        if status:
            items = [r for r in items if r["status"] == status]
        emergency = sorted(
            [i for i in items if i["urgency"] == "emergency"],
            key=lambda x: x["created_at"],
            reverse=True,
        )
        normal = sorted(
            [i for i in items if i["urgency"] != "emergency"],
            key=lambda x: x["created_at"],
            reverse=True,
        )
        return emergency + normal

    def get_blood_request(self, request_id: str) -> dict[str, Any] | None:
        with self._lock:
            item = self.requests.get(request_id)
            return dict(item) if item else None

    def update_blood_request_status(
        self, request_id: str, status: str, updated_by: str
    ) -> dict[str, Any] | None:
        with self._lock:
            if request_id not in self.requests:
                return None
            self.requests[request_id]["status"] = status
            self.requests[request_id]["updated_at"] = utc_now_iso()
            self.requests[request_id]["updated_by"] = updated_by
            return dict(self.requests[request_id])

    def create_schedule(self, data: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            sid = str(uuid.uuid4())
            item = {
                "schedule_id": sid,
                "donor_id": data["donor_id"],
                "donor_name": data["donor_name"],
                "blood_group": data["blood_group"],
                "scheduled_date": data["scheduled_date"],
                "time_slot": data["time_slot"],
                "center_name": data["center_name"].strip(),
                "status": "scheduled",
                "created_at": utc_now_iso(),
            }
            self.schedules[sid] = item
            return dict(item)

    def list_schedules(self, donor_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            items = [
                dict(s)
                for s in self.schedules.values()
                if not donor_id or s["donor_id"] == donor_id
            ]
        items.sort(key=lambda x: x["scheduled_date"], reverse=True)
        return items

    def get_schedule(self, schedule_id: str) -> dict[str, Any] | None:
        with self._lock:
            item = self.schedules.get(schedule_id)
            return dict(item) if item else None

    def update_schedule_status(self, schedule_id: str, status: str) -> dict[str, Any] | None:
        with self._lock:
            if schedule_id not in self.schedules:
                return None
            self.schedules[schedule_id]["status"] = status
            return dict(self.schedules[schedule_id])

    def create_notification(self, data: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            nid = str(uuid.uuid4())
            item = {
                "notification_id": nid,
                "target_role": data.get("target_role", "all"),
                "blood_group": data.get("blood_group", ""),
                "title": data["title"],
                "message": data["message"],
                "urgency": data.get("urgency", "normal"),
                "request_id": data.get("request_id", ""),
                "created_at": utc_now_iso(),
            }
            self.notifications[nid] = item
            return dict(item)

    def list_notifications(
        self, role: str | None = None, blood_group: str | None = None, limit: int = 20
    ) -> list[dict[str, Any]]:
        with self._lock:
            items = [dict(n) for n in self.notifications.values()]
        filtered = []
        for item in items:
            target = item.get("target_role", "all")
            bg = item.get("blood_group", "")
            if role and target not in ("all", role):
                continue
            if blood_group and bg and bg != blood_group and role == "donor":
                continue
            filtered.append(item)
        filtered.sort(key=lambda x: x["created_at"], reverse=True)
        return filtered[:limit]


class SQLiteStore(BaseStore):
    """Persistent local SQLite store mirroring DynamoDB schema for offline development."""

    def __init__(self, db_path: str, blood_groups: list[str], low_stock: int = 5) -> None:
        self._lock = threading.RLock()
        self.db_path = db_path
        self.blood_groups = blood_groups
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()
        self.ensure_default_inventory(blood_groups, low_stock)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL,
                    blood_group TEXT DEFAULT '',
                    phone TEXT DEFAULT '',
                    city TEXT DEFAULT '',
                    is_available INTEGER NOT NULL DEFAULT 1,
                    is_blocked INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_users_role ON users(role);

                CREATE TABLE IF NOT EXISTS inventory (
                    blood_group TEXT PRIMARY KEY,
                    units_available INTEGER NOT NULL DEFAULT 0,
                    min_threshold INTEGER NOT NULL DEFAULT 5,
                    last_updated TEXT NOT NULL,
                    updated_by TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS requests (
                    request_id TEXT PRIMARY KEY,
                    recipient_id TEXT NOT NULL,
                    recipient_name TEXT NOT NULL,
                    blood_group TEXT NOT NULL,
                    units_needed INTEGER NOT NULL,
                    urgency TEXT NOT NULL,
                    hospital_name TEXT DEFAULT '',
                    city TEXT DEFAULT '',
                    contact_phone TEXT DEFAULT '',
                    notes TEXT DEFAULT '',
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    updated_by TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_requests_recipient ON requests(recipient_id);
                CREATE INDEX IF NOT EXISTS idx_requests_status ON requests(status);

                CREATE TABLE IF NOT EXISTS schedules (
                    schedule_id TEXT PRIMARY KEY,
                    donor_id TEXT NOT NULL,
                    donor_name TEXT NOT NULL,
                    blood_group TEXT NOT NULL,
                    scheduled_date TEXT NOT NULL,
                    time_slot TEXT NOT NULL,
                    center_name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_schedules_donor ON schedules(donor_id);

                CREATE TABLE IF NOT EXISTS notifications (
                    notification_id TEXT PRIMARY KEY,
                    target_role TEXT NOT NULL,
                    blood_group TEXT DEFAULT '',
                    title TEXT NOT NULL,
                    message TEXT NOT NULL,
                    urgency TEXT NOT NULL,
                    request_id TEXT DEFAULT '',
                    created_at TEXT NOT NULL
                );
                """
            )
            cols = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(users)").fetchall()
            }
            if "is_blocked" not in cols:
                conn.execute(
                    "ALTER TABLE users ADD COLUMN is_blocked INTEGER NOT NULL DEFAULT 0"
                )

    @staticmethod
    def _row_to_user(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        d = dict(row)
        d["is_available"] = bool(d["is_available"])
        d["is_blocked"] = bool(d.get("is_blocked", 0))
        return d

    def ensure_default_inventory(self, blood_groups: list[str], low_stock: int = 5) -> None:
        now = utc_now_iso()
        with self._lock, self._connect() as conn:
            for group in blood_groups:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO inventory
                    (blood_group, units_available, min_threshold, last_updated, updated_by)
                    VALUES (?, 0, ?, ?, 'system')
                    """,
                    (group, low_stock, now),
                )

    def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        norm = email.strip().lower()
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE email = ?", (norm,)).fetchone()
        return self._row_to_user(row)

    def get_user_by_id(self, user_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
        return self._row_to_user(row)

    def create_user(self, user_data: dict[str, Any]) -> dict[str, Any]:
        uid = user_data.get("user_id") or str(uuid.uuid4())
        item = {
            "user_id": uid,
            "name": user_data["name"].strip(),
            "email": user_data["email"].strip().lower(),
            "password_hash": generate_password_hash(user_data["password"]),
            "role": user_data["role"],
            "blood_group": user_data.get("blood_group", ""),
            "phone": user_data.get("phone", "").strip(),
            "city": user_data.get("city", "").strip(),
            "is_available": bool(user_data.get("is_available", True)),
            "is_blocked": bool(user_data.get("is_blocked", False)),
            "created_at": utc_now_iso(),
        }
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO users
                (user_id, name, email, password_hash, role, blood_group, phone, city, is_available, is_blocked, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item["user_id"],
                    item["name"],
                    item["email"],
                    item["password_hash"],
                    item["role"],
                    item["blood_group"],
                    item["phone"],
                    item["city"],
                    1 if item["is_available"] else 0,
                    1 if item["is_blocked"] else 0,
                    item["created_at"],
                ),
            )
        return item

    def list_users(self, role: str | None = None) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            if role:
                rows = conn.execute(
                    "SELECT * FROM users WHERE role = ? ORDER BY created_at DESC", (role,)
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM users ORDER BY created_at DESC").fetchall()
        return [self._row_to_user(r) for r in rows if r is not None]  # type: ignore[misc]

    def update_user_availability(self, user_id: str, is_available: bool) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE users SET is_available = ? WHERE user_id = ?",
                (1 if is_available else 0, user_id),
            )
        return self.get_user_by_id(user_id)

    def update_user_block_status(self, user_id: str, is_blocked: bool) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE users SET is_blocked = ? WHERE user_id = ?",
                (1 if is_blocked else 0, user_id),
            )
        return self.get_user_by_id(user_id)

    def list_inventory(self) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT * FROM inventory").fetchall()
        items = [dict(r) for r in rows]
        items.sort(
            key=lambda x: self.blood_groups.index(x["blood_group"])
            if x["blood_group"] in self.blood_groups
            else 99
        )
        return items

    def get_inventory_item(self, blood_group: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM inventory WHERE blood_group = ?", (blood_group,)
            ).fetchone()
        return dict(row) if row else None

    def update_inventory(
        self, blood_group: str, units_available: int, min_threshold: int, updated_by: str
    ) -> dict[str, Any]:
        item = {
            "blood_group": blood_group,
            "units_available": max(0, int(units_available)),
            "min_threshold": max(1, int(min_threshold)),
            "last_updated": utc_now_iso(),
            "updated_by": updated_by,
        }
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO inventory (blood_group, units_available, min_threshold, last_updated, updated_by)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(blood_group) DO UPDATE SET
                    units_available = excluded.units_available,
                    min_threshold = excluded.min_threshold,
                    last_updated = excluded.last_updated,
                    updated_by = excluded.updated_by
                """,
                (
                    item["blood_group"],
                    item["units_available"],
                    item["min_threshold"],
                    item["last_updated"],
                    item["updated_by"],
                ),
            )
        return item

    def adjust_inventory_delta(
        self, blood_group: str, delta: int, updated_by: str
    ) -> dict[str, Any]:
        with self._lock:
            current = self.get_inventory_item(blood_group)
            if not current:
                return self.update_inventory(blood_group, max(0, delta), 5, updated_by)
            return self.update_inventory(
                blood_group,
                max(0, int(current["units_available"]) + int(delta)),
                int(current.get("min_threshold", 5)),
                updated_by,
            )

    def create_blood_request(self, data: dict[str, Any]) -> dict[str, Any]:
        now = utc_now_iso()
        rid = str(uuid.uuid4())
        item = {
            "request_id": rid,
            "recipient_id": data["recipient_id"],
            "recipient_name": data["recipient_name"],
            "blood_group": data["blood_group"],
            "units_needed": int(data["units_needed"]),
            "urgency": data.get("urgency", "normal"),
            "hospital_name": data.get("hospital_name", "").strip(),
            "city": data.get("city", "").strip(),
            "contact_phone": data.get("contact_phone", "").strip(),
            "notes": data.get("notes", "").strip(),
            "status": "pending",
            "created_at": now,
            "updated_at": now,
            "updated_by": data["recipient_id"],
        }
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO requests
                (request_id, recipient_id, recipient_name, blood_group, units_needed, urgency,
                 hospital_name, city, contact_phone, notes, status, created_at, updated_at, updated_by)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item["request_id"],
                    item["recipient_id"],
                    item["recipient_name"],
                    item["blood_group"],
                    item["units_needed"],
                    item["urgency"],
                    item["hospital_name"],
                    item["city"],
                    item["contact_phone"],
                    item["notes"],
                    item["status"],
                    item["created_at"],
                    item["updated_at"],
                    item["updated_by"],
                ),
            )
        return item

    def list_blood_requests(
        self, recipient_id: str | None = None, status: str | None = None
    ) -> list[dict[str, Any]]:
        clauses = []
        params: list[Any] = []
        if recipient_id:
            clauses.append("recipient_id = ?")
            params.append(recipient_id)
        if status:
            clauses.append("status = ?")
            params.append(status)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._lock, self._connect() as conn:
            rows = conn.execute(f"SELECT * FROM requests {where}", params).fetchall()
        items = [dict(r) for r in rows]
        emergency = sorted(
            [i for i in items if i["urgency"] == "emergency"],
            key=lambda x: x["created_at"],
            reverse=True,
        )
        normal = sorted(
            [i for i in items if i["urgency"] != "emergency"],
            key=lambda x: x["created_at"],
            reverse=True,
        )
        return emergency + normal

    def get_blood_request(self, request_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM requests WHERE request_id = ?", (request_id,)
            ).fetchone()
        return dict(row) if row else None

    def update_blood_request_status(
        self, request_id: str, status: str, updated_by: str
    ) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE requests SET status = ?, updated_at = ?, updated_by = ? WHERE request_id = ?",
                (status, utc_now_iso(), updated_by, request_id),
            )
        return self.get_blood_request(request_id)

    def create_schedule(self, data: dict[str, Any]) -> dict[str, Any]:
        sid = str(uuid.uuid4())
        item = {
            "schedule_id": sid,
            "donor_id": data["donor_id"],
            "donor_name": data["donor_name"],
            "blood_group": data["blood_group"],
            "scheduled_date": data["scheduled_date"],
            "time_slot": data["time_slot"],
            "center_name": data["center_name"].strip(),
            "status": "scheduled",
            "created_at": utc_now_iso(),
        }
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO schedules
                (schedule_id, donor_id, donor_name, blood_group, scheduled_date, time_slot, center_name, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item["schedule_id"],
                    item["donor_id"],
                    item["donor_name"],
                    item["blood_group"],
                    item["scheduled_date"],
                    item["time_slot"],
                    item["center_name"],
                    item["status"],
                    item["created_at"],
                ),
            )
        return item

    def list_schedules(self, donor_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            if donor_id:
                rows = conn.execute(
                    "SELECT * FROM schedules WHERE donor_id = ? ORDER BY scheduled_date DESC",
                    (donor_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM schedules ORDER BY scheduled_date DESC"
                ).fetchall()
        return [dict(r) for r in rows]

    def get_schedule(self, schedule_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM schedules WHERE schedule_id = ?", (schedule_id,)
            ).fetchone()
        return dict(row) if row else None

    def update_schedule_status(self, schedule_id: str, status: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE schedules SET status = ? WHERE schedule_id = ?", (status, schedule_id)
            )
        return self.get_schedule(schedule_id)

    def create_notification(self, data: dict[str, Any]) -> dict[str, Any]:
        nid = str(uuid.uuid4())
        item = {
            "notification_id": nid,
            "target_role": data.get("target_role", "all"),
            "blood_group": data.get("blood_group", ""),
            "title": data["title"],
            "message": data["message"],
            "urgency": data.get("urgency", "normal"),
            "request_id": data.get("request_id", ""),
            "created_at": utc_now_iso(),
        }
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO notifications
                (notification_id, target_role, blood_group, title, message, urgency, request_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item["notification_id"],
                    item["target_role"],
                    item["blood_group"],
                    item["title"],
                    item["message"],
                    item["urgency"],
                    item["request_id"],
                    item["created_at"],
                ),
            )
        return item

    def list_notifications(
        self, role: str | None = None, blood_group: str | None = None, limit: int = 20
    ) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM notifications ORDER BY created_at DESC"
            ).fetchall()
        items = [dict(r) for r in rows]
        filtered = []
        for item in items:
            target = item.get("target_role", "all")
            bg = item.get("blood_group", "")
            if role and target not in ("all", role):
                continue
            if blood_group and bg and bg != blood_group and role == "donor":
                continue
            filtered.append(item)
        return filtered[:limit]


_MEMORY_STORES: dict[int, InMemoryStore] = {}
_SQLITE_STORES: dict[str, SQLiteStore] = {}


def get_store() -> BaseStore:
    """Return the configured persistence store for the current Flask application."""
    backend = current_app.config.get("STORAGE_BACKEND", "dynamodb")
    if backend == "memory":
        app_id = id(current_app._get_current_object())  # type: ignore[attr-defined]
        if app_id not in _MEMORY_STORES:
            _MEMORY_STORES[app_id] = InMemoryStore(
                current_app.config["BLOOD_GROUPS"],
                current_app.config.get("LOW_STOCK_DEFAULT", 5),
            )
        return _MEMORY_STORES[app_id]
    if backend == "sqlite":
        db_path = current_app.config["SQLITE_DB_PATH"]
        if db_path not in _SQLITE_STORES:
            _SQLITE_STORES[db_path] = SQLiteStore(
                db_path,
                current_app.config["BLOOD_GROUPS"],
                current_app.config.get("LOW_STOCK_DEFAULT", 5),
            )
        return _SQLITE_STORES[db_path]
    return DynamoDBStore(current_app.config)
