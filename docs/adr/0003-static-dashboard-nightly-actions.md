# 0003. A static dashboard refreshed by a nightly GitHub Actions job

**Status:** accepted (2026-12-17)

## Context

The demo must run for free, with no server to patch and no database to expose.
Everything the dashboard needs fits in a few megabytes of JSON.

## Decision

A GitHub Actions job runs the same `secop.pipeline` functions as Airflow on an
ephemeral PostgreSQL every night, smoke checks the export, and force-pushes the
built site to the `demo-data` branch, which Vercel serves as static files. The
job that downloads data and runs third-party code has a read-only token; a
separate job with write access only publishes the built artifact.

## Consequences

No secrets and no running costs. The landing snapshot and the model survive
between runs in the Actions cache (evicted after 7 days unused, after which a
run reloads in full). Airflow remains the reference deployment for a real
environment; the nightly job is its free stand-in.
