from __future__ import annotations

import calendar
import re
from datetime import date, datetime
from pathlib import Path


def output_dir(root: Path, anio: int, mes: int) -> Path:
    return root / f"{anio:04d}-{mes:02d}-R"


def parse_radicado(rad: str) -> dict:
    rad = rad.strip()
    if not re.fullmatch(r"\d{14}", rad):
        raise ValueError(f"Radicado inválido (se esperan 14 dígitos): {rad!r}")
    return {"anio": rad[0:4], "dependencia": rad[4:7], "tipo": rad[-1]}


def fallback_pdf_url(base_url: str, rad: str) -> str:
    info = parse_radicado(rad)
    if not base_url.endswith("/"):
        base_url += "/"
    return f"{base_url}bodega//{info['anio']}/{info['dependencia']}/{rad.strip()}.pdf"


_TAG_RE = re.compile(r"<[^>]*>")
_FECHA_RES = (
    (re.compile(r"\d{4}-\d{2}-\d{2}"), "%Y-%m-%d"),
    (re.compile(r"\d{2}/\d{2}/\d{4}"), "%d/%m/%Y"),
    (re.compile(r"\d{2}-\d{2}-\d{4}"), "%d-%m-%Y"),
)


def strip_tags(html: str) -> str:
    """Quita etiquetas HTML y normaliza espacios."""
    return " ".join(_TAG_RE.sub(" ", html or "").split())


def parse_fecha(texto: str) -> date | None:
    """Extrae la primera fecha de un texto o HTML (ej. '2026-11-25 14:32 PM')."""
    plano = strip_tags(texto)
    for regex, fmt in _FECHA_RES:
        m = regex.search(plano)
        if m:
            try:
                return datetime.strptime(m.group(0), fmt).date()
            except ValueError:
                continue
    return None


def month_bounds(anio: int, mes: int) -> tuple[date, date]:
    """Primer y último día del mes."""
    last = calendar.monthrange(anio, mes)[1]
    return date(anio, mes, 1), date(anio, mes, last)


def in_month(d: date, anio: int, mes: int) -> bool:
    return d.year == anio and d.month == mes


def is_pdf_bytes(data: bytes) -> bool:
    return data.startswith(b"%PDF")
