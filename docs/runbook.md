# Runbook

What to do when something goes wrong. The dashboard never shows half a run:
if any step fails, nothing is published and yesterday's data stays live.

## The nightly refresh failed

You find out from the **"Nightly refresh failed"** issue (opened or commented on
by the `notify` job) or from the yellow banner on the dashboard, which appears
when the data is more than 36 hours old.

1. Open the run linked in the issue and find the failed step.
2. Check `meta.extract_runs` in the run summary: `error_kind` says what class
   of failure it was.

| Failed step / `error_kind` | Usual cause | What to do |
|---|---|---|
| Extract, `network` or `api_5xx` | datos.gov.co was down or slow | Re-run the workflow (Actions → Nightly refresh → Run workflow). Nothing to fix. |
| Extract, `api_4xx` | A column was renamed or removed upstream, or the query is malformed | Read the error in the log. Fix `datasets.py`, then run once with `mode: full`. |
| Load, `load_check` | The API returned far fewer rows than the warehouse holds (more than 10 % fewer on a full refresh), or a required column vanished (`missing_columns`) | Do **not** force it. Check the dataset page on datos.gov.co. If the drop is real (the portal purged rows), run once with `mode: full`. |
| Transform (dbt) | A data test failed on new data | The dbt output names the test and the failing rows. Fix the model or the test; never delete the test to get green. |
| Smoke check | Contracts moved more than ±10 % against the live dashboard | Usually an upstream problem. If the change is real (for example the analysis window moved), re-run manually with a larger `max_change`. |
| Publish | The token could not push `demo-data` | Check Settings → Actions → Workflow permissions. |

3. When the next run succeeds, close the issue.

## Re-run a day or a month

* A failed night: re-run the workflow. Extraction is idempotent, and the
  incremental window reaches back at least 7 days, so a missed night is
  recovered automatically by the next one.
* Late edits to an old month (Airflow): trigger `secop_monthly_backfill` with
  `{"month": "2025-03"}`. With the CLI: `secop extract contratos --mode window --month 2025-03`.
* Everything from scratch: run the workflow with `mode: full`. About 30 minutes
  of extraction for the whole window.

## A load failed in Airflow

Extraction and loading are separate tasks. Clearing a failed `load_*` task
re-reads the Parquet pages already in the landing zone; it never calls the API
again. Clearing an `extract_*` task re-downloads that dataset for the same run
and replaces that run's pages.

## The model looks wrong

The model is retrained weekly (or when its features change) and every version
is recorded in `ml.model_registry` with its training size, scikit-learn version
and score distribution. To force a retrain: `secop score --retrain`. To keep
the current one: `secop score --reuse-model`.

## Roll back the dashboard

Every publish is a separate, immutable Vercel deployment. In the Vercel project,
open Deployments, pick the last good one and choose **Promote to Production**.
The next successful nightly run replaces it again.

## Secrets

The nightly job needs none (it reads open data). Locally, `.env` holds the
Airflow keys (see `.env.example`); never commit it.
