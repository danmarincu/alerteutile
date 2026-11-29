"""Live parsers for Bucharest municipal urbanism sources (PMB and Sectors 1-4)."""

from __future__ import annotations

import logging
import re
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Callable
from urllib.parse import quote, urljoin

import requests
import urllib3
from bs4 import BeautifulSoup

from shared.models import DocumentLink, RawProject, make_stable_key, strip_diacritics

logger = logging.getLogger(__name__)

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

HEIGHT_REGIME_RE = re.compile(
    r"\b(?:(?:\d*[SD]s?|S\s*tehnic|Stehnic|Sp|D)\s*\+\s*)?P(?:\s*\+\s*(?:\d+\s*E[r]?(?:-\d+E?r?)?|E\d+(?:-\d+)?[r]?|M|POD|Et\.?\s*\d+))+\b",
    re.IGNORECASE,
)

PMB_URBANISM_KEYWORDS = (
    "puz",
    "pud",
    "pug",
    "urbanis",
    "amenajare a teritoriului",
    "dezvoltare urban",
    "arhitectur",
    "plan urbanistic",
    "construir",
    "imobil",
    "cladir",
    "parcelar",
    "ctatu",
    "c.t.a.t.u",
    "reglementar",
    "autorizati",
)


@dataclass(frozen=True)
class SourceDefinition:
    source_id: str
    source_name: str
    sector: str
    url: str
    fetcher: Callable[[requests.Session, int], list[RawProject]]


def _clean_space(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def extract_height_regime_hint(text: str) -> str:
    match = HEIGHT_REGIME_RE.search(text or "")
    return _clean_space(match.group(0)) if match else ""


def _create_session() -> requests.Session:
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": DEFAULT_USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "ro-RO,ro;q=0.9,en-US;q=0.8,en;q=0.7",
            "Upgrade-Insecure-Requests": "1",
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none",
            "Sec-Fetch-User": "?1",
        }
    )
    return session


def parse_sector1_pud_html(html: str, source_url: str) -> list[RawProject]:
    soup = BeautifulSoup(html, "html.parser")
    items: list[RawProject] = []

    for card in soup.select("div.articolul"):
        date_el = card.select_one(".categ-data")
        published_date = _clean_space(date_el.get_text(" ")) if date_el else ""

        post_el = card.select_one(".single_post")
        address = ""
        description = ""
        if post_el:
            paragraphs = [_clean_space(p.get_text(" ")) for p in post_el.find_all("p")]
            paragraphs = [p for p in paragraphs if p]
            # The address is typically the leading text node before <p>.
            direct_texts = [
                _clean_space(str(node))
                for node in post_el.contents
                if isinstance(node, str) and _clean_space(str(node))
            ]
            if direct_texts:
                address = direct_texts[0]
                description = " ".join(paragraphs)
            elif paragraphs:
                address = paragraphs[0]
                description = " ".join(paragraphs[1:])

        documents: list[DocumentLink] = []
        for anchor in card.select(".doc-consultare a.dcons"):
            href = (anchor.get("href") or "").strip()
            if not href:
                continue
            label = _clean_space(anchor.get_text(" ")) or "Document PDF"
            documents.append(DocumentLink(label=label, url=urljoin(source_url, href)))

        if not address and not description and not documents:
            continue

        title = address or description[:120]
        key_seed = documents[0].url if documents else f"{published_date}|{address}|{description}"
        item_key = make_stable_key("sector1_pud", key_seed)
        raw_text = _clean_space(f"Data: {published_date}. Adresa: {address}. Obiect: {description}")

        items.append(
            RawProject(
                source_id="sector1_pud",
                source_name="Primaria Sector 1 - Consultare publica PUD",
                sector="Sector 1",
                item_key=item_key,
                title=title,
                address=address,
                description=description,
                project_type="PUD",
                published_date=published_date,
                deadline_date="",
                source_url=source_url,
                documents=documents,
                raw_text=raw_text,
            )
        )

    return items


def _format_rss_date(pub_date: str) -> str:
    if not pub_date:
        return ""
    try:
        dt = parsedate_to_datetime(pub_date)
        return dt.strftime("%d.%m.%Y")
    except (TypeError, ValueError):
        return pub_date[:16]


