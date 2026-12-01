from __future__ import annotations

import csv
import logging
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Iterable

from orfeo_scraper.auth import SessionExpired
from orfeo_scraper.bandeja import RadicadoRow
from orfeo_scraper.filters import is_pdf_bytes
from orfeo_scraper.radicado import candidate_urls, fetch_anexos_html, verradicado_url

log = logging.getLogger(__name__)

ESTADOS = ("descargado", "existente", "no_encontrado", "error")


@dataclass(frozen=True)
class DownloadResult:
    radicado: str
    fecha: date | None
    url: str
    estado: str
    detalle: str = ""


def looks_like_login(body: bytes) -> bool:
    """Detecta el formulario de login (input de password name="drd").

    No se usa "login.php" como señal: cualquier página de Orfeo puede enlazarlo
    (p. ej. el botón de salir) y provocaría abortos falsos por sesión expirada.
    """
    text = body[:200_000].decode("utf-8", errors="ignore").lower()
    return 'name="drd"' in text or "name='drd'" in text or "name=drd" in text


def _is_existing_pdf(path: Path) -> bool:
    try:
        with path.open("rb") as fh:
            return is_pdf_bytes(fh.read(4))
    except OSError:
        return False


def _try_url(request: Any, url: str, referer: str, target: Path) -> tuple[bool, str]:
    """Descarga url a target. Devuelve (ok, detalle). Lanza SessionExpired."""
    try:
        resp = request.get(url, headers={"Referer": referer})
        status = resp.status
        body = resp.body()
    except Exception as exc:  # noqa: BLE001
        return False, f"{type(exc).__name__}: {exc}"
    if status == 200 and is_pdf_bytes(body):
        part = target.with_name(target.name + ".part")
        part.write_bytes(body)
        part.replace(target)
        return True, ""
    if looks_like_login(body):
        raise SessionExpired(f"Respuesta de login al pedir {url}")
    return False, f"HTTP {status} sin PDF"


def download_radicado(
    request: Any,
    base_url: str,
    row: RadicadoRow,
    dest_dir: Path,
    fetch_anexos: bool = True,
) -> DownloadResult:
    target = dest_dir / f"{row.radicado}.pdf"
    if target.exists() and _is_existing_pdf(target):
        return DownloadResult(row.radicado, row.fecha, "", "existente")

    referer = verradicado_url(base_url, row.radicado)
    tried: list[str] = []
    last = "sin candidatos"

    def attempt(url: str) -> DownloadResult | None:
        nonlocal last
        tried.append(url)
        ok, detalle = _try_url(request, url, referer, target)
        if ok:
            return DownloadResult(row.radicado, row.fecha, url, "descargado")
        last = f"{url}: {detalle}"
        return None

    if row.link_imagen:
        res = attempt(candidate_urls(base_url, row)[0])
        if res:
            return res

    anexos_html: str | None = None
    if fetch_anexos:
        try:
            anexos_html = fetch_anexos_html(request, base_url, row.radicado)
            if looks_like_login(anexos_html.encode("utf-8", errors="ignore")):
                raise SessionExpired("lista_anexos devolvió la página de login")
        except SessionExpired:
            raise
        except Exception as exc:  # noqa: BLE001
            log.warning("Anexos de %s no disponibles: %s", row.radicado, exc)
            anexos_html = None

    for url in candidate_urls(base_url, row, anexos_html):
        if url in tried:
            continue
        res = attempt(url)
        if res:
            return res
    return DownloadResult(row.radicado, row.fecha, "", "no_encontrado", last)


def write_summary(results: Iterable[DownloadResult], dest_dir: Path) -> Path:
    path = dest_dir / "resumen.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["radicado", "fecha", "estado", "url", "detalle"])
        for r in results:
            w.writerow([r.radicado, r.fecha.isoformat() if r.fecha else "", r.estado, r.url, r.detalle])
    return path
