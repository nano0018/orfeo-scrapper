"""Orquestación reutilizable (CLI y servidor MCP). Ninguna función imprime."""
from __future__ import annotations

import logging
import time
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterator

from playwright.sync_api import sync_playwright

from orfeo_scraper.auth import LoginError, SessionExpired, is_logged_in, login
from orfeo_scraper.bandeja import RadicadoRow, iter_radicados_mes
from orfeo_scraper.config import Settings
from orfeo_scraper.download import ESTADOS, DownloadResult, download_radicado, write_summary
from orfeo_scraper.filters import output_dir

log = logging.getLogger(__name__)

ProgressCallback = Callable[[int, int, DownloadResult], None]


@dataclass(frozen=True)
class MonthReport:
    anio: int
    mes: int
    carpeta: Path
    resultados: list[DownloadResult]
    abortado: bool

    @property
    def conteo(self) -> dict[str, int]:
        counts = Counter(r.estado for r in self.resultados)
        return {estado: counts.get(estado, 0) for estado in ESTADOS}


@contextmanager
def _session(settings: Settings, headed: bool) -> Iterator[Any]:
    """Abre navegador, inicia sesión y entrega la página. Lanza LoginError si falla."""
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=not headed)
        try:
            page = browser.new_page()
            login(page, settings)
            if not is_logged_in(page, settings):
                raise LoginError("No se pudo verificar la sesión tras el login")
            yield page
        finally:
            browser.close()


def check_login(settings: Settings, headed: bool = False) -> bool:
    try:
        with _session(settings, headed):
            return True
    except LoginError as exc:
        log.error("%s", exc)
        return False


def list_month(settings: Settings, anio: int, mes: int, headed: bool = False) -> list[RadicadoRow]:
    """Lista los radicados del mes. Lanza LoginError o SessionExpired."""
    with _session(settings, headed) as page:
        return iter_radicados_mes(page.context.request, settings.base_url, anio, mes)


def _download_one(
    request: Any,
    settings: Settings,
    row: RadicadoRow,
    dest: Path,
    relogin: Callable[[], None],
) -> DownloadResult:
    """Descarga un radicado; ante SessionExpired reloguea una vez y reintenta.

    Si el segundo intento también expira, propaga SessionExpired.
    """
    try:
        return download_radicado(request, settings.base_url, row, dest)
    except SessionExpired:
        log.warning("Sesión expirada; reintentando login")
        relogin()
        return download_radicado(request, settings.base_url, row, dest)


def run_downloads(
    request: Any,
    settings: Settings,
    rows: list[RadicadoRow],
    dest: Path,
    relogin: Callable[[], None],
    delay: float = 0.0,
    on_progress: ProgressCallback | None = None,
) -> tuple[list[DownloadResult], bool]:
    """Devuelve (resultados, abortado)."""
    results: list[DownloadResult] = []
    total = len(rows)
    for i, row in enumerate(rows):
        try:
            result = _download_one(request, settings, row, dest, relogin)
        except SessionExpired:
            log.error("Sesión expirada tras re-login; se aborta la corrida")
            return results, True
        except Exception as exc:  # noqa: BLE001
            log.error("Radicado %s falló: %s", row.radicado, exc)
            result = DownloadResult(row.radicado, row.fecha, "", "error", str(exc))
        results.append(result)
        if on_progress is not None:
            try:
                on_progress(i + 1, total, result)
            except Exception as exc:  # noqa: BLE001
                log.warning("on_progress falló: %s", exc)
        if delay > 0 and i < total - 1:
            time.sleep(delay)
    return results, False


def download_month(
    settings: Settings,
    anio: int,
    mes: int,
    headed: bool = False,
    delay: float = 0.5,
    on_progress: ProgressCallback | None = None,
    on_listed: Callable[[int], None] | None = None,
) -> MonthReport:
    """Login, lista el mes y descarga. Escribe resumen.csv. Lanza LoginError o SessionExpired
    (esta última solo si expira al listar la bandeja)."""
    with _session(settings, headed) as page:
        request = page.context.request
        rows = iter_radicados_mes(request, settings.base_url, anio, mes)
        if on_listed is not None:
            on_listed(len(rows))
        dest = output_dir(settings.output_root, anio, mes)
        dest.mkdir(parents=True, exist_ok=True)
        results, aborted = run_downloads(
            request, settings, rows, dest, lambda: login(page, settings), delay, on_progress
        )
    write_summary(results, dest)
    return MonthReport(anio, mes, dest, results, aborted)
