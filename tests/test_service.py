from contextlib import contextmanager
from datetime import date

import pytest

from fakes import FakeRequest, FakeResponse
from orfeo_scraper import service
from orfeo_scraper.auth import LoginError
from orfeo_scraper.bandeja import RadicadoRow
from orfeo_scraper.config import Settings


def _settings(tmp_path):
    return Settings("https://example.test/orfeo/", "u", "p", tmp_path)


def _rows():
    return [RadicadoRow("20269990000011", date(2026, 10, 1), ""), RadicadoRow("20269990000022", None, "")]


def test_run_downloads_on_progress(tmp_path):
    def get(url, kw):
        if "20269990000022" in url:
            return FakeResponse(404, b"no")
        return FakeResponse(200, b"%PDF-1")

    req = FakeRequest(get=get, post=lambda u, kw: FakeResponse(200, "<html></html>"))
    calls = []
    results, aborted = service.run_downloads(
        req, _settings(tmp_path), _rows(), tmp_path, lambda: None,
        on_progress=lambda i, n, r: calls.append((i, n, r.estado)),
    )
    assert not aborted
    assert calls == [(1, 2, "descargado"), (2, 2, "no_encontrado")]


def test_on_progress_que_falla_no_detiene(tmp_path):
    req = FakeRequest(get=lambda u, kw: FakeResponse(200, b"%PDF-1"),
                      post=lambda u, kw: FakeResponse(200, "<html></html>"))

    def boom(i, n, r):
        raise RuntimeError("x")

    results, aborted = service.run_downloads(
        req, _settings(tmp_path), _rows(), tmp_path, lambda: None, on_progress=boom
    )
    assert len(results) == 2 and not aborted


def _patch_session(monkeypatch, request):
    class Ctx:
        pass

    class Page:
        context = Ctx()

    Page.context.request = request

    @contextmanager
    def fake_session(settings, headed):
        yield Page

    monkeypatch.setattr(service, "_session", fake_session)
    monkeypatch.setattr(service, "login", lambda page, settings: None)


def test_download_month_escribe_resumen_y_conteo(tmp_path, monkeypatch):
    req = FakeRequest(get=lambda u, kw: FakeResponse(200, b"%PDF-1"),
                      post=lambda u, kw: FakeResponse(200, "<html></html>"))
    _patch_session(monkeypatch, req)
    monkeypatch.setattr(service, "iter_radicados_mes", lambda r, b, a, m: _rows())
    progreso = []
    listed = []
    report = service.download_month(
        _settings(tmp_path), 2026, 10, delay=0,
        on_progress=lambda i, n, r: progreso.append(i), on_listed=listed.append,
    )
    assert report.carpeta.is_dir() and (report.carpeta / "resumen.csv").exists()
    assert report.conteo == {"descargado": 2, "existente": 0, "no_encontrado": 0, "error": 0}
    assert not report.abortado and progreso == [1, 2] and listed == [2]


def test_list_month(tmp_path, monkeypatch):
    _patch_session(monkeypatch, FakeRequest())
    monkeypatch.setattr(service, "iter_radicados_mes", lambda r, b, a, m: _rows())
    assert len(service.list_month(_settings(tmp_path), 2026, 10)) == 2


def test_check_login_false_si_login_falla(tmp_path, monkeypatch):
    @contextmanager
    def failing(settings, headed):
        raise LoginError("mal")
        yield

    monkeypatch.setattr(service, "_session", failing)
    assert service.check_login(_settings(tmp_path)) is False
