# Contributing

## Setup

```bash
uv sync                      # Python 3.12, dev tools and dbt
cd dashboard && npm ci       # dashboard
```

Tests that need PostgreSQL use `TEST_DATABASE_URL`
(default `postgresql://secop:secop@localhost:5432/secop_test`) and are skipped
when it is not reachable. `docker compose up -d warehouse` gives you one.

## Before opening a pull request

```bash
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run sqlfluff lint dbt/models dbt/tests
uv run pytest --cov --cov-fail-under=90
cd dashboard && npm run lint && npm run typecheck && npm test && npm run build
```

CI runs the same commands, plus the Airflow DAG tests, an image build and the
security scans.

## Conventions

* **One code path.** Airflow tasks, the CLI and the nightly job call the
  functions in `secop.pipeline`. Add behaviour there, not in a DAG.
* **dbt.** Staging parses the raw JSON with the macros in
  `dbt/macros/cleaning.sql`; add an edge case to `dbt/tests/macro_cases.sql`
  when you change one. Every red flag has a unit test.
* **Language.** Code, comments and docs in English; the dashboard and model
  names are in Spanish, like the source data. Say "risk indicator", never
  "corruption".
* **Privacy.** Never export a natural person's name or document. The end-to-end
  test checks every exported file.
* **Decisions.** A choice that shapes the design gets a short record in
  `docs/adr/`.
* **Changes.** Add a line to `CHANGELOG.md` under *Unreleased*.
