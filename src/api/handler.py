"""Authenticated HTTP API: recent projects and the caller's subscription."""

from __future__ import annotations

import base64
import json
import logging
import os
from typing import Any

from shared.db import ProjectsRepository, SubscribersRepository
from shared.models import Subscriber, utc_now_iso

logger = logging.getLogger()
logger.setLevel(logging.INFO)

MAX_BODY_BYTES = 16_384
DEFAULT_PROJECT_LIMIT = 30
MAX_PROJECT_LIMIT = 50
MAX_NAME_LENGTH = 120
DEFAULT_SECTORS = ["Sector 3", "Sector 4", "PMB"]
DEFAULT_PROJECT_TYPES = ["PUD", "PUZ"]
MAX_KEYWORDS = 20
MAX_KEYWORD_LENGTH = 80

ALLOWED_SECTORS = {"ALL", "Sector 1", "Sector 2", "Sector 3", "Sector 4", "PMB"}
ALLOWED_PROJECT_TYPES = {"ALL", "PUD", "PUZ", "PUG", "Autorizatie", "Hotarare CGMB", "Altele"}
ALLOWED_DOMAINS = {"urbanism"}
ALLOWED_CITIES = {"bucuresti"}

SECTORS_CATALOG = [
    {
        "id": "Sector 3",
        "label": "Sector 3",
        "baselined": True,
        "feeds": "Consultări PUD + Autorizații de construire (20 documente baseline)",
    },
    {
        "id": "Sector 4",
        "label": "Sector 4",
        "baselined": True,
        "feeds": "Consultări publice urbanism PUD (26 proiecte baseline)",
    },
    {
        "id": "PMB",
        "label": "PMB / CGMB",
        "baselined": True,
        "feeds": "Proiecte în dezbatere publică CGMB - PUZ & urbanism (5 proiecte baseline)",
    },
    {
        "id": "Sector 1",
        "label": "Sector 1",
        "baselined": False,
        "feeds": "În pregătire (necesită egress RO pentru Cloudflare)",
    },
    {
        "id": "Sector 2",
        "label": "Sector 2",
        "baselined": False,
        "feeds": "În pregătire (necesită egress RO pentru public.ps2.ro)",
    },
]


class RequestError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


def lambda_handler(event: dict[str, Any], _context: Any) -> dict[str, Any]:
    projects = ProjectsRepository(os.environ["PROJECTS_TABLE_NAME"])
    subscribers = SubscribersRepository(os.environ["SUBSCRIBERS_TABLE_NAME"])
    return handle_event(event, projects, subscribers)


def handle_event(
    event: dict[str, Any],
    projects: Any,
    subscribers: Any,
) -> dict[str, Any]:
    route = str(event.get("routeKey") or "")
    try:
        caller = verified_caller(event)
        if route == "GET /alerts":
            body = get_alerts(caller, event, projects, subscribers)
        elif route == "PUT /subscription":
            body = put_subscription(caller, event, subscribers)
        else:
            raise RequestError(404, "Rută inexistentă")
        status = 200
        payload: dict[str, Any] = body
    except RequestError as exc:
        status = exc.status
        payload = {"error": exc.message}
    except Exception:
        logger.exception("api_unhandled route=%s", route)
        status = 500
        payload = {"error": "Eroare internă"}
    logger.info("api_result route=%s status=%s", route, status)
    return _response(status, payload)


def verified_caller(event: dict[str, Any]) -> dict[str, str]:
    claims = (
        event.get("requestContext", {})
        .get("authorizer", {})
        .get("jwt", {})
        .get("claims", {})
    )
    if not isinstance(claims, dict) or not claims:
        raise RequestError(401, "Autentificare necesară")
    verified = claims.get("email_verified")
    if verified not in (True, "true"):
        raise RequestError(403, "Email-ul nu este verificat")
    email = str(claims.get("email", "")).strip().lower()
    if "@" not in email or len(email) > 320:
        raise RequestError(403, "Token fără email")
    given_name, family_name = _person_name(claims)
    return {
        "email": email,
        "given_name": given_name,
        "family_name": family_name,
    }


def get_alerts(
    caller: dict[str, str],
    event: dict[str, Any],
    projects: Any,
    subscribers: Any,
) -> dict[str, Any]:
    subscriber = _subscriber_with_identity(caller, subscribers, create=True)
    recent = projects.list_recent_projects(limit=_project_limit(event))
    return {
        "subscription": subscriber.to_public_dict() if subscriber else None,
        "projects": [project.to_public_dict() for project in recent],
        "sectors_catalog": SECTORS_CATALOG,
    }


def put_subscription(caller: dict[str, str], event: dict[str, Any], subscribers: Any) -> dict[str, Any]:
    payload = _json_body(event)
    subscriber = _subscriber_from_payload(caller, payload, subscribers)
    subscribers.upsert_subscriber(subscriber)
    return {"subscription": subscriber.to_public_dict()}


def _person_name(claims: dict[str, Any]) -> tuple[str, str]:
    given_name = _clean_name(claims.get("given_name"))
    family_name = _clean_name(claims.get("family_name"))
    if given_name or family_name:
        return given_name, family_name
    full_name = _clean_name(claims.get("name"))
    if not full_name:
        return "", ""
    given_name, _, family_name = full_name.partition(" ")
    return given_name, family_name.strip()


