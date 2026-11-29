"""Environment configuration helpers for Lambda functions."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class CollectorConfig:
    projects_table_name: str
    notifier_function_name: str
    bedrock_model_id: str
    bedrock_enabled: bool
    bedrock_max_items_per_run: int
    http_timeout_seconds: int


@dataclass(frozen=True)
class NotifierConfig:
    projects_table_name: str
    subscribers_table_name: str
    sender_email: str
    default_recipient_email: str
    reply_to_email: str
    dry_run: bool


def _as_bool(value: str | None, default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def load_collector_config() -> CollectorConfig:
    return CollectorConfig(
        projects_table_name=os.environ["PROJECTS_TABLE_NAME"],
        notifier_function_name=os.environ.get("NOTIFIER_FUNCTION_NAME", ""),
        bedrock_model_id=os.environ.get("BEDROCK_MODEL_ID", "eu.amazon.nova-lite-v1:0"),
        bedrock_enabled=_as_bool(os.environ.get("BEDROCK_ENABLED"), default=True),
        bedrock_max_items_per_run=int(os.environ.get("BEDROCK_MAX_ITEMS_PER_RUN", "25")),
        http_timeout_seconds=int(os.environ.get("HTTP_TIMEOUT_SECONDS", "20")),
    )


def load_notifier_config() -> NotifierConfig:
    return NotifierConfig(
        projects_table_name=os.environ["PROJECTS_TABLE_NAME"],
        subscribers_table_name=os.environ["SUBSCRIBERS_TABLE_NAME"],
        sender_email=os.environ["SENDER_EMAIL"],
        default_recipient_email=os.environ.get("DEFAULT_RECIPIENT_EMAIL", ""),
        reply_to_email=os.environ.get("REPLY_TO_EMAIL", ""),
        dry_run=_as_bool(os.environ.get("SES_DRY_RUN"), default=False),
    )
