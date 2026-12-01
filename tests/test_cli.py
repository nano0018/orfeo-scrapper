from datetime import date

import pytest

from orfeo_scraper.cli import build_parser


@pytest.mark.parametrize("mes", ["13", "0", "x"])
def test_mes_invalido(mes):
    with pytest.raises(SystemExit):
        build_parser().parse_args(["download", "--mes", mes])


def test_anio_default():
    args = build_parser().parse_args(["download", "--mes", "3"])
    assert args.mes == 3
    assert args.anio == date.today().year
    assert not args.dry_run


def test_recon_defaults():
    args = build_parser().parse_args(["recon"])
    assert args.radicado == "20263000026361"
    assert not args.headed


def test_run_downloads_relogin_y_errores(tmp_path):
    from fakes import FakeRequest, FakeResponse
    from orfeo_scraper.bandeja import RadicadoRow
    from orfeo_scraper.cli import run_downloads
    from orfeo_scraper.config import Settings

    settings = Settings("https://example.test/orfeo/", "u", "p", tmp_path)
    rows = [RadicadoRow("20269990000011", None, ""), RadicadoRow("20269990000022", None, "")]
    state = {"logged": False, "relogins": 0}

    def get(url, kw):
        if not state["logged"]:
            return FakeResponse(200, '<input name="drd">')
        if "20269990000022" in url:
            raise RuntimeError("boom")
        return FakeResponse(200, b"%PDF-1")

    def relogin():
        state["logged"] = True
        state["relogins"] += 1

    req = FakeRequest(get=get, post=lambda u, kw: FakeResponse(200, "<html></html>"))
    results, aborted = run_downloads(req, settings, rows, tmp_path, relogin)
    assert not aborted and state["relogins"] == 1
    assert results[0].estado == "descargado"
    assert results[1].estado == "no_encontrado"  # el error de red por URL se registra en detalle


def test_run_downloads_aborta_si_expira_dos_veces(tmp_path):
    from fakes import FakeRequest, FakeResponse
    from orfeo_scraper.bandeja import RadicadoRow
    from orfeo_scraper.cli import run_downloads
    from orfeo_scraper.config import Settings

    settings = Settings("https://example.test/orfeo/", "u", "p", tmp_path)
    req = FakeRequest(get=lambda u, kw: FakeResponse(200, '<input name="drd">'))
    results, aborted = run_downloads(
        req, settings, [RadicadoRow("20269990000011", None, "")], tmp_path, lambda: None
    )
    assert aborted and results == []
