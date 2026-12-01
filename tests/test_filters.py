from datetime import date
from pathlib import Path

import pytest

from orfeo_scraper.filters import (
    fallback_pdf_url,
    in_month,
    is_pdf_bytes,
    output_dir,
    parse_fecha,
    month_bounds,
    parse_radicado,
    strip_tags,
)

BASE = "https://orfeo.example.gov.co/orfeo/"


def test_output_dir():
    assert output_dir(Path("C:/ORF_TMP"), 2026, 3) == Path("C:/ORF_TMP") / "2026-03-R"


def test_parse_radicado():
    assert parse_radicado("20263000026361") == {"anio": "2026", "dependencia": "300", "tipo": "1"}


@pytest.mark.parametrize("bad", ["", "123", "2026300002636a", "202630000263611"])
def test_parse_radicado_invalid(bad):
    with pytest.raises(ValueError):
        parse_radicado(bad)


def test_fallback_pdf_url():
    assert fallback_pdf_url(BASE, "20263000026361") == (
        "https://orfeo.example.gov.co/orfeo/bodega//2026/300/20263000026361.pdf"
    )


def test_fallback_pdf_url_adds_slash():
    assert fallback_pdf_url(BASE.rstrip("/"), "20263000026361").startswith(BASE + "bodega//")


@pytest.mark.parametrize(
    "texto",
    ["2026-03-15", "2026-03-15 10:22:01", "15/03/2026", "15-03-2026", "  15/03/2026  "],
)
def test_parse_fecha_ok(texto):
    assert parse_fecha(texto) == date(2026, 3, 15)


@pytest.mark.parametrize("texto", ["", "hola", "2026-13-45", "15/03"])
def test_parse_fecha_none(texto):
    assert parse_fecha(texto) is None


def test_in_month():
    assert in_month(date(2026, 3, 31), 2026, 3)
    assert not in_month(date(2026, 4, 1), 2026, 3)
    assert not in_month(date(2025, 3, 15), 2026, 3)


def test_is_pdf_bytes():
    assert is_pdf_bytes(b"%PDF-1.7 ...")
    assert not is_pdf_bytes(b"<html>")
    assert not is_pdf_bytes(b"")


def test_parse_fecha_con_hora_pm():
    assert parse_fecha("2026-11-25 14:32 PM") == date(2026, 11, 25)


def test_parse_fecha_html():
    html = (
        "\n <a href='../verradicado.php?verrad=20269990000011&carpeta=1' class='fecha-link'>"
        "<span class='texto'>2026-11-25 14:32 PM</span></a>\n"
    )
    assert parse_fecha(html) == date(2026, 11, 25)
    assert strip_tags(html).endswith("2026-11-25 14:32 PM")


def test_month_bounds():
    assert month_bounds(2024, 2) == (date(2024, 2, 1), date(2024, 2, 29))
    assert month_bounds(2026, 2) == (date(2026, 2, 1), date(2026, 2, 28))
    assert month_bounds(2026, 12) == (date(2026, 12, 1), date(2026, 12, 31))
