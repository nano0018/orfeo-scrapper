import asyncio
from datetime import date

import pytest

pytest.importorskip("mcp")

from orfeo_scraper import mcp_server, service  # noqa: E402
from orfeo_scraper.bandeja import RadicadoRow  # noqa: E402
from orfeo_scraper.config import Settings  # noqa: E402


def test_herramientas_registradas():
    tools = asyncio.run(mcp_server.mcp.list_tools())
    assert {t.name for t in tools} == {"verificar_login", "listar_radicados", "descargar_mes"}


@pytest.mark.parametrize("mes,anio", [(0, None), (13, None), (1, 1999), (1, date.today().year + 2)])
def test_validacion(mes, anio):
    with pytest.raises(ValueError):
        mcp_server._validar_periodo(mes, anio)


def test_validacion_anio_default():
    assert mcp_server._validar_periodo(3, None) == (3, date.today().year)


def test_listar_mes_invalido_via_mcp():
    from mcp.server.fastmcp.exceptions import ToolError

    with pytest.raises(ToolError, match="Mes inválido"):
        asyncio.run(mcp_server.mcp.call_tool("listar_radicados", {"mes": 13}))


def test_listar_radicados(monkeypatch, tmp_path):
    settings = Settings("https://example.test/orfeo/", "u", "p", tmp_path)
    monkeypatch.setattr(mcp_server, "load_settings", lambda: settings)
    rows = [RadicadoRow("20269990000011", date(2026, 10, 3), ""), RadicadoRow("20269990000022", None, "")]
    monkeypatch.setattr(service, "list_month", lambda s, a, m, headed=False: rows)
    out = asyncio.run(mcp_server.listar_radicados(10, 2026))
    assert out["total"] == 2 and out["anio"] == 2026 and out["mes"] == 10
    assert out["radicados"][0]["radicado"] == "20269990000011"
    assert out["radicados"][0]["fecha"] == "2026-10-03"
    assert out["radicados"][1]["fecha"] is None
    assert out["radicados"][0]["url_pdf"].startswith("https://example.test/orfeo/")


def test_error_login_en_espanol(monkeypatch, tmp_path):
    from orfeo_scraper.auth import LoginError

    monkeypatch.setattr(mcp_server, "load_settings", lambda: Settings("https://e.test/", "u", "p", tmp_path))

    def boom(*a, **k):
        raise LoginError("credenciales")

    monkeypatch.setattr(service, "list_month", boom)
    with pytest.raises(RuntimeError, match="No se pudo iniciar sesión"):
        asyncio.run(mcp_server.listar_radicados(10, 2026))
