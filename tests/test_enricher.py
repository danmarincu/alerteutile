"""Unit tests for BedrockEnricher Converse parsing and fallback."""

from __future__ import annotations

from botocore.exceptions import ClientError

from collector.enricher import BedrockEnricher
from shared.models import DocumentLink, ProjectItem


def _sample_project() -> ProjectItem:
    return ProjectItem(
        source_id="sector4_pud",
        item_key="abc123",
        source_name="Primaria Sector 4",
        sector="Sector 4",
        title="Drumul Dealu Bradului nr. 168",
        address="Drumul Dealu Bradului nr. 168",
        description="Construire locuinte colective 2S+P+20E",
        project_type="PUD",
        height_regime="",
        function_type="",
        published_date="02.11.2026",
        deadline_date="17.11.2026",
        summary="",
        tags=[],
        registration_no="57712/13.07.2026",
        source_url="https://ps4.ro/urbanism/",
        documents=[DocumentLink(label="PUD.pdf", url="https://ps4.ro/a.pdf")],
        raw_text="Construire locuinte colective 2S+P+20E",
        discovered_at="2026-11-29T10:00:00Z",
    )


class _FakeBedrockToolClient:
    def __init__(self) -> None:
        self.last_kwargs: dict = {}

    def converse(self, **kwargs):
        self.last_kwargs = kwargs
        return {
            "stopReason": "tool_use",
            "output": {
                "message": {
                    "role": "assistant",
                    "content": [
                        {
                            "toolUse": {
                                "toolUseId": "tool-1",
                                "name": "record_urbanism_project",
                                "input": {
                                    "adresa": "Drumul Dealu Bradului nr. 168-176",
                                    "tip_proiect": "PUD",
                                    "regim_inaltime": "2S+P+20E",
                                    "functiune": "Locuinte colective si servicii",
                                    "termen_observatii": "17.11.2026",
                                    "rezumat": "Ansamblu mixt 2S+P+20E cu locuinte colective si showroom.",
                                    "etichete": ["locuinte colective", "servicii"],
                                },
                            }
                        }
                    ],
                }
            },
        }


class _FailingBedrockClient:
    def converse(self, **kwargs):
        raise ClientError(
            {"Error": {"Code": "ThrottlingException", "Message": "Rate exceeded"}},
            "Converse",
        )


def test_enricher_applies_tool_output_and_sets_max_tokens() -> None:
    client = _FakeBedrockToolClient()
    enricher = BedrockEnricher("eu.amazon.nova-lite-v1:0", bedrock_client=client, max_tokens=512)
    project = _sample_project()

    enriched = enricher.enrich(project)

    assert client.last_kwargs["inferenceConfig"]["maxTokens"] == 512
    assert enriched.enriched is True
    assert enriched.address == "Drumul Dealu Bradului nr. 168-176"
    assert enriched.height_regime == "2S+P+20E"
    assert enriched.function_type == "Locuinte colective si servicii"
    assert "Ansamblu mixt" in enriched.summary
    assert enriched.tags == ["locuinte colective", "servicii"]


def test_enricher_falls_back_cleanly_on_bedrock_error() -> None:
    enricher = BedrockEnricher("eu.amazon.nova-lite-v1:0", bedrock_client=_FailingBedrockClient())
    project = _sample_project()

    result = enricher.enrich(project)

    assert result.enriched is False
    assert result.height_regime == "2S+P+20E"
    assert result.address == "Drumul Dealu Bradului nr. 168"