def parse_sector1_pud_rss(xml_text: str, source_url: str) -> list[RawProject]:
    root = ET.fromstring(xml_text)
    items: list[RawProject] = []

    for node in root.findall(".//item"):
        address = _clean_space(node.findtext("title") or "")
        link = _clean_space(node.findtext("link") or source_url)
        guid = _clean_space(node.findtext("guid") or link)
        pub_date = _format_rss_date(_clean_space(node.findtext("pubDate") or ""))
        raw_desc = node.findtext("description") or ""
        description = _clean_space(BeautifulSoup(raw_desc, "html.parser").get_text(" "))

        if not address and not description:
            continue

        item_key = make_stable_key("sector1_pud", guid or link)
        raw_text = _clean_space(f"Data: {pub_date}. Adresa: {address}. Obiect: {description}")

        items.append(
            RawProject(
                source_id="sector1_pud",
                source_name="Primaria Sector 1 - Consultare publica PUD",
                sector="Sector 1",
                item_key=item_key,
                title=address or description[:120],
                address=address,
                description=description,
                project_type="PUD",
                published_date=pub_date,
                deadline_date="",
                source_url=link,
                documents=[DocumentLink(label="Pagina proiect & documente PDF", url=link)],
                raw_text=raw_text,
            )
        )

    return items


def fetch_sector1_pud(session: requests.Session, timeout: int) -> list[RawProject]:
    html_url = "https://primariasector1.ro/sectiunea/documentatii-pud/consultarea-populatiei/"
    rss_url = f"{html_url}feed/"
    resp = session.get(html_url, timeout=timeout)
    if resp.status_code == 200:
        return parse_sector1_pud_html(resp.text, html_url)
    if resp.status_code == 403:
        logger.warning("Sector 1 HTML returned 403; trying official RSS feed fallback")
        rss_resp = session.get(
            rss_url,
            headers={"Accept": "application/rss+xml,application/xml;q=0.9,*/*;q=0.8"},
            timeout=timeout,
        )
        rss_resp.raise_for_status()
        return parse_sector1_pud_rss(rss_resp.text, html_url)
    resp.raise_for_status()
    return []


def _format_iso_date(iso_str: str) -> str:
    if not iso_str:
        return ""
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        return dt.strftime("%d.%m.%Y")
    except ValueError:
        return iso_str[:10]


def parse_sector2_hfs_json(
    payload: dict,
    *,
    source_id: str,
    source_name: str,
    project_type: str,
    folder_uri: str,
    max_items: int = 60,
) -> list[RawProject]:
    entries = payload.get("list", [])
    # Skip directories (entries ending in "/") and sort newest first.
    files = [e for e in entries if isinstance(e, dict) and e.get("n") and not str(e["n"]).endswith("/")]
    files.sort(key=lambda e: str(e.get("m") or e.get("c") or ""), reverse=True)

    base_download = f"https://public.ps2.ro{quote(folder_uri, safe='/')}"
    items: list[RawProject] = []

    for entry in files[:max_items]:
        filename = str(entry["n"]).strip()
        modified = str(entry.get("m") or entry.get("c") or "")
        pub_date = _format_iso_date(modified)
        clean_title = re.sub(r"\.(pdf|jpe?g|png|xlsx?|docx?|zip)$", "", filename, flags=re.IGNORECASE)
        clean_title = _clean_space(clean_title)

        file_url = f"{base_download}{quote(filename)}"
        item_key = make_stable_key(source_id, filename, modified[:10])

        address = clean_title if project_type == "PUD" else ""
        description = (
            f"Documentatie PUD supusa avizarii: {clean_title}"
            if project_type == "PUD"
            else f"Lista certificate de urbanism / autorizatii de construire: {clean_title}"
        )

        items.append(
            RawProject(
                source_id=source_id,
                source_name=source_name,
                sector="Sector 2",
                item_key=item_key,
                title=clean_title,
                address=address,
                description=description,
                project_type=project_type,
                published_date=pub_date,
                deadline_date="",
                source_url=base_download,
                documents=[DocumentLink(label=filename, url=file_url)],
                raw_text=f"Sector 2 {project_type}. Fisier: {filename}. Modificat: {pub_date}.",
            )
        )

    return items


def _fetch_sector2_hfs(
    session: requests.Session,
    timeout: int,
    *,
    source_id: str,
    source_name: str,
    project_type: str,
    folder_uri: str,
    max_items: int,
) -> list[RawProject]:
    api_url = f"https://public.ps2.ro/~/api/get_file_list?uri={quote(folder_uri, safe='/')}"
    # public.ps2.ro serves an incomplete TLS intermediate chain on its HFS server.
    # Disable certificate verification strictly for this read-only public file listing.
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    resp = session.get(
        api_url,
        headers={"X-HFS-ANTI-CSRF": "1"},
        timeout=timeout,
        verify=False,  # noqa: S501
    )
    resp.raise_for_status()
    return parse_sector2_hfs_json(
        resp.json(),
        source_id=source_id,
        source_name=source_name,
        project_type=project_type,
        folder_uri=folder_uri,
        max_items=max_items,
    )


