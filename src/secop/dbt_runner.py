"""Run dbt from Python with the warehouse connection taken from the settings."""

from __future__ import annotations

import os
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from urllib.parse import unquote, urlparse

import structlog

from secop.config import Settings

log = structlog.get_logger(__name__)


class DbtError(RuntimeError):
    pass


def connection_env(database_url: str) -> dict[str, str]:
    """``postgresql://user:pass@host:port/db`` -> the variables profiles.yml reads."""
    url = urlparse(database_url)
    return {
        "SECOP_PG_HOST": url.hostname or "localhost",
        "SECOP_PG_PORT": str(url.port or 5432),
        "SECOP_PG_USER": unquote(url.username or "secop"),
        "SECOP_PG_PASSWORD": unquote(url.password or ""),
        "SECOP_PG_DB": url.path.lstrip("/") or "secop",
    }


@contextmanager
def _env(values: dict[str, str]) -> Iterator[None]:
    saved = {k: os.environ.get(k) for k in values}
    os.environ.update(values)
    try:
        yield
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def run(settings: Settings, args: Sequence[str], *, check: bool = True) -> bool:
    """Invoke ``dbt <args>`` in-process. Raise if any node fails, unless
    ``check`` is false: then only log it and return False."""
    from dbt.cli.main import dbtRunner

    project = str(settings.dbt_project_dir)
    env = connection_env(settings.database_url) | {"SECOP_WINDOW_START": settings.window_start.isoformat()}
    full = [*args, "--project-dir", project, "--profiles-dir", project]
    log.info("dbt.start", args=" ".join(args))
    with _env(env):
        result = dbtRunner().invoke(full)
    if not result.success:
        if check:
            raise DbtError(f"dbt {' '.join(args)} failed: {result.exception or 'see dbt output'}")
        log.warning("dbt.failed", args=" ".join(args), error=str(result.exception or "see dbt output"))
        return False
    log.info("dbt.done", args=" ".join(args))
    return True
