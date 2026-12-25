# SECOP Risk Monitor

[![CI](https://github.com/TheOnemoxh/secop-risk-monitor/actions/workflows/ci.yml/badge.svg)](https://github.com/TheOnemoxh/secop-risk-monitor/actions/workflows/ci.yml)
[![Nightly refresh](https://github.com/TheOnemoxh/secop-risk-monitor/actions/workflows/nightly.yml/badge.svg)](https://github.com/TheOnemoxh/secop-risk-monitor/actions/workflows/nightly.yml)

A data pipeline that turns Colombia's public procurement records (SECOP II, about
a million contracts a year) into **risk indicators** per contract, entity and
supplier, and publishes them as a static dashboard that refreshes every night.

**Live demo: [secop-riesgo.vercel.app](https://secop-riesgo.vercel.app)** (national data,
refreshed every night at about 04:20 Bogotá time).

**2.9 million contracts** · **9 red flags + an anomaly model** · **Airflow 3, dbt, PostgreSQL** ·
**66 Python tests (94 % coverage), 76 dbt tests** · **free to run: no servers, no secrets**

![Dashboard](docs/img/dashboard.gif)

> **Risk indicators are not accusations.** A red flag means a contract is unusual
> in a way an auditor would want to look at. Most have legitimate explanations.
> The dashboard says this on every page, and natural persons are never named.

## What it does

* **Extracts** three open datasets from datos.gov.co (Socrata SODA API):
  contracts, procurement processes, and fines and sanctions. Loads are
  incremental and idempotent.
* **Models** them with dbt in PostgreSQL: staging, cleaned and enriched
  contracts, **nine rule-based red flags**, and marts per contract, entity and
  supplier.
* **Scores** every contract with an **Isolation Forest**. Each score comes with
  the features that make that contract stand out.
* **Combines** both into a 0 to 100 risk score. Exports JSON and Parquet for a
  React dashboard (Spanish and English).
* **Orchestrates** it all with **Airflow 3**. Cosmos renders every dbt model and
  its tests as Airflow tasks. A GitHub Actions job runs the same code every night
  over the national data.

The first full load read **2.93 million contracts** (everything signed since
January 2024) in 26 minutes. A full nightly run, from snapshot restore to
publishing the dashboard, takes about 45 minutes on a standard GitHub runner.

## Architecture

```mermaid
flowchart LR
  subgraph datos.gov.co
    C[Contracts<br/>jbjy-vk9h]
    P[Processes<br/>p6dx-8zbt]
    S[Sanctions<br/>it5q-hg94]
  end
  C & P & S -->|SODA, keyset paging| L[(Landing zone<br/>Parquet)]
  L -->|COPY + upsert| R[(raw.*<br/>PostgreSQL 16)]
  R --> D[dbt: staging → intermediate<br/>→ 9 red flags → marts]
  D --> F[ml_features_contrato]
  F --> M[Isolation Forest<br/>scikit-learn]
  M --> K[(ml.contract_scores)]
  K --> RM[dbt: risk marts]
  D --> RM
  RM --> E[Export<br/>JSON + Parquet]
  E --> W[React dashboard<br/>static, Vercel]
  A{{Airflow 3 + Cosmos<br/>or GitHub Actions nightly}} -.runs.-> L & D & M & RM & E
```

| Layer | Tools |
|---|---|
| Extraction | Python 3.12, httpx, PyArrow, psycopg 3 |
| Warehouse | PostgreSQL 16 (`raw`, `staging`, `intermediate`, `marts`, `ml`, `meta`) |
| Transformation | dbt-core 1.12 (data tests, unit tests, source freshness) |
| Machine learning | scikit-learn Isolation Forest with robust-z explanations |
| Orchestration | Airflow 3.4 (API server, scheduler, DAG processor), Astronomer Cosmos |
| Dashboard | React 19, TypeScript, Vite, Recharts |
| Delivery | Docker Compose, GitHub Actions (CI and nightly refresh) |

## Airflow

![Airflow](docs/img/airflow.gif)

| DAG | Schedule (Bogotá) | What it does |
|---|---|---|
| `secop_daily` | 04:30 every day | Extract, then load, contracts and processes (a failed load retries from the landing zone without calling the API), dbt core models, scoring, risk marts, export |
| `secop_sanctions_weekly` | Monday 03:00 | Reload the sanctions register, then look up the contracts it names |
| `secop_monthly_backfill` | 3rd of the month | Re-read one whole month (default: the previous one) to catch late edits |

dbt runs in its own virtualenv inside the image, because its pins clash with
Airflow's. The dbt manifest is built into the image, so Cosmos renders the graph
without running `dbt ls` on every parse. Relationship tests that touch two
models run once both models exist.

## Getting started

Requirements: Docker. Nothing else is needed for the offline demo.

```bash
git clone https://github.com/TheOnemoxh/secop-risk-monitor && cd secop-risk-monitor
cp .env.example .env    # then set AIRFLOW_UID=$(id -u) and the two keys (openssl rand -hex 32)
docker compose up -d                                   # Airflow on http://localhost:8080
docker compose run --rm cli secop load-fixtures        # real sample data, no network needed
```

In the Airflow UI, trigger `secop_daily` with `{"skip_extract": true}` to run the
whole pipeline over the sample. Then `docker compose up dashboard` serves the
dashboard on http://localhost:5173 with the data that run exported.

To work against the live portal, trigger `secop_daily` without parameters. The
first run loads the whole analysis window. An optional
[Socrata app token](https://dev.socrata.com/docs/app-tokens.html) in
`SECOP_SOCRATA_APP_TOKEN` raises the rate limit.

Without Docker, with [uv](https://docs.astral.sh/uv/) and a local PostgreSQL:

```bash
uv sync
export SECOP_DATABASE_URL=postgresql://secop:secop@localhost:5432/secop
uv run secop load-fixtures        # or: uv run secop extract all
uv run secop run --skip-extract   # dbt build, scoring, risk marts, export
uv run secop evaluate             # planted-anomaly evaluation
```

## Data and incremental loading

The portal **replaces every dataset in full each night**, so Socrata's system
field `:updated_at` changes for every row and cannot drive an incremental load.
The extractor works on business dates instead:

* **Daily**: rows signed since the last successful run, plus rows whose
  `ultima_actualizacion` changed. The window reaches back at least 7 days, and
  3 days past the last success. Processes are re-read through the portfolios
  of those contracts, so a process that changes after signing is not missed,
  and the nightly job re-reads every process on Sundays.
* **Monthly backfill**: one calendar month at a time.
* **Paging**: keyset pagination on the business key (`id_contrato > last`), not
  `$offset`. It stays fast and stable at millions of rows.
* **Idempotent loads**: every page lands as Parquet with its raw JSON. Rows go
  into a staging table with `COPY`, then
  `INSERT … ON CONFLICT DO UPDATE WHERE payload IS DISTINCT`, and an older run
  never overwrites a newer one. Re-running a day changes nothing, and every run
  is logged in `meta.extract_runs` with inserted, updated, unchanged and deleted
  counts and, on failure, an error class.
* **Guards**: a required column that disappears upstream fails the run by name,
  and a full refresh that would delete more than 10 % of a table is refused.
* **Sanctions** have no business key. They are keyed by a content hash and
  reloaded in full, and rows that disappear upstream are deleted. A sanction
  counts against a supplier for 3 years.

Two findings from the real data shaped the model:

* The sanctions register identifies suppliers by an internal platform code that
  matches **nothing** in the contracts dataset. The first national run raised
  zero "sanctioned supplier" flags. Each sanction does name the contract it
  punished, so a lookup dataset fetches those contracts (often from before the
  analysis window) to learn who the supplier is.
* One contract was recorded with a value above 1,000 trillion pesos, more than
  the whole national budget. Contracts above 100 trillion pesos are now set
  aside with a reason, and the dashboard's data quality page counts them.

## Risk model

### Nine red flags (dbt, SQL)

| Flag | Severity | Rule |
|---|---|---|
| Single bidder | high | Competitive tender awarded with one bid |
| Sanctioned supplier | high | Supplier had a published fine or penalty clause in the 3 years before signing |
| Outlier value | high | Above the 99th percentile of its UNSPSC family and method, robust z > 3.5 |
| Possible contract splitting | medium | 3+ direct or minimum-value contracts, same entity, supplier and family, within any rolling 30 days |
| Disproportionate extension | medium | Days added exceed 50 % of the original duration |
| Very short bidding window | medium | Under 5 days from publication to bid deadline in a tender |
| Supplier concentration | medium | One supplier gets over 30 % of an entity's yearly spend (entities with 10+ contracts) |
| Direct award during election restrictions | low | Direct award inside the 2026 *Ley de Garantías* period |
| Inconsistent dates | low | Signed before the tender was published, or ends before it starts |

Every flag has a dbt unit test with hand-built rows for the edge cases (for
example: a sanction after the signing date does not count, and neither does one
the administrator never published).

### Anomaly score (Python)

An Isolation Forest (200 trees, trained on up to 200,000 contracts) over nine
numeric features: value, value against its category median, bidders, bid
window, duration, extension ratio, the supplier's share of the entity's spend,
contracts per supplier and entity per year, and how long the supplier has been
in SECOP (left empty during the first year of the window, when it cannot be
known). Bidders and bid window only exist for tenders. Elsewhere they are
imputed with the median, so a direct award does not read as "zero bidders,
zero days". Whether the supplier is a person is **deliberately not a feature**.

Each score lists up to three features with a robust z-score of at least 2. The
dashboard shows them as "why this contract stands out".

The model is retrained once a week, or sooner if its features change, and kept
between nightly runs. Every version is recorded in `ml.model_registry` with its
training size, scikit-learn version and score distribution.

### Combined score

```
score = 0.7 × min(flag points, 100) + 30 × anomaly percentile     (0 to 100)
level = high ≥ 50, medium ≥ 30
```

The weights and thresholds are dbt vars (`dbt_project.yml`), and the export
publishes them, so the methodology page always shows the values in use.

The model alone can add at most 30 points, so it can raise a contract to
medium but never to high. High always needs at least one rule a person can
check. On the national data (2.9 million contracts), 1.0 % are high risk and
5.2 % medium.

### Evaluation

There are no labels: nobody publishes a list of irregular contracts. So the
evaluation plants them. It copies real contracts, distorts each copy in one of
the ways the red flags describe, retrains on the mixture, and measures where
the copies rank. Each profile is planted alone at 1 % of the data and averaged
over three seeds. A random ranking would put 5 % of them in the top 5 %.

<!-- evaluation:start -->
Measured by the nightly job on a random sample of 200,000 national contracts
(2,000 planted copies per profile):

| Planted pattern | In top 1 % | In top 5 % | Median percentile |
|---|---|---|---|
| Value 30x its category median | 4% | 26% | 93.1 |
| Extended by 200 % of the original term | 4% | 20% | 92.5 |
| Supplier with 90 % of the entity's spend, 40 contracts a year | 62% | 100% | 99.2 |
| First-day supplier winning a contract 10x the median | 4% | 17% | 89.8 |
| Competitive tender, half a day to bid, one bidder | 1% | 6% | 82.0 |
<!-- evaluation:end -->

What this shows: the model reliably surfaces patterns that are extreme on
several features at once (dominant suppliers), and ranks every planted pattern
well above average (median percentile 82 to 99). It is weak at spotting a
pattern that shows up in one or two features, like a rushed tender. That is
why the score is a hybrid. The rules catch each known pattern exactly, and the
model adds weight to contracts that are unusual in ways nobody wrote a rule for.

Two changes came straight out of this evaluation (run on the test sample).
Imputing tender-only features
instead of filling them with zero, and dropping the two binary context features,
moved the median percentile of four of the five profiles up by 4 to 10 points.

## Privacy

Most SECOP II contracts go to natural persons, mostly individual service
contracts (85 % of the test sample). The pipeline:

* decides who is a person from the document type, the NIT's shape and the
  name: a cédula is always a person, a company NIT is not, and any other type
  is a person unless the name is clearly an organisation (consorcio, S.A.S.,
  municipio…). Unclear cases are masked;
* never exports a natural person's name: it shows "Persona natural" instead,
  and removes the name and document from contract descriptions;
* masks every person's document number (`••••123`);
* keeps people out of the supplier rankings;
* does not extract bank accounts, supervisors or legal representatives at all.

A test runs the whole pipeline over the real sample and fails if any person's
document number or full name appears anywhere in the exported files, Parquet
included. See [ADR 0005](docs/adr/0005-masking-natural-persons.md).

## Testing and CI

| Suite | What it covers |
|---|---|
| pytest (66 tests, 94 % coverage, gate at 90 %) | SODA client (retries, paging, quoting), planning, idempotent loads and their guards, retries, schema drift, snapshot and restore, model and evaluation, the CLI, the pre-publish check, and an end-to-end run through the CLI on the real sample |
| dbt (76 tests) | Data tests on every layer, source freshness, unit tests for every red flag, and edge cases for every cleaning macro |
| Airflow | Every DAG imports, has retries and no cycles, and the task order is right; the built image parses the DAGs |
| Dashboard | Vitest and Testing Library: formatting, filtering, CSV export, the contract drawer, privacy, retry, the stale-data banner, methodology and quality pages |
| Lint and types | Ruff, mypy (strict), SQLFluff, ESLint, `tsc` |
| Security | pip-audit, npm audit, Trivy (repository and image); actions pinned by SHA and images by digest, kept current by Dependabot |

The test sample is real data with made-up people: every contract signed since
2024 in three departments (Guaviare, Guainía and Vaupés, about 5,100 contracts),
with their processes and every sanction. Entities and companies are real;
every natural person is replaced by a stable pseudonym (fake name and ID)
before the sample is written, so joins and all nine red flags still work and
the repository holds no one's personal data. A workflow downloads it again
whenever the extractor changes.

## Nightly refresh and dashboard

`.github/workflows/nightly.yml` runs the pipeline every night on a throwaway
PostgreSQL inside the GitHub runner. It needs no servers and no secrets:

1. restore yesterday's landing snapshot and the trained model from the Actions cache;
2. extract only what changed;
3. compact the snapshot and cache it for tomorrow;
4. dbt build, score, build the risk marts, evaluate the model on a national sample;
5. export, then smoke check the export against the live dashboard (contracts
   within ±10 %);
6. build the dashboard; a separate job, the only one with write access,
   force-pushes it to the `demo-data` branch, which Vercel serves as a static
   site at [secop-riesgo.vercel.app](https://secop-riesgo.vercel.app).

If any step fails, nothing is published, the dashboard keeps the previous
day's data (and says so once it is more than 36 hours old), and an issue is
opened. The [runbook](docs/runbook.md) says what to do for each failure.

## Project layout

```
src/secop/          extraction, loading, scoring, export, CLI (`secop --help`)
dbt/                staging, intermediate, flags, marts, seeds, macros, tests
airflow/            Dockerfile and DAGs
dashboard/          React app (reads JSON from public/data)
tests/              pytest suites and the real-data sample
docs/               runbook, data dictionary, ADRs, evaluation results, images
```

## What was hard

* **No incremental signal.** The portal republishes every dataset in full each
  night, so "what changed" had to be rebuilt from business dates, and processes
  from the contracts that point to them.
* **Joins that do not exist.** Sanctions name suppliers by an internal code that
  matches nothing else; the link had to go through the sanctioned contract.
* **Dirty identities.** Document types are often wrong, consortia use odd
  types, and people register companies under their own names. Deciding who is
  a natural person, safely, took a rule, a list of organisation markers, and a
  test that scans every exported byte.
* **Free infrastructure.** Three million contracts, dbt and a model on a
  standard GitHub runner in under an hour, with state carried between runs in
  the Actions cache.

## Design decisions

The longer versions are in [docs/adr](docs/adr/).

* **Separate extract and load.** Every page lands as Parquet first, so a failed
  load is retried from disk and never hits the API twice.
* **Plain functions, several runners.** The Airflow tasks, the CLI and the
  nightly job all call the same `secop.pipeline` functions, so one code path
  gets tested.
* **Raw JSON kept in `raw`.** Staging parses it. A cleaning rule can change
  without re-downloading anything.
* **Static dashboard.** All the data the dashboard needs is a few megabytes of
  JSON, so there is no API to run or secure. Vercel's free tier serves it.
* **Departments as a ranked bar chart, not a map.** It is easier to compare 33
  values on a bar chart, and it needs no geometry files.

## Data source and license

Data: [SECOP II](https://www.colombiacompra.gov.co/) via
[datos.gov.co](https://www.datos.gov.co/), published by Colombia Compra Eficiente
as open data. Code: MIT.