def fetch_sector2_pud(session: requests.Session, timeout: int) -> list[RawProject]:
    return _fetch_sector2_hfs(
        session,
        timeout,
        source_id="sector2_pud",
        source_name="Primaria Sector 2 - Documentatii PUD supuse avizarii",
        project_type="PUD",
        folder_uri="/Urbanism/Documentatii PUD supuse avizarii/",
        max_items=60,
    )


def fetch_sector2_cu_ac(session: requests.Session, timeout: int) -> list[RawProject]:
    year = datetime.now(timezone.utc).year
    return _fetch_sector2_hfs(
        session,
        timeout,
        source_id="sector2_cu_ac",
        source_name=f"Primaria Sector 2 - Liste CU si AC ({year})",
        project_type="Autorizatie",
        folder_uri=f"/Urbanism/Liste CU si AC anonimizate/{year}/",
        max_items=30,
    )


def parse_sector3_buttons_html(
    html: str,
    *,
    source_id: str,
    source_name: str,
    project_type: str,
    source_url: str,
    max_items: int = 30,
) -> list[RawProject]:
    soup = BeautifulSoup(html, "html.parser")
    items: list[RawProject] = []

    for button in soup.select("div.buton")[:max_items]:
        anchor = button.find("a", href=True)
        if not anchor:
            continue
        href = urljoin(source_url, anchor["href"].strip())
        title = _clean_space(anchor.get_text(" "))
        if not title:
            continue

        date_match = re.search(r"(\d{2}\.\d{2}\.\d{4})", title)
        pub_date = date_match.group(1) if date_match else ""

        item_key = make_stable_key(source_id, href)
        items.append(
            RawProject(
                source_id=source_id,
                source_name=source_name,
                sector="Sector 3",
                item_key=item_key,
                title=title,
                address="",
                description=title,
                project_type=project_type,
                published_date=pub_date,
                deadline_date="",
                source_url=source_url,
                documents=[DocumentLink(label="Document PDF", url=href)],
                raw_text=f"Sector 3 {project_type}. {title}",
            )
        )

    return items


def fetch_sector3_pud(session: requests.Session, timeout: int) -> list[RawProject]:
    url = "https://www.primarie3.ro/index.php/primaria/urbanism_detaliu/99"
    resp = session.get(url, timeout=timeout)
    resp.raise_for_status()
    return parse_sector3_buttons_html(
        resp.text,
        source_id="sector3_pud",
        source_name="Primaria Sector 3 - Consultare publica PUD",
        project_type="PUD",
        source_url=url,
        max_items=40,
    )


def fetch_sector3_ac(session: requests.Session, timeout: int) -> list[RawProject]:
    url = "https://www.primarie3.ro/index.php/primaria/autorizatii_constructii"
    resp = session.get(url, timeout=timeout)
    resp.raise_for_status()
    return parse_sector3_buttons_html(
        resp.text,
        source_id="sector3_ac",
        source_name="Primaria Sector 3 - Autorizatii de construire",
        project_type="Autorizatie",
        source_url=url,
        max_items=20,
    )


def parse_sector4_pud_html(html: str, source_url: str) -> list[RawProject]:
    soup = BeautifulSoup(html, "html.parser")
    items: list[RawProject] = []

    for row in soup.select("table tr"):
        cells = row.find_all("td")
        if len(cells) < 5:
            continue

        reg_no = _clean_space(cells[0].get_text(" "))
        period = _clean_space(cells[1].get_text(" "))
        address = _clean_space(cells[2].get_text(" "))
        description = _clean_space(cells[3].get_text(" "))

        if not address or "NR. DE" in reg_no.upper() or "ADRES" in address.upper():
            continue

        dates = re.findall(r"\d{2}\.\d{2}\.\d{4}", period)
        published_date = dates[0] if len(dates) >= 1 else period
        deadline_date = dates[1] if len(dates) >= 2 else ""

        documents: list[DocumentLink] = []
        for anchor in cells[4].find_all("a", href=True):
            href = urljoin(source_url, anchor["href"].strip())
            label = _clean_space(anchor.get_text(" ")) or "Documentatie PDF"
            # Strip noisy internal Windows path prefixes like "SCANARI\Consultare 2026\".
            if "\\" in label:
                label = label.rsplit("\\", 1)[-1].strip()
            documents.append(DocumentLink(label=label, url=href))

        item_key = make_stable_key("sector4_pud", reg_no or address, documents[0].url if documents else description)
        raw_text = _clean_space(
            f"Sector 4 PUD. Nr. inreg: {reg_no}. Perioada: {period}. Adresa: {address}. Obiect: {description}"
        )

        items.append(
            RawProject(
                source_id="sector4_pud",
                source_name="Primaria Sector 4 - Consultare publica urbanism",
                sector="Sector 4",
                item_key=item_key,
                title=address,
                address=address,
                description=description,
                project_type="PUD",
                published_date=published_date,
                deadline_date=deadline_date,
                source_url=source_url,
                documents=documents,
                registration_no=reg_no,
                raw_text=raw_text,
            )
        )

    # Sector 4 appends new entries at the bottom of the table; reverse so newest come first.
    items.reverse()
    return items