def _clean_name(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    return " ".join(value.split())[:MAX_NAME_LENGTH]


def _display_name(given_name: str, family_name: str) -> str:
    return " ".join(part for part in (given_name, family_name) if part)[:MAX_NAME_LENGTH]


def _subscriber_with_identity(
    caller: dict[str, str],
    subscribers: Any,
    *,
    create: bool,
) -> Subscriber | None:
    existing = subscribers.get_subscriber(caller["email"])
    given_name = caller["given_name"]
    family_name = caller["family_name"]
    if not given_name and not family_name:
        return existing
    display_name = _display_name(given_name, family_name)
    if existing is None:
        if not create:
            return None
        created = Subscriber(
            email=caller["email"],
            name=display_name,
            given_name=given_name,
            family_name=family_name,
            active=True,
            sectors=list(DEFAULT_SECTORS),
            project_types=list(DEFAULT_PROJECT_TYPES),
            updated_at=utc_now_iso(),
        )
        subscribers.upsert_subscriber(created)
        return created
    if (
        existing.given_name == given_name
        and existing.family_name == family_name
        and existing.name == display_name
    ):
        return existing
    existing.given_name = given_name
    existing.family_name = family_name
    existing.name = display_name
    existing.updated_at = utc_now_iso()
    subscribers.upsert_subscriber(existing)
    return existing


def _subscriber_from_payload(
    caller: dict[str, str],
    payload: dict[str, Any],
    subscribers: Any,
) -> Subscriber:
    existing = subscribers.get_subscriber(caller["email"])
    given_name = caller["given_name"] or (existing.given_name if existing else "")
    family_name = caller["family_name"] or (existing.family_name if existing else "")
    display_name = _display_name(given_name, family_name) or (existing.name if existing else "")
    active = payload.get("active", True)
    if not isinstance(active, bool):
        raise RequestError(400, "Câmp invalid: active")
    domain = payload.get("domain", "urbanism")
    city = payload.get("city", "bucuresti")
    if domain not in ALLOWED_DOMAINS:
        raise RequestError(400, "Câmp invalid: domain")
    if city not in ALLOWED_CITIES:
        raise RequestError(400, "Câmp invalid: city")
    return Subscriber(
        email=caller["email"],
        name=display_name,
        given_name=given_name,
        family_name=family_name,
        active=active,
        sectors=_string_list(payload.get("sectors", ["ALL"]), ALLOWED_SECTORS, "sectors"),
        project_types=_string_list(
            payload.get("project_types", ["ALL"]),
            ALLOWED_PROJECT_TYPES,
            "project_types",
        ),
        keywords=_keywords(payload.get("keywords", [])),
        domain=str(domain),
        city=str(city),
        updated_at=utc_now_iso(),
    )


def _string_list(value: Any, allowed: set[str], field: str) -> list[str]:
    if not isinstance(value, list) or len(value) > 20:
        raise RequestError(400, f"Câmp invalid: {field}")
    items = [str(item).strip() for item in value if str(item).strip()]
    if any(item not in allowed for item in items):
        raise RequestError(400, f"Câmp invalid: {field}")
    return items


def _keywords(value: Any) -> list[str]:
    if not isinstance(value, list) or len(value) > MAX_KEYWORDS:
        raise RequestError(400, "Câmp invalid: keywords")
    keywords: list[str] = []
    for item in value:
        if not isinstance(item, str):
            raise RequestError(400, "Câmp invalid: keywords")
        keyword = item.strip()
        if not keyword:
            continue
        if len(keyword) > MAX_KEYWORD_LENGTH:
            raise RequestError(400, "Câmp invalid: keywords")
        keywords.append(keyword)
    return keywords


def _project_limit(event: dict[str, Any]) -> int:
    raw = (event.get("queryStringParameters") or {}).get("limit", str(DEFAULT_PROJECT_LIMIT))
    try:
        limit = int(raw)
    except (TypeError, ValueError):
        raise RequestError(400, "Câmp invalid: limit") from None
    if limit < 1 or limit > MAX_PROJECT_LIMIT:
        raise RequestError(400, "Câmp invalid: limit")
    return limit


def _json_body(event: dict[str, Any]) -> dict[str, Any]:
    raw = event.get("body") or ""
    if not isinstance(raw, str):
        raise RequestError(400, "Corp invalid")
    if event.get("isBase64Encoded"):
        try:
            raw = base64.b64decode(raw).decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            raise RequestError(400, "Corp invalid") from None
    if len(raw.encode("utf-8")) > MAX_BODY_BYTES:
        raise RequestError(400, "Corp prea mare")
    if not raw.strip():
        return {}
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        raise RequestError(400, "JSON invalid") from None
    if not isinstance(payload, dict):
        raise RequestError(400, "Corp invalid")
    return payload


def _response(status: int, payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "statusCode": status,
        "headers": {"content-type": "application/json; charset=utf-8"},
        "body": json.dumps(payload, ensure_ascii=False),
    }
