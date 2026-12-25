"""Read features from the warehouse, train, score and write ``ml.contract_scores``."""

from __future__ import annotations

import io
from datetime import UTC, datetime
from typing import Any

import pandas as pd
import psycopg
import structlog

from secop import warehouse
from secop.config import Settings
from secop.scoring.model import FEATURES, TrainedModel, score, train

REGISTRY_SQL = """
CREATE TABLE IF NOT EXISTS ml.model_registry (
    model_version   text PRIMARY KEY,
    trained_at      timestamptz NOT NULL,
    n_train         integer NOT NULL,
    sklearn_version text NOT NULL,
    features        text NOT NULL,
    last_used_at    timestamptz NOT NULL,
    n_scored        integer NOT NULL
);
"""

log = structlog.get_logger(__name__)

FEATURES_SQL = "SELECT id_contrato, {cols} FROM marts.ml_features_contrato"


def read_features(conn: psycopg.Connection[Any]) -> pd.DataFrame:
    """Stream the features with COPY into one CSV buffer and parse it once with
    pandas: no list of millions of Python tuples in between."""
    buf = io.BytesIO()
    query = FEATURES_SQL.format(cols=", ".join(FEATURES))
    with conn.cursor() as cur, cur.copy(f"COPY ({query}) TO STDOUT WITH (FORMAT csv, HEADER true)") as copy:
        for chunk in copy:
            buf.write(chunk)
    buf.seek(0)
    dtypes: dict[str, Any] = {"id_contrato": str} | dict.fromkeys(FEATURES, "float64")
    return pd.read_csv(buf, dtype=dtypes)


def write_scores(conn: psycopg.Connection[Any], scores: pd.DataFrame, version: str) -> int:
    scored_at = datetime.now(UTC)
    with conn.cursor() as cur:
        cur.execute("TRUNCATE ml.contract_scores")
        with cur.copy(
            "COPY ml.contract_scores (id_contrato, anomaly_score, top_features, model_version, scored_at) "
            "FROM STDIN"
        ) as copy:
            ids: list[str] = scores["id_contrato"].tolist()
            values: list[float] = scores["anomaly_score"].astype(float).tolist()
            features: list[str] = scores["top_features"].tolist()
            for id_contrato, value, top in zip(ids, values, features, strict=True):
                copy.write_row((id_contrato, value, top, version, scored_at))
    conn.commit()
    return len(scores)


def register(conn: psycopg.Connection[Any], model: TrainedModel, n_scored: int) -> None:
    with conn.cursor() as cur:
        cur.execute(REGISTRY_SQL)
        cur.execute(
            """
            INSERT INTO ml.model_registry
                   (model_version, trained_at, n_train, sklearn_version, features, last_used_at, n_scored)
            VALUES (%s, %s, %s, %s, %s, now(), %s)
            ON CONFLICT (model_version) DO UPDATE
               SET last_used_at = now(), n_scored = EXCLUDED.n_scored
            """,
            (
                model.version,
                model.trained_at,
                model.n_train,
                model.sklearn_version,
                ",".join(FEATURES),
                n_scored,
            ),
        )
    conn.commit()


def run(settings: Settings, *, retrain: bool | None = None) -> dict[str, Any]:
    """Score every contract.

    ``retrain=None`` (the default) reuses the saved model while it is younger
    than a week and was trained on the same features; ``True``/``False`` force it.
    """
    path = settings.model_dir / "isolation_forest.joblib"
    with warehouse.connect(settings.database_url) as conn:
        warehouse.bootstrap(conn, [])
        features = read_features(conn)
        if features.empty:
            # Never leave yesterday's scores next to today's contracts.
            conn.execute("TRUNCATE ml.contract_scores")
            conn.commit()
            log.warning("scoring.no_features")
            return {"scored": 0}
        saved = TrainedModel.load(path) if path.exists() else None
        if saved is not None and tuple(saved.medians) != FEATURES:
            saved = None  # trained on another feature set
        if retrain is True or saved is None or (retrain is None and saved.is_stale()):
            model = train(features)
            model.save(path)
            trained = True
        else:
            model, trained = saved, False
        scores = score(model, features)
        n = write_scores(conn, scores, model.version)
        register(conn, model, n)
    log.info("scoring.done", scored=n, model=model.version, retrained=trained)
    return {"scored": n, "model_version": model.version, "n_train": model.n_train, "retrained": trained}
