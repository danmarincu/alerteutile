"""Collector Lambda handler: scrape sources, diff against DynamoDB, enrich via Bedrock, trigger Notifier."""

from __future__ import annotations

import json
import logging
from typing import Any

import boto3

from collector.enricher import BedrockEnricher
from collector.sources import collect_sources, extract_height_regime_hint, probe_sources
from shared.config import CollectorConfig, load_collector_config
from shared.db import ProjectsRepository
from shared.models import ProjectItem

logger = logging.getLogger()
logger.setLevel(logging.INFO)

_lambda_client: Any | None = None


def _get_lambda_client() -> Any:
    global _lambda_client
    if _lambda_client is None:
        _lambda_client = boto3.client("lambda")
    return _lambda_client


def _invoke_notifier(
    function_name: str,
    projects: list[ProjectItem],
    *,
    subject_prefix: str = "",
    force_recipient: str = "",
) -> None:
    if not function_name or not projects:
        return
    payload = {
        "project_keys": [{"pk": p.source_id, "sk": p.item_key} for p in projects],
        "subject_prefix": subject_prefix,
        "force_recipient": force_recipient,
    }
    _get_lambda_client().invoke(
        FunctionName=function_name,
        InvocationType="Event",
        Payload=json.dumps(payload).encode("utf-8"),
    )
    logger.info("Triggered notifier %s for %d projects", function_name, len(projects))


def run_collection(
    event: dict[str, Any],
    config: CollectorConfig,
    repo: ProjectsRepository,
    enricher: BedrockEnricher | None,
) -> dict[str, Any]:
    mode = str(event.get("mode", "scheduled")).strip().lower()
    source_ids = event.get("sources")
    if isinstance(source_ids, str):
        source_ids = [source_ids]

    if mode == "preview":
        return _run_preview(event, config, repo, enricher)

    if mode == "probe":
        return {
            "mode": "probe",
            "results": probe_sources(timeout=min(config.http_timeout_seconds, 8)),
        }

    collected, errors = collect_sources(
        source_ids=source_ids,
        timeout=config.http_timeout_seconds,
    )

    baselined_sources: list[str] = []
    new_projects: list[ProjectItem] = []
    enriched_count = 0

    for source_id, raw_items in collected.items():
        already_baselined = repo.is_source_baselined(source_id)

        if not already_baselined or mode == "baseline":
            items_to_store = []
            for raw in raw_items:
                item = raw.to_project_item()
                item.height_regime = extract_height_regime_hint(
                    f"{item.title} {item.description} {item.raw_text}"
                )
                items_to_store.append(item)
            if items_to_store:
                repo.batch_put_projects(items_to_store)
            repo.mark_source_state(
                source_id,
                baselined=True,
                item_count=len(items_to_store),
            )
            baselined_sources.append(source_id)
            logger.info("Baselined %s with %d items (no alert sent)", source_id, len(items_to_store))
            continue

        existing_keys = repo.get_existing_keys(source_id)
        for raw in raw_items:
            if raw.item_key in existing_keys:
                continue

            item = raw.to_project_item()
            if enricher is not None and enriched_count < config.bedrock_max_items_per_run:
                enricher.enrich(item)
                if item.enriched:
                    enriched_count += 1
            else:
                item.height_regime = extract_height_regime_hint(
                    f"{item.title} {item.description} {item.raw_text}"
                )

            if repo.put_project_if_new(item):
                new_projects.append(item)

        repo.mark_source_state(
            source_id,
            baselined=True,
            item_count=len(raw_items),
        )

    for source_id, err_msg in errors.items():
        repo.mark_source_state(
            source_id,
            baselined=repo.is_source_baselined(source_id),
            item_count=0,
            last_error=err_msg[:500],
        )

    if new_projects and mode != "baseline":
        _invoke_notifier(config.notifier_function_name, new_projects)

    summary = {
        "mode": mode,
        "sources_checked": len(collected),
        "sources_failed": errors,
        "sources_baselined": baselined_sources,
        "new_projects_count": len(new_projects),
        "enriched_count": enriched_count,
    }
    logger.info("Collection complete: %s", json.dumps(summary, ensure_ascii=False))
    return summary


def _run_preview(
    event: dict[str, Any],
    config: CollectorConfig,
    repo: ProjectsRepository,
    enricher: BedrockEnricher | None,
) -> dict[str, Any]:
    """Enrich up to `limit` recent projects and send a [PREVIEW] digest via Notifier."""
    limit = max(1, min(int(event.get("limit", 5)), 15))
    force_recipient = str(event.get("recipient", "")).strip()

    recent = repo.list_recent_projects(limit=limit)
    if not recent:
        # If table is empty, scrape live and take a sample from across sources.
        collected, _ = collect_sources(timeout=config.http_timeout_seconds)
        for raw_items in collected.values():
            if raw_items:
                item = raw_items[0].to_project_item()
                recent.append(item)
                if len(recent) >= limit:
                    break

    enriched_count = 0
    for item in recent:
        if enricher is not None and not item.enriched:
            enricher.enrich(item)
            if item.enriched:
                enriched_count += 1
        repo.put_project_overwrite(item)

    if recent:
        _invoke_notifier(
            config.notifier_function_name,
            recent,
            subject_prefix="[PREVIEW] ",
            force_recipient=force_recipient,
        )

    return {
        "mode": "preview",
        "preview_projects_count": len(recent),
        "enriched_count": enriched_count,
        "notifier_triggered": bool(recent and config.notifier_function_name),
    }


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    config = load_collector_config()
    repo = ProjectsRepository(config.projects_table_name)
    enricher = BedrockEnricher(config.bedrock_model_id) if config.bedrock_enabled else None
    return run_collection(event or {}, config, repo, enricher)
