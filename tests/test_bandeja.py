from datetime import date

import pytest

from fakes import FakeRequest, FakeResponse
from orfeo_scraper.auth import SessionExpired
from orfeo_scraper.bandeja import RadicadoRow, build_query, iter_radicados_mes, parse_response

BASE = "https://example.test/orfeo/"


def _row(rad: str, fecha: str, link: str = "") -> dict:
    return {
        "numAlfresco": rad,
        "fechaRadicado": f"\n <a href='x'><span class='t'>{fecha} 10:00 AM</span></a> \n",
        "linkImagen": link,
        "numero_radicado": "<i></i>",
    }


def test_build_query():
    q = build_query(200, 100, 3)
    assert q["start"] == "200" and q["length"] == "100" and q["draw"] == "3"
    assert q["order[0][column]"] == "2" and q["order[0][dir]"] == "desc"
    assert q["carpeta"] == "1" and q["tipo_carpt"] == "0"
    assert q["columns[2][data]"] == "fechaRadicado"
    assert q["columns[0][searchable]"] == "false" and q["columns[1][orderable]"] == "true"
    assert q["columns[6][data]"] == "enviadoPor"


def test_parse_response_skips_invalid():
    payload = {
        "recordsFiltered": 5,
        "data": [_row("20269990000011", "2026-11-25", "/2026/999/x.pdf"), _row("abc", "2026-11-25")],
    }
    rows, total = parse_response(payload)
    assert total == 5
    assert rows == [RadicadoRow("20269990000011", date(2026, 11, 25), "/2026/999/x.pdf")]


def test_parse_response_empty_link():
    rows, _ = parse_response({"recordsFiltered": 1, "data": [_row("20269990000011", "2026-11-01")]})
    assert rows[0].link_imagen == ""


def _paged_request(pages: list[list[dict]], total: int) -> FakeRequest:
    def get(url, kw):
        idx = int(kw["params"]["start"]) // 2
        data = pages[idx] if idx < len(pages) else []
        return FakeResponse(payload={"recordsFiltered": total, "data": data})

    return FakeRequest(get=get)


def test_iter_stops_after_month():
    pages = [
        [_row("20269990000001", "2026-12-02"), _row("20269990000002", "2026-11-30")],
        [_row("20269990000003", "2026-11-01"), _row("20269990000004", "2026-10-31")],
        [_row("20269990000005", "2026-10-30"), _row("20269990000006", "2026-10-29")],
    ]
    req = _paged_request(pages, 6)
    rows = iter_radicados_mes(req, BASE, 2026, 11, page_size=2)
    assert [r.radicado for r in rows] == ["20269990000002", "20269990000003"]
    assert len(req.get_calls) == 2
    assert req.get_calls[0][1]["headers"]["X-Requested-With"] == "XMLHttpRequest"


def test_iter_stops_at_total():
    pages = [[_row("20269990000001", "2026-11-05"), _row("20269990000002", "2026-11-04")]]
    req = _paged_request(pages, 2)
    assert len(iter_radicados_mes(req, BASE, 2026, 11, page_size=2)) == 2
    assert len(req.get_calls) == 1


def test_iter_empty_page():
    req = _paged_request([], 10)
    assert iter_radicados_mes(req, BASE, 2026, 11, page_size=2) == []


def test_session_expired_on_non_json():
    req = FakeRequest(get=lambda u, kw: FakeResponse(body="<html><input name='drd'></html>"))
    with pytest.raises(SessionExpired):
        iter_radicados_mes(req, BASE, 2026, 11)
