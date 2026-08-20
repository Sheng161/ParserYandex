from __future__ import annotations

from functools import lru_cache
import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    parser_api_key: str = ""
    parser_demo_mode: bool = False
    parser_headless: bool = False
    parser_host: str = "127.0.0.1"
    parser_port: int = 8000
    parser_min_delay_seconds: float = 2.0
    parser_max_delay_seconds: float = 4.0
    parser_database_path: Path = ROOT / "data" / "leadmap.db"
    parser_export_dir: Path = ROOT / "exports"
    parser_profile_dir: Path = ROOT / "browser_profiles"


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if os.getenv("VERCEL"):
        settings.parser_database_path = Path("/tmp/leadmap.db")
        settings.parser_export_dir = Path("/tmp/exports")
        settings.parser_profile_dir = Path("/tmp/browser_profiles")
        settings.parser_demo_mode = True
    settings.parser_database_path.parent.mkdir(parents=True, exist_ok=True)
    settings.parser_export_dir.mkdir(parents=True, exist_ok=True)
    settings.parser_profile_dir.mkdir(parents=True, exist_ok=True)
    return settings
