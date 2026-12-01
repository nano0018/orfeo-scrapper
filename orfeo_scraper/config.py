from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT_ROOT = r"C:\ORF_TMP"


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Settings:
    base_url: str
    user: str
    password: str = field(repr=False)
    output_root: Path


def _resolve_env_file(env_file: str | Path | None) -> Path | None:
    """Explícito > ORFEO_ENV_FILE > ./.env > .env en la raíz del proyecto."""
    if env_file is not None:
        path = Path(env_file)
        return path if path.exists() else None
    from_env = os.environ.get("ORFEO_ENV_FILE", "").strip()
    candidates = [Path(from_env)] if from_env else []
    candidates += [Path.cwd() / ".env", PROJECT_ROOT / ".env"]
    return next((c for c in candidates if c.is_file()), None)


def load_settings(env_file: str | Path | None = None) -> Settings:
    """Carga la configuración desde variables de entorno / archivo .env."""
    path = _resolve_env_file(env_file)
    if path is not None:
        load_dotenv(path)

    base_url = os.environ.get("ORFEO_BASE_URL", "").strip()
    user = os.environ.get("ORFEO_USER", "").strip()
    password = os.environ.get("ORFEO_PASS", "")
    missing = [
        n
        for n, v in (("ORFEO_BASE_URL", base_url), ("ORFEO_USER", user), ("ORFEO_PASS", password))
        if not v
    ]
    if missing:
        raise ConfigError(
            f"Faltan variables de entorno: {', '.join(missing)}. "
            "Defínelas en .env (ver .env.example)."
        )

    if not base_url.endswith("/"):
        base_url += "/"
    output_root = Path(os.environ.get("OUTPUT_ROOT", "").strip() or DEFAULT_OUTPUT_ROOT)
    return Settings(base_url=base_url, user=user, password=password, output_root=output_root)
