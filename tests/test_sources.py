"""Unit tests for Bucharest urbanism source parsers."""

from __future__ import annotations

from collector.sources import (
    extract_height_regime_hint,
    is_pmb_urbanism_title,
    parse_pmb_cgmb_html,
    parse_sector1_pud_html,
    parse_sector1_pud_rss,
    parse_sector2_hfs_json,
    parse_sector3_buttons_html,
    parse_sector4_pud_html,
)


def test_parse_sector1_pud_html() -> None:
    html = """
    <div class="articolul">
      <div class="articol-info">
        <div class="categ-data">05.11.2026</div>
        <div class=" single_post">
          Sos. Odai nr. 373-377
          <p>Construire hala P - service camioane</p>
        </div>
        <div class="doc-consultare">
          <div class="download-consultare">
            <a href="https://primariasector1.ro/wp-content/uploads/2026/11/Odai-1.pdf" class="dcons">
              <span>CONSULTAREA POPULATIEI - anunt</span>
            </a>
          </div>
        </div>
      </div>
    </div>
    """
    items = parse_sector1_pud_html(
        html, "https://primariasector1.ro/sectiunea/documentatii-pud/consultarea-populatiei/"
    )
    assert len(items) == 1
    assert items[0].sector == "Sector 1"
    assert items[0].published_date == "05.11.2026"
    assert items[0].address == "Sos. Odai nr. 373-377"
    assert "service camioane" in items[0].description
    assert len(items[0].documents) == 1
    assert items[0].documents[0].url.endswith("/Odai-1.pdf")


def test_parse_sector2_hfs_json_orders_newest_first_and_skips_dirs() -> None:
    payload = {
        "list": [
            {"n": "Arhiva/", "m": "2026-11-20T10:00:00Z"},
            {"n": "Old file.pdf", "m": "2025-01-10T08:00:00Z"},
            {"n": "Albisoarei nr. 8.pdf", "m": "2026-11-16T12:19:52Z"},
        ]
    }
    items = parse_sector2_hfs_json(
        payload,
        source_id="sector2_pud",
        source_name="Sector 2 PUD",
        project_type="PUD",
        folder_uri="/Urbanism/Documentatii PUD supuse avizarii/",
        max_items=10,
    )
    assert len(items) == 2
    assert items[0].title == "Albisoarei nr. 8"
    assert items[0].published_date == "16.11.2026"
    assert "Albisoarei%20nr.%208.pdf" in items[0].documents[0].url


def test_parse_sector3_buttons_html() -> None:
    html = """
    <div class="buton">
      <a href="/images/uploads/formulare/PUD_02_2026.pdf">
        PUD 02_2026 Str. Arcusului nr. 2A RH=Stehnic+P+2E-3Er 29.10.2026
      </a>
    </div>
    """
    items = parse_sector3_buttons_html(
        html,
        source_id="sector3_pud",
        source_name="Sector 3 PUD",
        project_type="PUD",
        source_url="https://www.primarie3.ro/index.php/primaria/urbanism_detaliu/99",
    )
    assert len(items) == 1
    assert items[0].published_date == "29.10.2026"
    assert items[0].documents[0].url == "https://www.primarie3.ro/images/uploads/formulare/PUD_02_2026.pdf"


def test_parse_sector4_pud_html_reverses_and_strips_windows_path() -> None:
    html = """
    <table>
      <tr><td colspan="5"><h3>DOCUMENTATII</h3></td></tr>
      <tr>
        <td>NR. DE INREG.</td><td>PERIOADA</td><td>ADRESA POSTALA</td><td>DESCRIERE</td><td>PDF</td>
      </tr>
      <tr>
        <td>100/01.01.2026</td>
        <td>02.11.2026 - 17.11.2026</td>
        <td>Drumul Dealu Bradului nr. 168</td>
        <td>Construire locuinte 2S+P+20E</td>
        <td><a href="https://ps4.ro/a.pdf">SCANARI\\Consultare 2026\\Bradului.pdf</a></td>
      </tr>
      <tr>
        <td>200/02.02.2026</td>
        <td>18.11.2026 - 03.12.2026</td>
        <td>Sos. Berceni nr. 40</td>
        <td>Construire imobil P+1E</td>
        <td><a href="https://ps4.ro/b.pdf">SCANARI\\Consultare 2026\\Berceni.pdf</a></td>
      </tr>
    </table>
    """
    items = parse_sector4_pud_html(html, "https://ps4.ro/urbanism/")
    assert len(items) == 2
    assert items[0].address == "Sos. Berceni nr. 40"
    assert items[0].published_date == "18.11.2026"
    assert items[0].deadline_date == "03.12.2026"
    assert items[0].documents[0].label == "Berceni.pdf"
    assert items[1].address == "Drumul Dealu Bradului nr. 168"


def test_parse_pmb_cgmb_filters_urbanism_only() -> None:
    html = """
    <table>
      <tr><th>Nr.</th><th>Data</th><th>Titlu</th><th>Termen</th></tr>
      <tr>
        <td>1746</td><td>2026-11-03</td>
        <td><a href="/proiecte/1746">Proiect privind taxa turistica 2027</a></td>
        <td>2026-11-18</td>
      </tr>
      <tr>
        <td>1744</td><td>2026-10-22</td>
        <td><a href="/proiecte/1744">Proiect privind aprobarea PUZ Calea Victoriei</a></td>
        <td>2026-11-02</td>
      </tr>
      <tr>
        <td>1731</td><td>2026-06-02</td>
        <td><a href="/proiecte/1731">Proiect privind avizarea Regulamentului serviciului de salubrizare</a></td>
        <td>2026-06-15</td>
      </tr>
    </table>
    """
    items = parse_pmb_cgmb_html(html, "https://www3.pmb.ro/institutii/cgmb/dezb_publica/proiecte")
    assert len(items) == 1
    assert items[0].registration_no == "1744"
    assert items[0].project_type == "PUZ"
    assert items[0].source_url == "https://www3.pmb.ro/proiecte/1744"
    assert not is_pmb_urbanism_title("Proiect privind avizarea serviciului de salubrizare")


def test_extract_height_regime_hint() -> None:
    assert extract_height_regime_hint("Imobil 2S+P+20E locuinte") == "2S+P+20E"
    assert extract_height_regime_hint("Locuinta individuala Sp+P+1E") == "Sp+P+1E"
    assert extract_height_regime_hint("Imobil S+P+2E+M") == "S+P+2E+M"
    assert extract_height_regime_hint("RH =Stehnic+P+2E-3Er 29.10.2026") == "Stehnic+P+2E-3Er"


def test_parse_sector1_pud_rss() -> None:
    xml_text = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel>
      <item>
        <title>Sos. Odai nr. 373-377</title>
        <link>https://primariasector1.ro/sos-odai-nr-373-377/</link>
        <pubDate>Thu, 05 Nov 2026 14:06:00 +0000</pubDate>
        <guid isPermaLink="false">https://primariasector1.ro/?p=37575</guid>
        <description>Construire hala P - service camioane</description>
      </item>
    </channel></rss>
    """
    items = parse_sector1_pud_rss(
        xml_text, "https://primariasector1.ro/sectiunea/documentatii-pud/consultarea-populatiei/"
    )
    assert len(items) == 1
    assert items[0].address == "Sos. Odai nr. 373-377"
    assert items[0].published_date == "05.11.2026"
    assert "service camioane" in items[0].description
    assert items[0].source_url == "https://primariasector1.ro/sos-odai-nr-373-377/"
