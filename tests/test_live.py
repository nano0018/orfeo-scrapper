import os

import pytest
from dotenv import load_dotenv
from playwright.sync_api import sync_playwright

from orfeo_scraper.auth import is_logged_in, login
from orfeo_scraper.config import load_settings

pytestmark = pytest.mark.live


def test_login_real():
    load_dotenv()
    if not os.environ.get("ORFEO_USER"):
        pytest.skip("Sin ORFEO_USER")
    settings = load_settings()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            login(page, settings)
            assert is_logged_in(page, settings)
        finally:
            browser.close()
