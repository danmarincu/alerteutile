"""Amazon Bedrock Converse API enricher for urbanism project metadata."""

from __future__ import annotations

import json
import logging
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from collector.sources import extract_height_regime_hint
from shared.models import ProjectItem

logger = logging.getLogger(__name__)

ALLOWED_PROJECT_TYPES = {"PUD", "PUZ", "PUG", "Autorizatie", "Hotarare CGMB", "Altele"}

EXTRACTION_TOOL_CONFIG: dict[str, Any] = {
    "tools": [
        {
            "toolSpec": {
                "name": "record_urbanism_project",
                "description": (
                    "Extrage campuri structurate pentru un proiect de urbanism din Bucuresti "
                    "(adresa, tip documentatie, regim de inaltime, functiune, termen, rezumat)."
                ),
                "inputSchema": {
                    "json": {
                        "type": "object",
                        "properties": {
                            "adresa": {
                                "type": "string",
                                "description": "Adresa postala curata din Bucuresti (ex. Sos. Nordului nr. 44A), sau sir gol daca lipseste.",
                            },
                            "tip_proiect": {
                                "type": "string",
                                "enum": [
                                    "PUD",
                                    "PUZ",
                                    "PUG",
                                    "Autorizatie",
                                    "Hotarare CGMB",
                                    "Altele",
                                ],
                                "description": "Tipul documentatiei de urbanism.",
                            },
                            "regim_inaltime": {
                                "type": "string",
                                "description": "Regimul de inaltime exact (ex. 2S+P+20E, S+P+4E+E5r), sau sir gol daca nu este mentionat.",
                            },
                            "functiune": {
                                "type": "string",
                                "description": "Functiunea principala (ex. Locuinte colective si servicii, Hala industriala, Locuinta individuala).",
                            },
                            "termen_observatii": {
                                "type": "string",
                                "description": "Data limita pentru observatii / consultare publica (DD.MM.YYYY), sau sir gol daca nu reiese din text.",
                            },
                            "rezumat": {
                                "type": "string",
                                "description": "Rezumat concis in limba romana (1 propozitie, max 180 caractere) util unui dezvoltator sau arhitect.",
                            },
                            "etichete": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": "2-4 etichete scurte relevante (ex. locuinte colective, comercial, birouri, rezidential, industrial).",
                            },
                        },
                        "required": [
                            "adresa",
                            "tip_proiect",
                            "regim_inaltime",
                            "functiune",
                            "termen_observatii",
                            "rezumat",
                            "etichete",
                        ],
                    }
                },
            }
        }
    ],
    "toolChoice": {"tool": {"name": "record_urbanism_project"}},
}

SYSTEM_PROMPT = (
    "Esti un analist de urbanism si imobiliare din Bucuresti. "
    "Primesti textul brut extras de pe site-ul unei primarii din Bucuresti. "
    "Extrage strict informatiile prezente in text, fara sa inventezi adrese, inaltimi sau termene. "
    "Apeleaza intotdeauna tool-ul record_urbanism_project."
)


class BedrockEnricher:
    def __init__(
        self,
        model_id: str,
        *,
        bedrock_client: Any | None = None,
        max_tokens: int = 1536,
    ) -> None:
        self._model_id = model_id
        self._max_tokens = max_tokens
        self._client = bedrock_client or boto3.client(
            "bedrock-runtime",
            config=Config(
                retries={"max_attempts": 5, "mode": "adaptive"},
                connect_timeout=5,
                read_timeout=25,
            ),
        )

    def enrich(self, project: ProjectItem) -> ProjectItem:
        """Enrich a ProjectItem in place using Bedrock Converse API with safe fallback."""
        fallback_height = extract_height_regime_hint(
            f"{project.title} {project.description} {project.raw_text}"
        )
        if fallback_height and not project.height_regime:
            project.height_regime = fallback_height

        user_prompt = (
            f"Sursa: {project.source_name}\n"
            f"Sector: {project.sector}\n"
            f"Tip initial: {project.project_type}\n"
            f"Data publicare: {project.published_date}\n"
            f"Termen initial: {project.deadline_date}\n"
            f"Titlu: {project.title}\n"
            f"Adresa initiala: {project.address}\n"
            f"Descriere: {project.description}\n"
            f"Text brut: {project.raw_text[:2000]}"
        )

        try:
            converse_kwargs: dict[str, Any] = {
                "modelId": self._model_id,
                "system": [{"text": SYSTEM_PROMPT}],
                "messages": [{"role": "user", "content": [{"text": user_prompt}]}],
                "inferenceConfig": {
                    "maxTokens": self._max_tokens,
                },
                "toolConfig": EXTRACTION_TOOL_CONFIG,
            }
            if "ergo" in self._model_id.lower():
                converse_kwargs["additionalModelRequestFields"] = {
                    "reasoningConfig": {"type": "disabled"}
                }
            response = self._client.converse(**converse_kwargs)
            extracted = self._parse_response(response)
            if extracted:
                self._apply_extracted(project, extracted)
                project.enriched = True
            else:
                logger.warning(
                    "Bedrock returned no structured payload for %s/%s (stopReason=%s); keeping parsed fields",
                    project.source_id,
                    project.item_key,
                    response.get("stopReason"),
                )
        except (ClientError, BotoCoreError) as exc:
            logger.warning(
                "Bedrock enrichment failed for %s/%s (%s); keeping parsed fields",
                project.source_id,
                project.item_key,
                exc,
            )
        except Exception as exc:
            logger.warning(
                "Unexpected error enriching %s/%s (%s); keeping parsed fields",
                project.source_id,
                project.item_key,
                exc,
            )

        return project

    @staticmethod
    def _parse_response(response: dict[str, Any]) -> dict[str, Any] | None:
        content = response.get("output", {}).get("message", {}).get("content", [])
        for block in content:
            if "toolUse" in block:
                tool_input = block["toolUse"].get("input")
                if isinstance(tool_input, dict):
                    return tool_input
        # Fallback: parse raw JSON if the model returned text instead of a tool call.
        for block in content:
            text = block.get("text")
            if isinstance(text, str) and "{" in text:
                start = text.find("{")
                end = text.rfind("}")
                if end > start:
                    try:
                        parsed = json.loads(text[start : end + 1])
                        if isinstance(parsed, dict):
                            return parsed
                    except json.JSONDecodeError:
                        return None
        return None

    @staticmethod
    def _apply_extracted(project: ProjectItem, data: dict[str, Any]) -> None:
        adresa = str(data.get("adresa") or "").strip()[:240]
        if adresa:
            project.address = adresa

        tip = str(data.get("tip_proiect") or "").strip()
        if tip in ALLOWED_PROJECT_TYPES:
            project.project_type = tip

        regim = str(data.get("regim_inaltime") or "").strip()[:80]
        if regim:
            project.height_regime = regim

        functiune = str(data.get("functiune") or "").strip()[:160]
        if functiune:
            project.function_type = functiune

        termen = str(data.get("termen_observatii") or "").strip()[:40]
        if termen and not project.deadline_date:
            project.deadline_date = termen

        rezumat = str(data.get("rezumat") or "").strip()[:260]
        if rezumat:
            project.summary = rezumat

        raw_tags = data.get("etichete")
        if isinstance(raw_tags, list):
            clean_tags = [str(t).strip().lower()[:40] for t in raw_tags if str(t).strip()]
            project.tags = clean_tags[:6]
