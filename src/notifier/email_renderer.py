"""Responsive HTML and plain-text email digest renderer for urbanism alerts."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from html import escape

from shared.models import ProjectItem

SECTOR_ORDER = [
    "Sector 1",
    "Sector 2",
    "Sector 3",
    "Sector 4",
    "Sector 5",
    "Sector 6",
    "PMB",
]

TYPE_BADGE_COLORS = {
    "PUD": ("#1d4ed8", "#dbeafe"),
    "PUZ": ("#7c2d12", "#ffedd5"),
    "PUG": ("#581c87", "#f3e8ff"),
    "Autorizatie": ("#166534", "#dcfce7"),
    "Hotarare CGMB": ("#3730a3", "#e0e7ff"),
    "Altele": ("#334155", "#f1f5f9"),
}


def _sector_sort_key(sector: str) -> tuple[int, str]:
    try:
        return (SECTOR_ORDER.index(sector), sector)
    except ValueError:
        return (len(SECTOR_ORDER), sector)


def build_subject(projects: list[ProjectItem], prefix: str = "") -> str:
    count = len(projects)
    sectors = sorted({p.sector for p in projects}, key=_sector_sort_key)
    sectors_label = ", ".join(sectors[:3])
    if len(sectors) > 3:
        sectors_label += f" +{len(sectors) - 3}"
    noun = "proiect nou" if count == 1 else "proiecte noi"
    today = datetime.now(timezone.utc).strftime("%d.%m.%Y")
    return f"{prefix}Urbanism Bucuresti: {count} {noun} ({sectors_label}) - {today}"


def render_digest_html(
    projects: list[ProjectItem],
    *,
    subscriber_name: str = "",
    subject_prefix: str = "",
) -> str:
    grouped: dict[str, list[ProjectItem]] = defaultdict(list)
    for project in projects:
        grouped[project.sector].append(project)

    ordered_sectors = sorted(grouped.keys(), key=_sector_sort_key)
    today = datetime.now(timezone.utc).strftime("%d.%m.%Y")
    greeting = f"Buna, {escape(subscriber_name)}," if subscriber_name else "Buna,"
    count = len(projects)
    noun = "proiect nou publicat" if count == 1 else "proiecte noi publicate"
    preview_banner = ""
    if subject_prefix.strip():
        preview_banner = (
            '<div style="background:#fef3c7;border:1px solid #f59e0b;color:#92400e;'
            'padding:10px 14px;border-radius:8px;font-size:13px;margin-bottom:16px;">'
            f"<strong>{escape(subject_prefix.strip())}</strong> "
            "Acesta este un digest de test generat din proiectele recente colectate."
            "</div>"
        )

    sections_html: list[str] = []
    for sector in ordered_sectors:
        sector_items = grouped[sector]
        cards_html: list[str] = []
        for item in sector_items:
            fg, bg = TYPE_BADGE_COLORS.get(item.project_type, TYPE_BADGE_COLORS["Altele"])
            heading = item.address or item.title
            summary = item.summary or item.description

            badges = [
                f'<span style="display:inline-block;background:{bg};color:{fg};'
                f'font-weight:600;font-size:11px;padding:3px 8px;border-radius:999px;'
                f'margin-right:6px;">{escape(item.project_type)}</span>'
            ]
            if item.height_regime:
                badges.append(
                    '<span style="display:inline-block;background:#f1f5f9;color:#0f172a;'
                    'font-weight:600;font-size:11px;padding:3px 8px;border-radius:999px;'
                    f'margin-right:6px;">{escape(item.height_regime)}</span>'
                )
            if item.function_type:
                badges.append(
                    '<span style="display:inline-block;background:#f8fafc;color:#475569;'
                    'border:1px solid #e2e8f0;font-size:11px;padding:2px 8px;'
                    f'border-radius:999px;">{escape(item.function_type)}</span>'
                )

            meta_parts: list[str] = []
            if item.published_date:
                meta_parts.append(f"<strong>Publicat:</strong> {escape(item.published_date)}")
            if item.deadline_date:
                meta_parts.append(f"<strong>Termen observatii:</strong> {escape(item.deadline_date)}")
            if item.registration_no:
                meta_parts.append(f"<strong>Nr. inreg:</strong> {escape(item.registration_no)}")
            meta_line = " &nbsp;|&nbsp; ".join(meta_parts)

            doc_links: list[str] = []
            for doc in item.documents[:4]:
                doc_links.append(
                    f'<a href="{escape(doc.url)}" style="color:#1d4ed8;text-decoration:none;'
                    f'font-size:13px;margin-right:12px;">{escape(doc.label[:60])}</a>'
                )
            if item.source_url and not any(d.url == item.source_url for d in item.documents[:4]):
                doc_links.append(
                    f'<a href="{escape(item.source_url)}" style="color:#475569;'
                    f'text-decoration:underline;font-size:13px;">Pagina sursa</a>'
                )

            cards_html.append(
                '<div style="border:1px solid #e2e8f0;border-radius:10px;padding:16px;'
                'margin-bottom:12px;background:#ffffff;">'
                f'<div style="margin-bottom:8px;">{"".join(badges)}</div>'
                '<div style="font-size:16px;font-weight:700;color:#0f172a;'
                f'line-height:1.35;margin-bottom:6px;">{escape(heading)}</div>'
                '<div style="font-size:14px;color:#334155;line-height:1.5;'
                f'margin-bottom:10px;">{escape(summary)}</div>'
                + (
                    f'<div style="font-size:12px;color:#64748b;margin-bottom:10px;">{meta_line}</div>'
                    if meta_line
                    else ""
                )
                + (
                    '<div style="padding-top:8px;border-top:1px solid #f1f5f9;">'
                    + "".join(doc_links)
                    + "</div>"
                    if doc_links
                    else ""
                )
                + "</div>"
            )

        sections_html.append(
            '<div style="margin-top:22px;">'
            '<div style="font-size:13px;font-weight:700;text-transform:uppercase;'
            'letter-spacing:0.06em;color:#475569;border-bottom:2px solid #0f172a;'
            f'padding-bottom:6px;margin-bottom:12px;">{escape(sector)} '
            f'<span style="font-weight:400;color:#64748b;">({len(sector_items)})</span></div>'
            + "".join(cards_html)
            + "</div>"
        )

    return f"""<!DOCTYPE html>
