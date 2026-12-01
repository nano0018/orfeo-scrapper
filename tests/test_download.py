from datetime import date
from pathlib import Path

import pytest

from fakes import FakeRequest, FakeResponse
from orfeo_scraper.auth import SessionExpired
from orfeo_scraper.bandeja import RadicadoRow
from orfeo_scraper.download import DownloadResult, download_radicado, write_summary

BASE = "https://example.test/orfeo/"
RAD = "20269990000011"
PDF_URL = BASE + "bodega//2026/999/20269990000011.pdf"
ROW = RadicadoRow(RAD, date(2026, 11, 25), "/2026/999/20269990000011.pdf")
ANEXOS = (Path(__file__).parent / "fixtures" / "anexos.html").read_text(encoding="utf-8")
PDF = b"%PDF-1.4 fake"
NOT_FOUND = FakeResponse(200, "<html>no existe</html>")


def test_existente_sin_red(tmp_path):
    (tmp_path / f"{RAD}.pdf").write_bytes(PDF)
    req = FakeRequest()
    res = download_radicado(req, BASE, ROW, tmp_path)
    assert res.estado == "existente" and not req.get_calls


def test_existente_corrupto_se_redescarga(tmp_path):
    (tmp_path / f"{RAD}.pdf").write_bytes(b"<html>")
    req = FakeRequest(get=lambda u, kw: FakeResponse(200, PDF))
    assert download_radicado(req, BASE, ROW, tmp_path).estado == "descargado"


def test_primera_url_ok_atomico(tmp_path):
    req = FakeRequest(get=lambda u, kw: FakeResponse(200, PDF))
    res = download_radicado(req, BASE, ROW, tmp_path)
    assert res.estado == "descargado" and res.url == PDF_URL
    assert (tmp_path / f"{RAD}.pdf").read_bytes() == PDF
    assert list(tmp_path.glob("*.part")) == []
    assert not req.post_calls
    assert req.get_calls[0][1]["headers"]["Referer"].endswith(f"verrad={RAD}&carpeta=1")


def test_fallback_a_anexos(tmp_path):
    dl = f"{BASE}radicacion/downloadAnexo.php?idDocument={RAD}&typeDocument=radicado"

    def get(url, kw):
        return FakeResponse(200, PDF) if url == dl else NOT_FOUND

    req = FakeRequest(get=get, post=lambda u, kw: FakeResponse(200, ANEXOS))
    res = download_radicado(req, BASE, ROW, tmp_path)
    assert res.estado == "descargado" and res.url == dl
    assert len(req.post_calls) == 1
    assert list(tmp_path.glob("*.part")) == []


def test_todas_fallan(tmp_path):
    req = FakeRequest(get=lambda u, kw: NOT_FOUND, post=lambda u, kw: FakeResponse(200, ANEXOS))
    res = download_radicado(req, BASE, ROW, tmp_path)
    assert res.estado == "no_encontrado" and res.detalle
    assert not (tmp_path / f"{RAD}.pdf").exists()


def test_sin_anexos_si_se_desactiva(tmp_path):
    req = FakeRequest(get=lambda u, kw: NOT_FOUND)
    res = download_radicado(req, BASE, ROW, tmp_path, fetch_anexos=False)
    assert res.estado == "no_encontrado" and not req.post_calls


def test_session_expired(tmp_path):
    login = FakeResponse(200, '<form><input name="drd" type="password"></form>')
    req = FakeRequest(get=lambda u, kw: login)
    with pytest.raises(SessionExpired):
        download_radicado(req, BASE, ROW, tmp_path)


def test_session_expired_en_anexos(tmp_path):
    login = FakeResponse(200, '<input name="drd">')
    req = FakeRequest(get=lambda u, kw: NOT_FOUND, post=lambda u, kw: login)
    with pytest.raises(SessionExpired):
        download_radicado(req, BASE, ROW, tmp_path)


def test_write_summary(tmp_path):
    results = [
        DownloadResult(RAD, date(2026, 11, 25), PDF_URL, "descargado"),
        DownloadResult("20269990000022", None, "", "no_encontrado", "x; y"),
    ]
    raw = write_summary(results, tmp_path).read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    lines = raw.decode("utf-8-sig").splitlines()
    assert lines[0] == "radicado;fecha;estado;url;detalle"
    assert lines[1].startswith(f"{RAD};2026-11-25;descargado;")
    assert '"x; y"' in lines[2]


def test_looks_like_login_ignores_logout_links():
    from orfeo_scraper.download import looks_like_login

    assert looks_like_login(b'<form><input name="drd" type="password"></form>')
    assert not looks_like_login(b'<html><a href="../login.php">Salir</a> Error</html>')
