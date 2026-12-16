"""AWS client factory using IAM role credentials on EC2 (default credential chain)."""

import boto3
from flask import current_app


def get_dynamodb_resource():
    """Return a boto3 DynamoDB resource configured from Flask app config."""
    kwargs = {"region_name": current_app.config["AWS_REGION"]}
    endpoint = current_app.config.get("DYNAMODB_ENDPOINT_URL")
    if endpoint:
        kwargs["endpoint_url"] = endpoint
    return boto3.resource("dynamodb", **kwargs)


def get_dynamodb_client():
    """Return a boto3 DynamoDB low-level client."""
    kwargs = {"region_name": current_app.config["AWS_REGION"]}
    endpoint = current_app.config.get("DYNAMODB_ENDPOINT_URL")
    if endpoint:
        kwargs["endpoint_url"] = endpoint
    return boto3.client("dynamodb", **kwargs)


def get_sns_client():
    """Return a boto3 SNS client for emergency notifications."""
    return boto3.client("sns", region_name=current_app.config["AWS_REGION"])
