from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

DEFAULT_BASE_URL = "https://orfeo.example.gov.co/orfeo/"
DEFAULT_OUTPUT_ROOT = r"C:\ORF_TMP"


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Settings:
    base_url: str
    user: str
    password: str = field(repr=False)
    output_root: Path


def load_settings(env_file: str | Path | None = None) -> Settings:
    """Carga la configuración desde variables de entorno / archivo .env."""
    if env_file is None:
        load_dotenv()
    elif Path(env_file).exists():
        load_dotenv(env_file)

    user = os.environ.get("ORFEO_USER", "").strip()
    password = os.environ.get("ORFEO_PASS", "")
    missing = [n for n, v in (("ORFEO_USER", user), ("ORFEO_PASS", password)) if not v]
    if missing:
        raise ConfigError(
            f"Faltan variables de entorno: {', '.join(missing)}. "
            "Defínelas en .env (ver .env.example)."
        )

    base_url = os.environ.get("ORFEO_BASE_URL", "").strip() or DEFAULT_BASE_URL
    if not base_url.endswith("/"):
        base_url += "/"
    output_root = Path(os.environ.get("OUTPUT_ROOT", "").strip() or DEFAULT_OUTPUT_ROOT)
    return Settings(base_url=base_url, user=user, password=password, output_root=output_root)
