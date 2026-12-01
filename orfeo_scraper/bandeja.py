from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import date
from typing import Any

from orfeo_scraper.auth import SessionExpired
from orfeo_scraper.filters import month_bounds, parse_fecha

log = logging.getLogger(__name__)

_COLUMNS = (
    "",
    "numero_radicado",
    "fechaRadicado",
    "asuntoRadicado",
    "remitenteRadicado",
    "estadoRadicado",
    "enviadoPor",
)
_RAD_RE = re.compile(r"\d{14}")


@dataclass(frozen=True)
class RadicadoRow:
    radicado: str
    fecha: date | None
    link_imagen: str


def build_query(start: int, length: int, draw: int) -> dict[str, str]:
    q: dict[str, str] = {"draw": str(draw)}
    for i, data in enumerate(_COLUMNS):
        flag = "false" if i == 0 else "true"
        q[f"columns[{i}][data]"] = data
        q[f"columns[{i}][name]"] = ""
        q[f"columns[{i}][searchable]"] = flag
        q[f"columns[{i}][orderable]"] = flag
        q[f"columns[{i}][search][value]"] = ""
        q[f"columns[{i}][search][regex]"] = "false"
    q.update(
        {
            "order[0][column]": "2",
            "order[0][dir]": "desc",
            "start": str(start),
            "length": str(length),
            "search[value]": "",
            "search[regex]": "false",
            "carpeta": "1",
            "tipo_carpt": "0",
            "idTpd": "",
            "idtipoRadicado": "",
        }
    )
    return q


def parse_response(payload: dict[str, Any]) -> tuple[list[RadicadoRow], int]:
    data = payload.get("data") or []
    rows: list[RadicadoRow] = []
    for item in data:
        rad = str(item.get("numAlfresco") or "").strip()
        if not _RAD_RE.fullmatch(rad):
            log.warning("Fila omitida: numAlfresco inválido %r", rad)
            continue
        rows.append(
            RadicadoRow(
                radicado=rad,
                fecha=parse_fecha(str(item.get("fechaRadicado") or "")),
                link_imagen=str(item.get("linkImagen") or "").strip(),
            )
        )
    try:
        total = int(payload.get("recordsFiltered", payload.get("recordsTotal", 0)))
    except (TypeError, ValueError):
        total = 0
    return rows, total


def _fetch_page(request: Any, base_url: str, start: int, length: int, draw: int) -> dict[str, Any]:
    resp = request.get(
        f"{base_url}bandejas/index.php",
        params=build_query(start, length, draw),
        headers={
            "X-Requested-With": "XMLHttpRequest",
            "Referer": f"{base_url}bandejas/index.php?carpeta=1&tipo_carpt=0",
        },
    )
    if not resp.ok:
        raise RuntimeError(f"Bandeja respondió HTTP {resp.status}")
    try:
        payload = resp.json()
    except Exception as exc:  # noqa: BLE001 - respuesta no JSON = login HTML
        raise SessionExpired("La bandeja no devolvió JSON (¿sesión expirada?)") from exc
    if not isinstance(payload, dict):
        raise SessionExpired("Respuesta de bandeja inesperada")
    return payload


def iter_radicados_mes(
    request: Any, base_url: str, anio: int, mes: int, page_size: int = 100
) -> list[RadicadoRow]:
    first, last = month_bounds(anio, mes)
    result: list[RadicadoRow] = []
    start = 0
    draw = 1
    while True:
        rows, total = parse_response(_fetch_page(request, base_url, start, page_size, draw))
        if not rows:
            break
        passed_month = False
        for row in rows:
            if row.fecha is None:
                log.warning("Radicado %s sin fecha; se incluye", row.radicado)
                result.append(row)
            elif row.fecha < first:
                passed_month = True
            elif row.fecha <= last:
                result.append(row)
        if passed_month:
            break
        start += page_size
        draw += 1
        if start >= total:
            break
    return result
