from pathlib import Path

import pytest

from orfeo_scraper.config import ConfigError, load_settings

NOFILE = Path("no_existe.env")


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for k in ("ORFEO_BASE_URL", "ORFEO_USER", "ORFEO_PASS", "OUTPUT_ROOT"):
        monkeypatch.delenv(k, raising=False)


def test_repr_hides_password(monkeypatch):
    monkeypatch.setenv("ORFEO_BASE_URL", "https://x.test/orfeo/")
    monkeypatch.setenv("ORFEO_USER", "u")
    monkeypatch.setenv("ORFEO_PASS", "secreto123")
    s = load_settings(NOFILE)
    assert "secreto123" not in repr(s)
    assert s.password == "secreto123"


@pytest.mark.parametrize("missing", ["ORFEO_BASE_URL", "ORFEO_USER", "ORFEO_PASS"])
def test_missing_var(monkeypatch, missing):
    monkeypatch.setenv("ORFEO_BASE_URL", "https://x.test/orfeo/")
    monkeypatch.setenv("ORFEO_USER", "u")
    monkeypatch.setenv("ORFEO_PASS", "p")
    monkeypatch.delenv(missing)
    with pytest.raises(ConfigError, match=missing):
        load_settings(NOFILE)


def test_base_url_required(monkeypatch):
    monkeypatch.setenv("ORFEO_USER", "u")
    monkeypatch.setenv("ORFEO_PASS", "p")
    with pytest.raises(ConfigError, match="ORFEO_BASE_URL"):
        load_settings(NOFILE)


def test_base_url_trailing_slash_and_output_root(monkeypatch):
    monkeypatch.setenv("ORFEO_USER", "u")
    monkeypatch.setenv("ORFEO_PASS", "p")
    monkeypatch.setenv("ORFEO_BASE_URL", "https://x.test/orfeo")
    monkeypatch.setenv("OUTPUT_ROOT", r"C:\salida")
    s = load_settings(NOFILE)
    assert s.base_url == "https://x.test/orfeo/"
    assert s.output_root == Path(r"C:\salida")
