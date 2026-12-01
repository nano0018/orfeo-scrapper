from __future__ import annotations

import argparse
import logging
import sys
import time
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any, Callable

from playwright.sync_api import sync_playwright

from orfeo_scraper.auth import BANDEJA_PATH, LoginError, SessionExpired, is_logged_in, login
from orfeo_scraper.bandeja import RadicadoRow, iter_radicados_mes
from orfeo_scraper.config import ConfigError, Settings, load_settings
from orfeo_scraper.download import DownloadResult, download_radicado, write_summary
from orfeo_scraper.filters import output_dir
from orfeo_scraper.radicado import candidate_urls

log = logging.getLogger("orfeo_scraper")

RECON_DIR = Path("recon")
DEFAULT_RADICADO = "20263000026361"


def _mes(valor: str) -> int:
    try:
        n = int(valor)
    except ValueError:
        raise argparse.ArgumentTypeError(f"mes inválido: {valor!r}")
    if not 1 <= n <= 12:
        raise argparse.ArgumentTypeError("el mes debe estar entre 1 y 12")
    return n


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="orfeo_scraper")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("check-login", help="Verifica el login")
    p.add_argument("--headed", action="store_true")

    p = sub.add_parser("recon", help="Captura HTML de páginas clave")
    p.add_argument("--headed", action="store_true")
    p.add_argument("--radicado", default=DEFAULT_RADICADO)

    p = sub.add_parser("download", help="Descarga PDFs de un mes")
    p.add_argument("--mes", type=_mes, required=True)
    p.add_argument("--anio", type=int, default=date.today().year)
    p.add_argument("--headed", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--delay", type=float, default=0.5, help="Segundos entre radicados")
    return parser


def _cmd_check_login(args: argparse.Namespace) -> int:
    settings = load_settings()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=not args.headed)
        try:
            page = browser.new_page()
            try:
                login(page, settings)
                ok = is_logged_in(page, settings)
            except LoginError as exc:
                log.error("%s", exc)
                ok = False
        finally:
            browser.close()
    print("Login OK" if ok else "Login FALLÓ")
    return 0 if ok else 1


class _Recon:
    def __init__(self, page: Any, out: Path) -> None:
        self.page = page
        self.out = out
        self.urls: list[str] = []
        out.mkdir(parents=True, exist_ok=True)

    def snap(self, step: str) -> None:
        """Guarda HTML, screenshot y frames del paso actual."""
        page = self.page
        (self.out / f"{step}.html").write_text(page.content(), encoding="utf-8")
        self.urls.append(f"{step}\t{page.url}")
        try:
            page.screenshot(path=str(self.out / f"{step}.png"), full_page=True)
        except Exception as exc:  # noqa: BLE001
            log.warning("screenshot %s falló: %s", step, exc)
        for i, frame in enumerate(f for f in page.frames if f != page.main_frame):
            try:
                (self.out / f"frame_{step}_{i}.html").write_text(frame.content(), encoding="utf-8")
                self.urls.append(f"frame_{step}_{i}\t{frame.url}")
            except Exception as exc:  # noqa: BLE001
                log.warning("frame %s_%d falló: %s", step, i, exc)

    def step(self, name: str, fn: Callable[[], None]) -> None:
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            log.error("Paso %s falló: %s", name, exc)
            self.urls.append(f"{name}\tFALLÓ: {exc}")

    def save_urls(self) -> None:
        (self.out / "urls.txt").write_text("\n".join(self.urls) + "\n", encoding="utf-8")


def _goto_page2(page: Any) -> bool:
    for text in ("2", "Siguiente", ">"):
        loc = page.get_by_text(text, exact=True)
        for i in range(loc.count()):
            item = loc.nth(i)
            if item.is_visible() and item.evaluate("e => !!e.closest('a, [onclick]')"):
                item.click()
                page.wait_for_load_state("load")
                return True
    return False