<html lang="ro">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Alerte Urbanism Bucuresti</title>
</head>
<body style="margin:0;padding:0;background:#f8fafc;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;color:#0f172a;">
  <div style="max-width:680px;margin:0 auto;padding:24px 16px;">
    <div style="background:#0f172a;color:#ffffff;padding:20px 24px;border-radius:12px 12px 0 0;">
      <div style="font-size:12px;text-transform:uppercase;letter-spacing:0.08em;color:#94a3b8;">Alerte Urbanism Bucuresti</div>
      <div style="font-size:22px;font-weight:700;margin-top:4px;">{count} {noun}</div>
      <div style="font-size:13px;color:#cbd5e1;margin-top:4px;">Data raport: {today} | Surse monitorizate: PMB, Sectoarele 1-4</div>
    </div>
    <div style="background:#ffffff;padding:20px 24px;border:1px solid #e2e8f0;border-top:none;border-radius:0 0 12px 12px;">
      {preview_banner}
      <p style="margin:0 0 8px 0;font-size:14px;color:#334155;">{greeting}</p>
      <p style="margin:0 0 12px 0;font-size:14px;color:#475569;line-height:1.5;">
        Mai jos gasesti documentatiile noi identificate pe site-urile primariilor din Bucuresti conform filtrelor tale.
      </p>
      {"".join(sections_html)}
      <div style="margin-top:28px;padding-top:16px;border-top:1px solid #e2e8f0;font-size:12px;color:#94a3b8;line-height:1.5;">
        Datele provin din sursele publice oficiale ale PMB si primariilor de sector.
        Pentru a modifica sectoarele monitorizate sau cuvintele-cheie, raspunde direct la acest email.
      </div>
    </div>
  </div>
</body>
</html>"""


def render_digest_text(
    projects: list[ProjectItem],
    *,
    subscriber_name: str = "",
    subject_prefix: str = "",
) -> str:
    grouped: dict[str, list[ProjectItem]] = defaultdict(list)
    for project in projects:
        grouped[project.sector].append(project)

    lines: list[str] = []
    if subject_prefix.strip():
        lines.append(f"{subject_prefix.strip()} Digest de test")
        lines.append("")
    lines.append(f"Buna, {subscriber_name}," if subscriber_name else "Buna,")
    lines.append(f"Am identificat {len(projects)} proiecte noi de urbanism in Bucuresti:")
    lines.append("")

    for sector in sorted(grouped.keys(), key=_sector_sort_key):
        lines.append(f"=== {sector} ({len(grouped[sector])}) ===")
        for item in grouped[sector]:
            heading = item.address or item.title
            height = f" | {item.height_regime}" if item.height_regime else ""
            lines.append(f"- [{item.project_type}{height}] {heading}")
            if item.summary:
                lines.append(f"  {item.summary}")
            dates = []
            if item.published_date:
                dates.append(f"Publicat: {item.published_date}")
            if item.deadline_date:
                dates.append(f"Termen: {item.deadline_date}")
            if dates:
                lines.append(f"  {' | '.join(dates)}")
            for doc in item.documents[:3]:
                lines.append(f"  Document ({doc.label[:50]}): {doc.url}")
            if item.source_url:
                lines.append(f"  Sursa: {item.source_url}")
            lines.append("")

    return "\n".join(lines).strip()
