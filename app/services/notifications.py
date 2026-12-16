"""Emergency notification service (DynamoDB notifications + optional AWS SNS broadcast)."""

from __future__ import annotations

import logging
from typing import Any

from flask import current_app

from app.aws_clients import get_sns_client
from app.models.db import BaseStore

logger = logging.getLogger(__name__)


def publish_emergency_alert(
    store: BaseStore,
    request_item: dict[str, Any],
) -> dict[str, Any]:
    """Record an emergency alert in DynamoDB and optionally publish to AWS SNS."""
    title = f"URGENT: {request_item['blood_group']} Blood Needed ({request_item['units_needed']} units)"
    message = (
        f"Emergency blood request at {request_item.get('hospital_name') or 'Hospital'} "
        f"({request_item.get('city') or 'N/A'}). "
        f"Contact: {request_item.get('contact_phone') or 'See dashboard'}. "
        f"Requested by {request_item['recipient_name']}."
    )

    # Notify matching donors and administrators
    donor_notif = store.create_notification(
        {
            "target_role": "donor",
            "blood_group": request_item["blood_group"],
            "title": title,
            "message": message,
            "urgency": "emergency",
            "request_id": request_item["request_id"],
        }
    )
    store.create_notification(
        {
            "target_role": "admin",
            "blood_group": request_item["blood_group"],
            "title": title,
            "message": message,
            "urgency": "emergency",
            "request_id": request_item["request_id"],
        }
    )

    sns_topic_arn = current_app.config.get("SNS_TOPIC_ARN")
    if sns_topic_arn:
        try:
            sns = get_sns_client()
            sns.publish(
                TopicArn=sns_topic_arn,
                Subject=title[:100],
                Message=message,
            )
        except Exception as exc:  # pragma: no cover - SNS optional in dev
            logger.warning("SNS publish failed (alert still stored in DynamoDB): %s", exc)

    return donor_notif


def publish_low_stock_alert(store: BaseStore, inventory_item: dict[str, Any]) -> None:
    """Create an admin notification when a blood group drops at or below threshold."""
    if inventory_item["units_available"] <= inventory_item.get("min_threshold", 5):
        store.create_notification(
            {
                "target_role": "admin",
                "blood_group": inventory_item["blood_group"],
                "title": f"Low Stock Warning: {inventory_item['blood_group']}",
                "message": (
                    f"Inventory for {inventory_item['blood_group']} is down to "
                    f"{inventory_item['units_available']} unit(s) "
                    f"(threshold: {inventory_item.get('min_threshold', 5)})."
                ),
                "urgency": "warning",
            }
        )