def _cmd_recon(args: argparse.Namespace) -> int:
    settings = load_settings()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=not args.headed)
        try:
            page = browser.new_page()
            rec = _Recon(page, RECON_DIR)

            def s01() -> None:
                page.goto(settings.base_url)
                page.wait_for_load_state("load")
                rec.snap("01_login")

            def s02() -> None:
                login(page, settings)
                rec.snap("02_post_login")

            def s03() -> None:
                page.goto(settings.base_url + BANDEJA_PATH)
                page.wait_for_load_state("load")
                rec.snap("03_bandeja_p1")

            def s04() -> None:
                if not _goto_page2(page):
                    log.info("No se encontró enlace a la página 2 de la bandeja")
                    rec.urls.append("04_bandeja_p2\tSIN ENLACE DE PAGINACION")
                    return
                rec.snap("04_bandeja_p2")

            def s05() -> None:
                page.goto(f"{settings.base_url}verradicado.php?verrad={args.radicado}&carpeta=1")
                page.wait_for_load_state("load")
                rec.snap("05_verradicado")

            def s06() -> None:
                page.get_by_text("Anexos").first.click(timeout=10_000)
                page.wait_for_timeout(2_000)
                rec.snap("06_anexos")

            for name, fn in (("01_login", s01), ("02_post_login", s02), ("03_bandeja_p1", s03),
                             ("04_bandeja_p2", s04), ("05_verradicado", s05), ("06_anexos", s06)):
                rec.step(name, fn)
            rec.save_urls()
        finally:
            browser.close()
    print(f"Recon guardado en {RECON_DIR.resolve()}")
    return 0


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
) -> tuple[list[DownloadResult], bool]:
    """Devuelve (resultados, abortado)."""
    results: list[DownloadResult] = []
    for i, row in enumerate(rows):
        try:
            results.append(_download_one(request, settings, row, dest, relogin))
        except SessionExpired:
            log.error("Sesión expirada tras re-login; se aborta la corrida")
            return results, True
        except Exception as exc:  # noqa: BLE001
            log.error("Radicado %s falló: %s", row.radicado, exc)
            results.append(DownloadResult(row.radicado, row.fecha, "", "error", str(exc)))
        if delay > 0 and i < len(rows) - 1:
            time.sleep(delay)
    return results, False


def _cmd_download(args: argparse.Namespace) -> int:
    settings = load_settings()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=not args.headed)
        try:
            page = browser.new_page()
            try:
                login(page, settings)
                ok = is_logged_in(page, settings)
            except LoginError as exc:
                log.error("%s", exc)
                ok = False
            if not ok:
                print("Login FALLÓ")
                return 1
            request = page.context.request
            try:
                rows = iter_radicados_mes(request, settings.base_url, args.anio, args.mes)
            except SessionExpired:
                print("Sesión expirada al listar la bandeja", file=sys.stderr)
                return 1
            print(f"{len(rows)} radicados en {args.anio:04d}-{args.mes:02d}")

            if args.dry_run:
                for row in rows:
                    first = candidate_urls(settings.base_url, row)[0]
                    print(f"{row.radicado}	{row.fecha}	{first}")
                return 0

            dest = output_dir(settings.output_root, args.anio, args.mes)
            dest.mkdir(parents=True, exist_ok=True)

            def relogin() -> None:
                login(page, settings)

            results, aborted = run_downloads(request, settings, rows, dest, relogin, args.delay)
        finally:
            browser.close()
    write_summary(results, dest)
    counts = Counter(r.estado for r in results)
    for estado in ("descargado", "existente", "no_encontrado", "error"):
        print(f"{estado}: {counts.get(estado, 0)}")
    print(f"Carpeta: {dest}")
    if aborted:
        print("Corrida abortada por sesión expirada (resumen parcial)", file=sys.stderr)
        return 3
    return 3 if counts.get("error") or counts.get("no_encontrado") else 0


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    args = build_parser().parse_args(argv)
    handlers = {"check-login": _cmd_check_login, "recon": _cmd_recon, "download": _cmd_download}
    try:
        return handlers[args.command](args)
    except ConfigError as exc:
        print(f"Error de configuración: {exc}", file=sys.stderr)
        return 2
