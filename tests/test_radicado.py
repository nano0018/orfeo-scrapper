from pathlib import Path

from orfeo_scraper.bandeja import RadicadoRow
from orfeo_scraper.radicado import candidate_urls, parse_anexos_pdf_links

BASE = "https://example.test/orfeo/"
RAD = "20269990000011"
HTML = (Path(__file__).parent / "fixtures" / "anexos.html").read_text(encoding="utf-8")
DL = f"{BASE}radicacion/downloadAnexo.php?idDocument={RAD}&typeDocument=radicado"
FALLBACK = BASE + "bodega//2026/999/20269990000011.pdf"


def test_parse_anexos_pdf_links():
    assert parse_anexos_pdf_links(HTML, RAD) == [
        "./bodega//2026/999/20269990000011.pdf",
        "./radicacion/downloadAnexo.php?idDocument=20269990000011&typeDocument=radicado",
    ]


def test_candidate_urls_dedup():
    # (a) == enlace de anexos == fallback; solo debe quedar una vez
    row = RadicadoRow(RAD, None, "/2026/999/20269990000011.pdf")
    assert candidate_urls(BASE, row, HTML) == [FALLBACK, DL]


def test_candidate_urls_order():
    row = RadicadoRow(RAD, None, "/2026/999/otro.pdf")
    assert candidate_urls(BASE, row, HTML) == [BASE + "bodega//2026/999/otro.pdf", FALLBACK, DL]


def test_candidate_urls_empty_link():
    row = RadicadoRow(RAD, None, "")
    assert candidate_urls(BASE, row) == [DL, FALLBACK]
