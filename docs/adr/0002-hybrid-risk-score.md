# 0002. A hybrid score where rules dominate the model

**Status:** accepted (2026-12-17)

## Context

Nobody publishes labelled irregular contracts, so a supervised model is not
possible. Rules from the procurement literature (Open Contracting red flags)
are explainable but only catch known patterns. An unsupervised model finds the
unusual, but "unusual" alone is a weak reason to look at a contract.

## Decision

`score = 0.7 × min(flag points, 100) + 30 × anomaly percentile`, high from 50
and medium from 30. The weights and thresholds are dbt vars, and the export
publishes them so the dashboard never restates them by hand.

The model (Isolation Forest) can add at most 30 points: it can raise a contract
to medium but never to high. Every high-risk contract has at least one rule a
person can check. The model is evaluated with planted anomalies and retrained
weekly.

## Consequences

The ranking is defensible contract by contract. Patterns no rule describes
only ever reach medium, which is the intended trade-off.
