"""Runtime configuration, read from ``SECOP_*`` environment variables."""

from __future__ import annotations

from datetime import date, datetime
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SECOP_", env_file=".env", extra="ignore")

    socrata_base_url: str = "https://www.datos.gov.co"
    socrata_app_token: SecretStr | None = None
    page_size: int = Field(default=50_000, ge=1, le=50_000)
    request_timeout_s: float = 120.0
    max_retries: int = 5

    database_url: str = "postgresql://secop:secop@localhost:5432/secop"

    window_start: date = date(2024, 1, 1)
    data_dir: Path = Path("data")
    dbt_project_dir: Path = Path("dbt")
    export_dir: Path = Path("dashboard/public/data")
    model_path: Path | None = None
    """Where the trained model is kept (default ``<data_dir>/models``). The nightly
    job points it inside the cached landing zone so the model survives between runs."""

    @property
    def landing_dir(self) -> Path:
        return self.data_dir / "landing"

    @property
    def model_dir(self) -> Path:
        return self.model_path or self.data_dir / "models"


TIMEZONE = ZoneInfo("America/Bogota")


def today_bogota() -> date:
    """The business date. SECOP and the DAG schedules run on Bogotá time, not UTC."""
    return datetime.now(TIMEZONE).date()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
