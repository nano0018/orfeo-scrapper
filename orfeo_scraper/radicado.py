from __future__ import annotations

from html.parser import HTMLParser
from typing import Any
from urllib.parse import parse_qs, urljoin, urlparse

from orfeo_scraper.bandeja import RadicadoRow
from orfeo_scraper.filters import fallback_pdf_url


class _LinkCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.hrefs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            for name, value in attrs:
                if name == "href" and value:
                    self.hrefs.append(value.strip())


def parse_anexos_pdf_links(html: str, rad: str) -> list[str]:
    """Hrefs (relativos, tal cual) del PDF principal del radicado en el HTML de anexos."""
    collector = _LinkCollector()
    collector.feed(html or "")
    found: list[str] = []
    for href in collector.hrefs:
        parsed = urlparse(href)
        if parsed.path.lower().endswith(".pdf") and "bodega" in parsed.path and rad in parsed.path:
            found.append(href)
        elif parsed.path.endswith("downloadAnexo.php"):
            qs = parse_qs(parsed.query)
            if qs.get("idDocument") == [rad] and qs.get("typeDocument") == ["radicado"]:
                found.append(href)
    return list(dict.fromkeys(found))


def _resolve(base_url: str, href: str) -> str:
    """Resuelve href contra base_url preservando dobles barras (urljoin las colapsa)."""
    if href.startswith("./"):
        return base_url + href[2:]
    return urljoin(base_url, href)


def candidate_urls(base_url: str, row: RadicadoRow, anexos_html: str | None = None) -> list[str]:
    urls: list[str] = []
    if row.link_imagen:
        urls.append(base_url + "bodega/" + row.link_imagen)
    if anexos_html:
        urls.extend(_resolve(base_url, h) for h in parse_anexos_pdf_links(anexos_html, row.radicado))
    urls.append(
        f"{base_url}radicacion/downloadAnexo.php?idDocument={row.radicado}&typeDocument=radicado"
    )
    urls.append(fallback_pdf_url(base_url, row.radicado))
    return list(dict.fromkeys(urls))


def verradicado_url(base_url: str, rad: str) -> str:
    return f"{base_url}verradicado.php?verrad={rad}&carpeta=1"


def fetch_anexos_html(request: Any, base_url: str, rad: str) -> str:
    referer = verradicado_url(base_url, rad)
    resp = request.post(
        f"{base_url}lista_anexos.php",
        form={"verradicado": rad, "verradPermisos": "Full", "permRespuesta": ""},
        headers={"Referer": referer, "X-Requested-With": "XMLHttpRequest"},
    )
    if not resp.ok:
        raise RuntimeError(f"lista_anexos HTTP {resp.status}")
    return resp.text()