def fetch_sector4_pud(session: requests.Session, timeout: int) -> list[RawProject]:
    url = (
        "https://ps4.ro/urbanism/"
        "documentatii-de-urbanism-aflate-in-procedura-de-informare-si-consultare-a-publicului/"
    )
    resp = session.get(url, timeout=timeout)
    resp.raise_for_status()
    return parse_sector4_pud_html(resp.text, url)


def is_pmb_urbanism_title(title: str) -> bool:
    normalized = strip_diacritics(title).lower()
    return any(keyword in normalized for keyword in PMB_URBANISM_KEYWORDS)


def parse_pmb_cgmb_html(html: str, source_url: str) -> list[RawProject]:
    soup = BeautifulSoup(html, "html.parser")
    items: list[RawProject] = []

    for row in soup.select("table tr"):
        cells = row.find_all("td")
        if len(cells) < 4:
            continue

        project_id = _clean_space(cells[0].get_text(" "))
        published_date = _clean_space(cells[1].get_text(" "))
        title_cell = cells[2]
        deadline_date = _clean_space(cells[3].get_text(" "))

        title = _clean_space(title_cell.get_text(" "))
        if not title or not is_pmb_urbanism_title(title):
            continue

        anchor = title_cell.find("a", href=True)
        detail_url = urljoin(source_url, anchor["href"].strip()) if anchor else source_url

        norm_title = strip_diacritics(title).lower()
        if "puz" in norm_title:
            project_type = "PUZ"
        elif "pud" in norm_title:
            project_type = "PUD"
        else:
            project_type = "Hotarare CGMB"

        item_key = make_stable_key("pmb_cgmb", project_id or detail_url)
        raw_text = _clean_space(
            f"PMB CGMB #{project_id}. Publicat: {published_date}. Termen: {deadline_date}. Titlu: {title}"
        )

        items.append(
            RawProject(
                source_id="pmb_cgmb",
                source_name="PMB (CGMB) - Proiecte dezbatere publica",
                sector="PMB",
                item_key=item_key,
                title=title,
                address="",
                description=title,
                project_type=project_type,
                published_date=published_date,
                deadline_date=deadline_date,
                source_url=detail_url,
                documents=[DocumentLink(label=f"Detalii proiect CGMB #{project_id}", url=detail_url)],
                registration_no=project_id,
                raw_text=raw_text,
            )
        )

    return items


def fetch_pmb_cgmb(session: requests.Session, timeout: int) -> list[RawProject]:
    url = "https://www3.pmb.ro/institutii/cgmb/dezb_publica/proiecte"
    resp = session.get(url, timeout=timeout)
    resp.raise_for_status()
    return parse_pmb_cgmb_html(resp.text, url)


