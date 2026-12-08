"""Domain models for urbanism projects and email subscribers."""

from __future__ import annotations

import hashlib
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def strip_diacritics(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in normalized if not unicodedata.combining(ch))


def make_stable_key(*parts: str) -> str:
    joined = "|".join(p.strip() for p in parts if p and p.strip())
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()[:20]


@dataclass
class DocumentLink:
    label: str
    url: str

    def to_dict(self) -> dict[str, str]:
        return {"label": self.label, "url": self.url}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DocumentLink:
        return cls(label=str(data.get("label", "Document")), url=str(data.get("url", "")))


@dataclass
class RawProject:
    source_id: str
    source_name: str
    sector: str
    item_key: str
    title: str
    address: str
    description: str
    project_type: str
    published_date: str
    deadline_date: str
    source_url: str
    documents: list[DocumentLink] = field(default_factory=list)
    registration_no: str = ""
    raw_text: str = ""

    def to_project_item(self, discovered_at: str | None = None) -> ProjectItem:
        ts = discovered_at or utc_now_iso()
        return ProjectItem(
            source_id=self.source_id,
            item_key=self.item_key,
            source_name=self.source_name,
            sector=self.sector,
            title=self.title,
            address=self.address,
            description=self.description,
            project_type=self.project_type,
            height_regime="",
            function_type="",
            published_date=self.published_date,
            deadline_date=self.deadline_date,
            summary=self.description or self.title,
            tags=[],
            registration_no=self.registration_no,
            source_url=self.source_url,
            documents=list(self.documents),
            raw_text=self.raw_text,
            discovered_at=ts,
            enriched=False,
        )


@dataclass
class ProjectItem:
    source_id: str
    item_key: str
    source_name: str
    sector: str
    title: str
    address: str
    description: str
    project_type: str
    height_regime: str
    function_type: str
    published_date: str
    deadline_date: str
    summary: str
    tags: list[str]
    registration_no: str
    source_url: str
    documents: list[DocumentLink]
    raw_text: str
    discovered_at: str
    enriched: bool = False

    def to_dynamo_item(self) -> dict[str, Any]:
        return {
            "pk": self.source_id,
            "sk": self.item_key,
            "gsi1pk": "PROJECT",
            "gsi1sk": f"{self.discovered_at}#{self.source_id}#{self.item_key}",
            "source_id": self.source_id,
            "item_key": self.item_key,
            "source_name": self.source_name,
            "sector": self.sector,
            "title": self.title,
            "address": self.address,
            "description": self.description,
            "project_type": self.project_type,
            "height_regime": self.height_regime,
            "function_type": self.function_type,
            "published_date": self.published_date,
            "deadline_date": self.deadline_date,
            "summary": self.summary,
            "tags": self.tags,
            "registration_no": self.registration_no,
            "source_url": self.source_url,
            "documents": [doc.to_dict() for doc in self.documents],
            "raw_text": self.raw_text[:4000],
            "discovered_at": self.discovered_at,
            "enriched": self.enriched,
        }

    def to_public_dict(self) -> dict[str, Any]:
        item = self.to_dynamo_item()
        for key in ("pk", "sk", "gsi1pk", "gsi1sk", "raw_text"):
            item.pop(key, None)
        return item

    @classmethod
    def from_dynamo_item(cls, data: dict[str, Any]) -> ProjectItem:
        docs = [DocumentLink.from_dict(d) for d in data.get("documents", [])]
        return cls(
            source_id=str(data.get("source_id", data.get("pk", ""))),
            item_key=str(data.get("item_key", data.get("sk", ""))),
            source_name=str(data.get("source_name", "")),
            sector=str(data.get("sector", "")),
            title=str(data.get("title", "")),
            address=str(data.get("address", "")),
            description=str(data.get("description", "")),
            project_type=str(data.get("project_type", "Altele")),
            height_regime=str(data.get("height_regime", "")),
            function_type=str(data.get("function_type", "")),
            published_date=str(data.get("published_date", "")),
            deadline_date=str(data.get("deadline_date", "")),
            summary=str(data.get("summary", "")),
            tags=[str(t) for t in data.get("tags", [])],
            registration_no=str(data.get("registration_no", "")),
            source_url=str(data.get("source_url", "")),
            documents=docs,
            raw_text=str(data.get("raw_text", "")),
            discovered_at=str(data.get("discovered_at", "")),
            enriched=bool(data.get("enriched", False)),
        )

    def searchable_text(self) -> str:
        blob = " ".join(
            [
                self.sector,
                self.title,
                self.address,
                self.description,
                self.project_type,
                self.height_regime,
                self.function_type,
                self.summary,
                " ".join(self.tags),
            ]
        )
        return strip_diacritics(blob).lower()


@dataclass
class Subscriber:
    email: str
    name: str = ""
    given_name: str = ""
    family_name: str = ""
    active: bool = True
    sectors: list[str] = field(default_factory=lambda: ["ALL"])
    project_types: list[str] = field(default_factory=lambda: ["ALL"])
    keywords: list[str] = field(default_factory=list)
    domain: str = "urbanism"
    city: str = "bucuresti"
    updated_at: str = ""

    @classmethod
    def from_dynamo_item(cls, data: dict[str, Any]) -> Subscriber:
        return cls(
            email=str(data["email"]),
            name=str(data.get("name", "")),
            given_name=str(data.get("given_name", "")),
            family_name=str(data.get("family_name", "")),
            active=bool(data.get("active", True)),
            sectors=[str(s) for s in data.get("sectors", ["ALL"])],
            project_types=[str(t) for t in data.get("project_types", ["ALL"])],
            keywords=[str(k) for k in data.get("keywords", []) if str(k).strip()],
            domain=str(data.get("domain") or "urbanism"),
            city=str(data.get("city") or "bucuresti"),
            updated_at=str(data.get("updated_at", "")),
        )

    def to_dynamo_item(self) -> dict[str, Any]:
        return {
            "email": self.email.strip().lower(),
            "name": self.name,
            "given_name": self.given_name,
            "family_name": self.family_name,
            "active": self.active,
            "sectors": self.sectors or ["ALL"],
            "project_types": self.project_types or ["ALL"],
            "keywords": self.keywords,
            "domain": self.domain or "urbanism",
            "city": self.city or "bucuresti",
            "updated_at": self.updated_at or utc_now_iso(),
        }

    def to_public_dict(self) -> dict[str, Any]:
        item = self.to_dynamo_item()
        item["updated_at"] = self.updated_at
        return item

    def matches(self, project: ProjectItem) -> bool:
        if not self.active:
            return False

        norm_sectors = {strip_diacritics(s).lower() for s in self.sectors}
        if "all" not in norm_sectors:
            if strip_diacritics(project.sector).lower() not in norm_sectors:
                return False

        norm_types = {strip_diacritics(t).lower() for t in self.project_types}
        if "all" not in norm_types:
            if strip_diacritics(project.project_type).lower() not in norm_types:
                return False

        if self.keywords:
            haystack = project.searchable_text()
            if not any(strip_diacritics(kw).lower() in haystack for kw in self.keywords):
                return False

        return True
