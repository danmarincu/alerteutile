"""Unit tests for subscriber matching and HTML/text digest rendering."""

from __future__ import annotations

from notifier.email_renderer import build_subject, render_digest_html, render_digest_text
from shared.models import DocumentLink, ProjectItem, Subscriber


def _make_project(
    *,
    sector: str = "Sector 1",
    project_type: str = "PUD",
    address: str = "Sos. Nordului nr. 44A",
    summary: str = "Construire locuinta colectiva S+P+4E",
) -> ProjectItem:
    return ProjectItem(
        source_id="sector1_pud",
        item_key="key1",
        source_name="Primaria Sector 1",
        sector=sector,
        title=address,
        address=address,
        description=summary,
        project_type=project_type,
        height_regime="S+P+4E",
        function_type="Locuinte colective",
        published_date="05.11.2026",
        deadline_date="20.11.2026",
        summary=summary,
        tags=["locuinte colective"],
        registration_no="",
        source_url="https://primariasector1.ro/consultare",
        documents=[DocumentLink(label="Plansa PDF", url="https://primariasector1.ro/plansa.pdf")],
        raw_text=summary,
        discovered_at="2026-11-29T10:00:00Z",
        enriched=True,
    )


def test_subscriber_filtering_by_sector_type_and_keyword() -> None:
    p1 = _make_project(sector="Sector 1", project_type="PUD", summary="Construire hala industriala")
    p2 = _make_project(sector="Sector 4", project_type="PUD", summary="Construire locuinte colective")
    p3 = _make_project(sector="Sector 1", project_type="Autorizatie", summary="Hala logistica")

    sub = Subscriber(
        email="client@example.com",
        sectors=["Sector 1"],
        project_types=["PUD"],
        keywords=["hala"],
    )
    assert sub.matches(p1) is True
    assert sub.matches(p2) is False
    assert sub.matches(p3) is False


def test_html_renderer_escapes_html_and_groups_by_sector() -> None:
    p = _make_project(address="Str. <script>alert(1)</script> nr. 10")
    html = render_digest_html([p], subscriber_name="Dan", subject_prefix="[PREVIEW] ")
    text = render_digest_text([p], subscriber_name="Dan", subject_prefix="[PREVIEW] ")
    subject = build_subject([p], prefix="[PREVIEW] ")

    assert "<script>" not in html
    assert "&lt;script&gt;" in html
    assert "Sector 1" in html
    assert "S+P+4E" in html
    assert "Plansa PDF" in html
    assert "Buna, Dan," in text
    assert subject.startswith("[PREVIEW] Urbanism Bucuresti: 1 proiect nou (Sector 1)")