SOURCES: list[SourceDefinition] = [
    SourceDefinition(
        source_id="sector1_pud",
        source_name="Primaria Sector 1 - Consultare publica PUD",
        sector="Sector 1",
        url="https://primariasector1.ro/sectiunea/documentatii-pud/consultarea-populatiei/",
        fetcher=fetch_sector1_pud,
    ),
    SourceDefinition(
        source_id="sector2_pud",
        source_name="Primaria Sector 2 - Documentatii PUD supuse avizarii",
        sector="Sector 2",
        url="https://public.ps2.ro/Urbanism/Documentatii%20PUD%20supuse%20avizarii/",
        fetcher=fetch_sector2_pud,
    ),
    SourceDefinition(
        source_id="sector2_cu_ac",
        source_name="Primaria Sector 2 - Liste CU si AC",
        sector="Sector 2",
        url="https://public.ps2.ro/Urbanism/Liste%20CU%20si%20AC%20anonimizate/",
        fetcher=fetch_sector2_cu_ac,
    ),
    SourceDefinition(
        source_id="sector3_pud",
        source_name="Primaria Sector 3 - Consultare publica PUD",
        sector="Sector 3",
        url="https://www.primarie3.ro/index.php/primaria/urbanism_detaliu/99",
        fetcher=fetch_sector3_pud,
    ),
    SourceDefinition(
        source_id="sector3_ac",
        source_name="Primaria Sector 3 - Autorizatii de construire",
        sector="Sector 3",
        url="https://www.primarie3.ro/index.php/primaria/autorizatii_constructii",
        fetcher=fetch_sector3_ac,
    ),
    SourceDefinition(
        source_id="sector4_pud",
        source_name="Primaria Sector 4 - Consultare publica urbanism",
        sector="Sector 4",
        url="https://ps4.ro/urbanism/documentatii-de-urbanism-aflate-in-procedura-de-informare-si-consultare-a-publicului/",
        fetcher=fetch_sector4_pud,
    ),
    SourceDefinition(
        source_id="pmb_cgmb",
        source_name="PMB (CGMB) - Proiecte dezbatere publica",
        sector="PMB",
        url="https://www3.pmb.ro/institutii/cgmb/dezb_publica/proiecte",
        fetcher=fetch_pmb_cgmb,
    ),
]


def collect_sources(
    source_ids: list[str] | None = None,
    timeout: int = 20,
) -> tuple[dict[str, list[RawProject]], dict[str, str]]:
    """Fetch all selected sources with per-source error isolation."""
    selected = (
        [s for s in SOURCES if s.source_id in set(source_ids)]
        if source_ids
        else list(SOURCES)
    )
    session = _create_session()
    results: dict[str, list[RawProject]] = {}
    errors: dict[str, str] = {}

    for source in selected:
        try:
            items = source.fetcher(session, timeout)
            results[source.source_id] = items
            logger.info("Collected %d items from %s", len(items), source.source_id)
        except Exception as exc:
            logger.exception("Failed collecting source %s", source.source_id)
            errors[source.source_id] = str(exc)

    return results, errors


def probe_sources(timeout: int = 8) -> dict[str, dict[str, Any]]:
    """Diagnostic probe for connectivity and WAF/geo-block responses from AWS Lambda."""
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    session = _create_session()
    targets: list[tuple[str, str, dict[str, str], bool]] = [
        (
            "sector1_html",
            "https://primariasector1.ro/sectiunea/documentatii-pud/consultarea-populatiei/",
            {},
            True,
        ),
        (
            "sector1_rss",
            "https://primariasector1.ro/sectiunea/documentatii-pud/consultarea-populatiei/feed/",
            {"Accept": "application/rss+xml,application/xml;q=0.9,*/*;q=0.8"},
            True,
        ),
        (
            "sector1_wp_json",
            "https://primariasector1.ro/wp-json/wp/v2/posts?per_page=1",
            {"Accept": "application/json"},
            True,
        ),
        (
            "sector2_main_site",
            "https://ps2.ro/directia-urbanism-cadastru-si-gestionare-teritoriu",
            {},
            True,
        ),
        (
            "sector2_public_https",
            "https://public.ps2.ro/~/api/get_file_list?uri=/Urbanism/Documentatii%20PUD%20supuse%20avizarii/",
            {"X-HFS-ANTI-CSRF": "1"},
            False,
        ),
        (
            "sector2_public_http",
            "http://public.ps2.ro/",
            {},
            False,
        ),
    ]

    report: dict[str, dict[str, Any]] = {}
    for name, url, extra_headers, verify_ssl in targets:
        started = time.monotonic()
        try:
            resp = session.get(
                url,
                headers=extra_headers or None,
                timeout=timeout,
                verify=verify_ssl,
            )
            elapsed_ms = int((time.monotonic() - started) * 1000)
            report[name] = {
                "status_code": resp.status_code,
                "elapsed_ms": elapsed_ms,
                "server": resp.headers.get("Server", ""),
                "cf_mitigated": resp.headers.get("cf-mitigated", ""),
                "cf_ray": resp.headers.get("CF-RAY", ""),
                "content_type": resp.headers.get("Content-Type", ""),
                "body_snippet": _clean_space(resp.text[:240]),
            }
        except Exception as exc:
            elapsed_ms = int((time.monotonic() - started) * 1000)
            report[name] = {
                "error": f"{type(exc).__name__}: {exc}",
                "elapsed_ms": elapsed_ms,
            }

    return report
