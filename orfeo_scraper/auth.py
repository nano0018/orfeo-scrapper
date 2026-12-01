from __future__ import annotations

import logging
from typing import Any

from orfeo_scraper.config import Settings

log = logging.getLogger(__name__)

BANDEJA_PATH = "bandejas/index.php?carpeta=1&tipo_carpt=0"

USER_SELECTOR = "input[name=krd]"
PASS_SELECTOR = "input[name=drd]"
SUBMIT_SELECTOR = "button.btn-login"


class LoginError(Exception):
    pass


class SessionExpired(Exception):
    """La sesión de Orfeo expiró (el servidor devolvió la página de login)."""


def _first_visible(page: Any, selector: str) -> Any | None:
    loc = page.locator(selector)
    for i in range(loc.count()):
        item = loc.nth(i)
        if item.is_visible():
            return item
    return None


def login(page: Any, settings: Settings) -> None:
    page.goto(settings.base_url)
    page.wait_for_load_state("load")
    user = _first_visible(page, USER_SELECTOR)
    pwd = _first_visible(page, PASS_SELECTOR)
    submit = _first_visible(page, SUBMIT_SELECTOR)
    if user is None or pwd is None or submit is None:
        raise LoginError("No se encontró el formulario de login.")
    user.fill(settings.user)
    pwd.fill(settings.password)
    submit.click()
    page.wait_for_load_state("load")
    log.info("Formulario de login enviado")


def is_logged_in(page: Any, settings: Settings) -> bool:
    page.goto(settings.base_url + BANDEJA_PATH)
    page.wait_for_load_state("load")
    if "login" in page.url.lower():
        return False
    return _first_visible(page, PASS_SELECTOR) is None
