# Changelog

All notable changes to this project. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

Fixes and improvements from a full review of the project (67 findings).

### Fixed
- Incremental runs now re-read the processes behind recently signed or updated
  contracts, so a process that changes after its contract is signed is no
  longer missed. The nightly job also re-reads every process on Sundays.
- A full refresh that would delete more than 10 % of a table (an empty or
  truncated API answer) is refused instead of emptying the table.
- An older run can no longer overwrite rows loaded by a newer one.
- A retried extraction replaces the pages of the failed attempt instead of
  loading both.
- A load that fails can be retried without calling the API again (Airflow runs
  extraction and loading as separate tasks).
- A renamed or missing required column fails the run with the column's name
  instead of loading empty values.
- `fct_contratos` is rebuilt on every run instead of merged incrementally, so
  process data and discarded contracts are never stale.
- The "sanctioned supplier" flag only counts sanctions from the last 3 years.
- Contract splitting is detected with a rolling 30-day window, not calendar
  buckets.
- The supplier's time in SECOP is left empty during the first year of the
  window instead of looking like a new supplier.
- Scoring with no features empties the score table instead of keeping stale
  scores.
- Durations in weeks are parsed; numbers too long to be real are discarded.
- Consortia and public bodies registered under document types other than NIT
  are no longer treated as natural persons, and a natural person's name and
  document are removed from contract descriptions.
- Dates use Bogotá time everywhere.
- The committed test sample replaces every natural person with a stable
  pseudonym (`secop.privacy`); entities and companies stay real.

### Added
- Weekly retraining of the anomaly model, kept between nightly runs, with a
  model registry (`ml.model_registry`).
- Score weights and thresholds as dbt vars, published in `summary.json`.
- `dbt source freshness` on every run, shown on the data quality page.
- A smoke check before publishing (`secop check-export`): files present and a
  change in contracts within ±10 % of the live dashboard.
- An issue is opened when the nightly refresh fails, and the dashboard warns
  when its data is more than 36 hours old.
- Structured JSON logs with the run id and dataset on every line.
- Dashboard: lazy-loaded pages, retry on load errors, CSV and Parquet
  downloads, flags that link to their contracts, the model evaluation on the
  methodology page, a fully translated data quality page, and security headers.
- Tests for the cleaning macros, the CLI, the smoke check and the dashboard.
  The coverage gate is now 90 %.
- `.env.example`, a runbook, a data dictionary, architecture decision records
  and this changelog.

### Changed
- GitHub Actions are pinned by commit SHA and Docker images by digest;
  Dependabot keeps them current.
- The nightly job is split in two: the job that downloads data has a read-only
  token; only the publish job can write.
- The nightly schedule moved to 04:17 Bogotá time.
- Docker Compose requires the Airflow secrets (no default keys), adds
  healthchecks, and creates the Airflow pool that serialises raw-table loads.

## [0.1.0] - 2026-12-18

First release: extraction from datos.gov.co, dbt models with nine red flags,
Isolation Forest scoring, Airflow 3 DAGs, the nightly GitHub Actions refresh
and the dashboard at https://secop-riesgo.vercel.app.
