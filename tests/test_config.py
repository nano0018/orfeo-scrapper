import os
from pathlib import Path

import pytest

from orfeo_scraper.config import ConfigError, load_settings

NOFILE = Path("no_existe.env")
_VARS = ("ORFEO_BASE_URL", "ORFEO_USER", "ORFEO_PASS", "OUTPUT_ROOT", "ORFEO_ENV_FILE")


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for k in _VARS:
        monkeypatch.delenv(k, raising=False)
    yield
    for k in _VARS:  # load_dotenv escribe en os.environ fuera del control de monkeypatch
        os.environ.pop(k, None)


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


def _write_env(path, url):
    lines = [f"ORFEO_BASE_URL={url}", "ORFEO_USER=u", "ORFEO_PASS=p"]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_env_file_desde_variable_orfeo_env_file(monkeypatch, tmp_path):
    f = tmp_path / "custom.env"
    _write_env(f, "https://envfile.test/o/")
    monkeypatch.setenv("ORFEO_ENV_FILE", str(f))
    monkeypatch.chdir(tmp_path)
    assert load_settings().base_url == "https://envfile.test/o/"


def test_env_file_cwd_antes_que_raiz(monkeypatch, tmp_path):
    _write_env(tmp_path / ".env", "https://cwd.test/o/")
    monkeypatch.chdir(tmp_path)
    assert load_settings().base_url == "https://cwd.test/o/"


def test_env_file_raiz_del_proyecto(monkeypatch, tmp_path):
    from orfeo_scraper import config

    root = tmp_path / "root"
    root.mkdir()
    _write_env(root / ".env", "https://root.test/o/")
    other = tmp_path / "otro"
    other.mkdir()
    monkeypatch.setattr(config, "PROJECT_ROOT", root)
    monkeypatch.chdir(other)
    assert load_settings().base_url == "https://root.test/o/"
