"""Minimal client for the Socrata SODA API that serves datos.gov.co.

Rows are read with *keyset pagination* on the dataset's business key
(``WHERE key > last ORDER BY key``) instead of ``$offset``. The portal rebuilds
its datasets every night, which renumbers the system ``:id``; the business key
survives that, and a page costs the same wherever it sits.
"""

from __future__ import annotations

import time
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Any

import httpx
import structlog

log = structlog.get_logger(__name__)

RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class SodaError(RuntimeError):
    """The API answered with an error we should not retry."""


@dataclass(frozen=True)
class Cursor:
    """Position after the last row read: the last business key seen."""

    key_field: str
    last_key: str

    def where(self) -> str:
        return f"{self.key_field} > {soql_str(self.last_key)}"


def soql_str(value: str) -> str:
    """A SoQL string literal. Every value that ends up inside a query goes through here."""
    return "'" + value.replace("'", "''") + "'"


def soql_in(values: Iterable[str]) -> str:
    """A parenthesised SoQL list of string literals, for ``field in (...)``."""
    return "(" + ", ".join(soql_str(v) for v in values) + ")"


class SodaClient:
    def __init__(
        self,
        base_url: str,
        *,
        app_token: str | None = None,
        timeout_s: float = 120.0,
        max_retries: int = 5,
        backoff_s: float = 1.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        headers = {"Accept": "application/json", "User-Agent": "secop-pipeline/0.1"}
        if app_token:
            headers["X-App-Token"] = app_token
        self._http = httpx.Client(base_url=base_url, headers=headers, timeout=timeout_s, transport=transport)
        self._max_retries = max_retries
        self._backoff_s = backoff_s

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> SodaClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def query(self, dataset_id: str, params: dict[str, str]) -> list[dict[str, Any]]:
        """Run one SoQL query, retrying throttling and server errors with backoff."""
        url = f"/resource/{dataset_id}.json"
        for attempt in range(self._max_retries + 1):
            try:
                resp = self._http.get(url, params=params)
            except httpx.TransportError as exc:
                if attempt == self._max_retries:
                    raise SodaError(f"network error on {dataset_id}: {exc}") from exc
                self._sleep(attempt, None)
                continue
            if resp.status_code == 200:
                data = resp.json()
                if not isinstance(data, list):
                    raise SodaError(f"unexpected payload from {dataset_id}: {type(data).__name__}")
                return data
            if resp.status_code in RETRYABLE_STATUS and attempt < self._max_retries:
                log.warning("soda.retry", dataset=dataset_id, status=resp.status_code, attempt=attempt)
                self._sleep(attempt, resp.headers.get("Retry-After"))
                continue
            raise SodaError(f"{dataset_id} answered {resp.status_code}: {resp.text[:300]}")
        raise SodaError(f"{dataset_id}: retries exhausted")  # pragma: no cover

    def _sleep(self, attempt: int, retry_after: str | None) -> None:
        delay = self._backoff_s * (2**attempt)
        if retry_after and retry_after.isdigit():
            delay = max(delay, float(retry_after))
        time.sleep(delay)

    def iter_pages(
        self,
        dataset_id: str,
        *,
        key_field: str,
        select: str = "*",
        where: str | None = None,
        since: Cursor | None = None,
        page_size: int = 50_000,
        max_rows: int | None = None,
    ) -> Iterator[tuple[list[dict[str, Any]], Cursor]]:
        """Yield ``(rows, cursor)`` pages ordered by ``key_field``.

        The cursor returned with a page points after its last row; pass it back
        as ``since`` to resume.
        """
        cursor = since
        read = 0
        while True:
            limit = page_size if max_rows is None else min(page_size, max_rows - read)
            if limit <= 0:
                return
            clauses = [
                c for c in (f"{key_field} IS NOT NULL", where, cursor.where() if cursor else None) if c
            ]
            params = {"$select": select, "$order": f"{key_field} ASC", "$limit": str(limit)}
            if clauses:
                params["$where"] = " AND ".join(f"({c})" for c in clauses)
            rows = self.query(dataset_id, params)
            if not rows:
                return
            last_key = rows[-1].get(key_field)
            if last_key is None:
                raise SodaError(f"{dataset_id}: row without {key_field}; cannot page by key")
            cursor = Cursor(key_field=key_field, last_key=str(last_key))
            read += len(rows)
            log.info("soda.page", dataset=dataset_id, rows=len(rows), total=read)
            yield rows, cursor
            if len(rows) < limit:
                return
