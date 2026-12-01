"""Servidor MCP (stdio) para Orfeo. stdout es el canal del protocolo: nunca usar print."""
from __future__ import annotations

import asyncio
import logging
import sys
from datetime import date
from typing import Any, Callable, TypeVar

import anyio.to_thread
from mcp.server.fastmcp import Context, FastMCP

from orfeo_scraper import service
from orfeo_scraper.auth import LoginError, SessionExpired
from orfeo_scraper.config import ConfigError, load_settings
from orfeo_scraper.radicado import candidate_urls

log = logging.getLogger("orfeo_scraper.mcp")

mcp = FastMCP("orfeo")

# Un solo navegador a la vez.
_lock = asyncio.Lock()

T = TypeVar("T")


def _validar_periodo(mes: int, anio: int | None) -> tuple[int, int]:
    hoy = date.today().year
    if not isinstance(mes, int) or not 1 <= mes <= 12:
        raise ValueError(f"Mes inválido: {mes!r}. Debe ser un número entre 1 y 12.")
    if anio is None:
        anio = hoy
    if not isinstance(anio, int) or not 2000 <= anio <= hoy + 1:
        raise ValueError(f"Año inválido: {anio!r}. Debe estar entre 2000 y {hoy + 1}.")
    return mes, anio


def _traducir_error(exc: Exception) -> RuntimeError:
    if isinstance(exc, ConfigError):
        return RuntimeError(f"Error de configuración: {exc}")
    if isinstance(exc, LoginError):
        return RuntimeError(f"No se pudo iniciar sesión en Orfeo: {exc}")
    if isinstance(exc, SessionExpired):
        return RuntimeError("La sesión de Orfeo expiró al consultar la bandeja. Intenta de nuevo.")
    log.exception("Error inesperado en herramienta MCP")
    return RuntimeError(f"Error inesperado ({type(exc).__name__}): {exc}")


async def _en_hilo(fn: Callable[[], T]) -> T:
    """Ejecuta fn (Playwright sync) en un hilo, serializado, traduciendo errores."""
    async with _lock:
        try:
            return await anyio.to_thread.run_sync(fn)
        except Exception as exc:  # noqa: BLE001
            raise _traducir_error(exc) from None


@mcp.tool()
async def verificar_login() -> str:
    """Verifica que las credenciales configuradas permiten iniciar sesión en Orfeo.

    No recibe parámetros. Devuelve un texto indicando si el login fue correcto.
    """
    def work() -> bool:
        return service.check_login(load_settings())

    ok = await _en_hilo(work)
    return "Login OK" if ok else "Login FALLÓ: revisa usuario, clave y URL en la configuración."


@mcp.tool()
async def listar_radicados(mes: int, anio: int | None = None) -> dict[str, Any]:
    """Lista los radicados de salida de un mes sin descargar nada.

    Args:
        mes: número de mes, de 1 a 12.
        anio: año de cuatro dígitos; si se omite se usa el año actual.

    Devuelve anio, mes, total y la lista de radicados con su fecha y la URL
    candidata principal del PDF.
    """
    mes, anio = _validar_periodo(mes, anio)

    def work() -> dict[str, Any]:
        settings = load_settings()
        rows = service.list_month(settings, anio, mes)
        return {
            "anio": anio,
            "mes": mes,
            "total": len(rows),
            "radicados": [
                {
                    "radicado": r.radicado,
                    "fecha": r.fecha.isoformat() if r.fecha else None,
                    "url_pdf": candidate_urls(settings.base_url, r)[0],
                }
                for r in rows
            ],
        }

    return await _en_hilo(work)


@mcp.tool()
async def descargar_mes(mes: int, anio: int | None = None, ctx: Context = None) -> dict[str, Any]:  # type: ignore[assignment]
    """Descarga los PDF de los radicados de salida de un mes a la carpeta de salida.

    Los PDF ya descargados se omiten (estado "existente"). Escribe resumen.csv en
    la carpeta. Puede tardar varios minutos.

    Args:
        mes: número de mes, de 1 a 12.
        anio: año de cuatro dígitos; si se omite se usa el año actual.

    Devuelve carpeta, conteo por estado (descargado, existente, no_encontrado,
    error), si la corrida fue abortada y la lista de radicados fallidos.
    """
    mes, anio = _validar_periodo(mes, anio)
    loop = asyncio.get_running_loop()

    def on_progress(i: int, total: int, result: Any) -> None:
        if ctx is None:
            return
        fut = asyncio.run_coroutine_threadsafe(ctx.report_progress(i, total), loop)
        fut.add_done_callback(lambda f: f.exception())  # evita "exception never retrieved"

    def work() -> dict[str, Any]:
        report = service.download_month(load_settings(), anio, mes, on_progress=on_progress)
        return {
            "carpeta": str(report.carpeta),
            "conteo": report.conteo,
            "abortado": report.abortado,
            "fallidos": [
                {"radicado": r.radicado, "estado": r.estado, "detalle": r.detalle}
                for r in report.resultados
                if r.estado in ("error", "no_encontrado")
            ],
        }

    return await _en_hilo(work)


def main() -> None:
    logging.basicConfig(
        stream=sys.stderr, level=logging.INFO, format="%(levelname)s %(name)s: %(message)s"
    )
    mcp.run()


if __name__ == "__main__":
    main()
