"""Structured logging for the CLI, the nightly job and the Airflow tasks.

Every event is one line. ``SECOP_LOG_FORMAT=json`` (the default outside a
terminal) emits JSON that a log collector can index; ``console`` is the
readable format for local work. ``bind(run_id=..., dataset=...)`` attaches
context to every event logged afterwards in the same task or thread.

Inside Airflow 3 tasks structlog is already configured by the task runner
(its logs are structured and carry the task context), so the DAGs do not call
``configure``; ``bound`` still adds run_id and dataset there.
"""

from __future__ import annotations

import logging
import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import structlog

_configured = False


def configure(fmt: str | None = None, level: str | None = None) -> None:
    """Configure structlog once; later calls are no-ops unless ``fmt`` is given."""
    global _configured  # noqa: PLW0603 - process-wide setting, set once
    if _configured and fmt is None:
        return
    fmt = fmt or os.environ.get("SECOP_LOG_FORMAT") or ("console" if sys.stderr.isatty() else "json")
    level_name = (level or os.environ.get("SECOP_LOG_LEVEL") or "INFO").upper()
    renderer: Any = (
        structlog.dev.ConsoleRenderer() if fmt == "console" else structlog.processors.JSONRenderer()
    )
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            renderer,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelNamesMapping()[level_name]),
        # Looked up on every call, not captured once: test runners and the
        # Typer CLI runner swap sys.stderr and close the old one.
        logger_factory=_stderr_logger,
        cache_logger_on_first_use=False,
    )
    _configured = True


def _stderr_logger(*_args: Any) -> structlog.PrintLogger:
    return structlog.PrintLogger(sys.stderr)


@contextmanager
def bound(**context: Any) -> Iterator[None]:
    """Attach ``context`` (e.g. run_id, dataset) to every event inside the block."""
    tokens = structlog.contextvars.bind_contextvars(**context)
    try:
        yield
    finally:
        structlog.contextvars.reset_contextvars(**tokens)
