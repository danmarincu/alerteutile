"""Unit tests for the authenticated alerts API."""

from __future__ import annotations

import json

from api.handler import handle_event
from shared.models import DocumentLink, ProjectItem, Subscriber


class FakeProjects:
    def __init__(self, projects: list[ProjectItem]) -> None:
        self.projects = projects
        self.limit = None

    def list_recent_projects(self, limit: int = 10) -> list[ProjectItem]:
        self.limit = limit
        return self.projects[:limit]


class FakeSubscribers:
    def __init__(self) -> None:
        self.rows: dict[str, Subscriber] = {}

    def get_subscriber(self, email: str) -> Subscriber | None:
        return self.rows.get(email)

    def upsert_subscriber(self, subscriber: Subscriber) -> None:
        self.rows[subscriber.email.strip().lower()] = subscriber


def _project() -> ProjectItem:
    return ProjectItem(
        source_id="sector4_pud",
        item_key="abc",
        source_name="Sector 4",
        sector="Sector 4",
        title="Drumul Cretestilor",
        address="Drumul Cretestilor nr. 37-47",
        description="descriere interna",
        project_type="PUD",
        height_regime="P+4",
        function_type="locuinte",
        published_date="07.12.2026",
        deadline_date="22.12.2026",
        summary="Imobil de locuinte",
        tags=["pud"],
        registration_no="",
        source_url="https://ps4.ro/urbanism",
        documents=[DocumentLink(label="PDF", url="https://ps4.ro/a.pdf")],
        raw_text="text brut care nu trebuie expus",
        discovered_at="2026-12-07T10:00:00Z",
        enriched=True,
    )


def _event(
    route: str,
    *,
    email: str = "user@example.com",
    verified: object = "true",
    body: dict | None = None,
    claims: dict | None = None,
) -> dict:
    token_claims = {
        "email": email,
        "email_verified": verified,
    }
    if claims:
        token_claims.update(claims)
    event = {
        "routeKey": route,
        "requestContext": {
            "authorizer": {
                "jwt": {
                    "claims": token_claims,
                }
            }
        },
        "queryStringParameters": None,
    }
    if body is not None:
        event["body"] = json.dumps(body)
    return event


def test_get_alerts_uses_token_email_and_hides_raw_text() -> None:
    projects = FakeProjects([_project()])
    subscribers = FakeSubscribers()
    subscribers.rows["user@example.com"] = Subscriber(
        email="user@example.com",
        name="Birou",
        sectors=["Sector 4"],
        project_types=["PUD"],
        updated_at="2026-12-01T00:00:00Z",
    )
    response = handle_event(_event("GET /alerts"), projects, subscribers)
    payload = json.loads(response["body"])

    assert response["statusCode"] == 200
    assert payload["subscription"]["email"] == "user@example.com"
    assert payload["subscription"]["updated_at"] == "2026-12-01T00:00:00Z"
    assert payload["projects"][0]["title"] == "Drumul Cretestilor"
    assert "raw_text" not in payload["projects"][0]
    assert payload["sectors_catalog"][0]["id"] == "Sector 3"
    assert projects.limit == 30


def test_get_alerts_without_subscription_returns_null_profile() -> None:
    response = handle_event(_event("GET /alerts"), FakeProjects([]), FakeSubscribers())
    payload = json.loads(response["body"])
    assert response["statusCode"] == 200
    assert payload["subscription"] is None
    assert payload["projects"] == []


def test_put_subscription_ignores_body_email() -> None:
    subscribers = FakeSubscribers()
    response = handle_event(
        _event(
            "PUT /subscription",
            email="Owner@Example.com",
            body={
                "email": "attacker@example.com",
                "name": "Birou",
                "active": False,
                "sectors": ["PMB"],
                "project_types": ["PUZ"],
                "keywords": ["  hala  ", ""],
            },
        ),
        FakeProjects([]),
        subscribers,
    )
    payload = json.loads(response["body"])
    assert response["statusCode"] == 200
    assert payload["subscription"]["email"] == "owner@example.com"
    assert "attacker@example.com" not in subscribers.rows
    saved = subscribers.rows["owner@example.com"]
    assert saved.active is False
    assert saved.sectors == ["PMB"]
    assert saved.keywords == ["hala"]
    assert saved.domain == "urbanism"
    assert saved.name == ""


def test_get_saves_google_name_into_subscribers() -> None:
    subscribers = FakeSubscribers()
    response = handle_event(
        _event(
            "GET /alerts",
            claims={"given_name": "Dan", "family_name": "Marincu", "name": "Ignored"},
        ),
        FakeProjects([]),
        subscribers,
    )
    payload = json.loads(response["body"])
    saved = subscribers.rows["user@example.com"]
    assert response["statusCode"] == 200
    assert saved.given_name == "Dan"
    assert saved.family_name == "Marincu"
    assert saved.name == "Dan Marincu"
    assert saved.sectors == ["Sector 3", "Sector 4", "PMB"]
    assert payload["subscription"]["name"] == "Dan Marincu"


def test_put_saves_signup_name_and_ignores_body_name() -> None:
    subscribers = FakeSubscribers()
    response = handle_event(
        _event(
            "PUT /subscription",
            claims={"given_name": "Ana", "family_name": "Popescu"},
            body={
                "name": "Alt Nume",
                "active": True,
                "sectors": ["Sector 4"],
                "project_types": ["PUD"],
                "keywords": [],
            },
        ),
        FakeProjects([]),
        subscribers,
    )
    saved = subscribers.rows["user@example.com"]
    assert response["statusCode"] == 200
    assert saved.given_name == "Ana"
    assert saved.family_name == "Popescu"
    assert saved.name == "Ana Popescu"
    assert saved.sectors == ["Sector 4"]


def test_rejects_missing_or_unverified_email() -> None:
    missing = handle_event({"routeKey": "GET /alerts"}, FakeProjects([]), FakeSubscribers())
    unverified = handle_event(
        _event("GET /alerts", verified="false"),
        FakeProjects([]),
        FakeSubscribers(),
    )
    assert missing["statusCode"] == 401
    assert unverified["statusCode"] == 403


def test_put_rejects_unknown_sector() -> None:
    response = handle_event(
        _event("PUT /subscription", body={"sectors": ["Sector 9"]}),
        FakeProjects([]),
        FakeSubscribers(),
    )
    assert response["statusCode"] == 400
    assert "sectors" in json.loads(response["body"])["error"]
