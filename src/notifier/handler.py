"""Notifier Lambda handler: match new projects to subscribers and send SES HTML digests."""

from __future__ import annotations

import json
import logging
from typing import Any

import boto3
from botocore.exceptions import ClientError

from notifier.email_renderer import build_subject, render_digest_html, render_digest_text
from shared.config import NotifierConfig, load_notifier_config
from shared.db import ProjectsRepository, SubscribersRepository
from shared.models import ProjectItem, Subscriber

logger = logging.getLogger()
logger.setLevel(logging.INFO)


def _send_ses_email(
    ses_client: Any,
    *,
    sender: str,
    recipient: str,
    reply_to: str,
    subject: str,
    html_body: str,
    text_body: str,
) -> str:
    params: dict[str, Any] = {
        "FromEmailAddress": sender,
        "Destination": {"ToAddresses": [recipient]},
        "Content": {
            "Simple": {
                "Subject": {"Data": subject, "Charset": "UTF-8"},
                "Body": {
                    "Html": {"Data": html_body, "Charset": "UTF-8"},
                    "Text": {"Data": text_body, "Charset": "UTF-8"},
                },
            }
        },
    }
    if reply_to:
        params["ReplyToAddresses"] = [reply_to]

    response = ses_client.send_email(**params)
    return str(response.get("MessageId", ""))


def run_notifications(
    event: dict[str, Any],
    config: NotifierConfig,
    projects_repo: ProjectsRepository,
    subscribers_repo: SubscribersRepository,
    ses_client: Any,
) -> dict[str, Any]:
    subject_prefix = str(event.get("subject_prefix", ""))
    force_recipient = str(event.get("force_recipient", "")).strip()

    projects: list[ProjectItem] = []
    if "projects" in event and isinstance(event["projects"], list):
        projects = [ProjectItem.from_dynamo_item(p) for p in event["projects"]]
    elif "project_keys" in event and isinstance(event["project_keys"], list):
        projects = projects_repo.get_projects_by_keys(event["project_keys"])

    if not projects:
        logger.info("No projects to notify")
        return {"emails_sent": 0, "projects_count": 0}

    if force_recipient:
        subscribers = [Subscriber(email=force_recipient, name="Admin")]
    else:
        subscribers = subscribers_repo.list_active_subscribers()
        if not subscribers and config.default_recipient_email:
            subscribers = [Subscriber(email=config.default_recipient_email, name="")]

    sent: list[dict[str, Any]] = []
    failed: list[dict[str, str]] = []

    for subscriber in subscribers:
        matched = [p for p in projects if subscriber.matches(p)]
        if not matched:
            continue

        subject = build_subject(matched, prefix=subject_prefix)
        html_body = render_digest_html(
            matched,
            subscriber_name=subscriber.name,
            subject_prefix=subject_prefix,
        )
        text_body = render_digest_text(
            matched,
            subscriber_name=subscriber.name,
            subject_prefix=subject_prefix,
        )

        if config.dry_run:
            logger.info("SES dry run: matched %d items for subscriber", len(matched))
            sent.append({"items": len(matched), "dry_run": True})
            continue

        try:
            message_id = _send_ses_email(
                ses_client,
                sender=config.sender_email,
                recipient=subscriber.email,
                reply_to=config.reply_to_email,
                subject=subject,
                html_body=html_body,
                text_body=text_body,
            )
            sent.append({"items": len(matched), "message_id": message_id})
            logger.info("Sent email %s (%d items)", message_id, len(matched))
        except ClientError as exc:
            error_code = exc.response.get("Error", {}).get("Code", "ClientError")
            logger.exception("Failed sending SES email (%s)", error_code)
            failed.append({"error_code": error_code})

    result = {
        "projects_count": len(projects),
        "subscribers_checked": len(subscribers),
        "emails_sent": len(sent),
        "emails_failed_count": len(failed),
    }
    logger.info("Notification summary: %s", json.dumps(result, ensure_ascii=False))
    return result


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    config = load_notifier_config()
    projects_repo = ProjectsRepository(config.projects_table_name)
    subscribers_repo = SubscribersRepository(config.subscribers_table_name)
    ses_client = boto3.client("sesv2")
    return run_notifications(event or {}, config, projects_repo, subscribers_repo, ses_client)
