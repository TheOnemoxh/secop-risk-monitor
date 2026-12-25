# 0001. Incremental loads by business date and keyset paging

**Status:** accepted (2026-12-17)

## Context

datos.gov.co republishes every SECOP dataset in full each night, so the Socrata
system field `:updated_at` changes for every row and cannot tell what changed.
The contracts dataset has about three million rows in the analysis window, and
`$offset` paging gets slower and less stable as the offset grows.

## Decision

* Read by business dates: contracts signed since the last success, plus rows
  whose `ultima_actualizacion` changed, with a lookback of at least 7 days.
* Processes are re-read through the portfolios of recently signed or updated
  contracts, plus a full re-read every Sunday.
* Page by the business key (`id_contrato > last`), never by offset.
* Land every page as Parquet first; load with `COPY` and an upsert that only
  touches rows whose payload changed and never lets an older run overwrite a
  newer one.
* Sanctions have no key: re-read in full, keyed by a content hash; a reload
  that would delete more than 10 % of the rows is refused.

## Consequences

Re-running any day is safe and cheap. A row edited upstream without changing
either date is only caught by the monthly backfill or the Sunday re-read; the
runbook documents a full reload for anything else.
