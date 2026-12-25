"""Isolation Forest over per-contract features, with per-contract explanations.

The model has no labels to learn from (nobody publishes a list of corrupt
contracts), so it ranks contracts by how easy they are to isolate from the rest.
Each score comes with the three features that deviate most from the typical
contract, measured as robust z-scores, so a reviewer can see *why* it stands out.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import IsolationForest
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import RobustScaler

FEATURES: tuple[str, ...] = (
    "log_valor",
    "razon_mediana_categoria",
    "oferentes",
    "dias_para_ofertar",
    "duracion_dias",
    "razon_adicion",
    "participacion_proveedor",
    "contratos_proveedor_entidad_anio",
    "antiguedad_proveedor_dias",
)
# es_competitiva and es_persona_natural stay out on purpose: they are context,
# not deviations. In the planted-anomaly evaluation they only added noise, and a
# model should not rank a contract higher because the supplier is a person.

FEATURE_LABELS: dict[str, str] = {
    "log_valor": "Valor del contrato",
    "razon_mediana_categoria": "Valor frente a la mediana de su categoría",
    "oferentes": "Número de oferentes",
    "dias_para_ofertar": "Días para presentar ofertas",
    "duracion_dias": "Duración",
    "razon_adicion": "Días adicionados frente a la duración",
    "participacion_proveedor": "Participación del proveedor en la entidad",
    "contratos_proveedor_entidad_anio": "Contratos del proveedor con la entidad en el año",
    "antiguedad_proveedor_dias": "Antigüedad del proveedor en SECOP",
}

# Heavy-tailed features are compared on a log scale.
LOG1P: tuple[str, ...] = (
    "razon_mediana_categoria",
    "duracion_dias",
    "contratos_proveedor_entidad_anio",
    "antiguedad_proveedor_dias",
)

TRAIN_SAMPLE = 200_000
RANDOM_STATE = 42
# Only deviations of at least two robust standard deviations explain a score:
# with nine features, a lower bar would flag noise on almost every contract.
MIN_EXPLAINED_Z = 2.0
# A saved model is reused for this long; scores stay comparable day to day and a
# contract's level only moves when its own data (or its peers') changes.
MAX_MODEL_AGE_DAYS = 7


@dataclass
class TrainedModel:
    pipeline: Pipeline
    medians: dict[str, float]
    scales: dict[str, float]
    version: str
    trained_at: datetime
    n_train: int
    fill: dict[str, float] = field(default_factory=dict)
    sklearn_version: str = sklearn.__version__

    def is_stale(self, now: datetime | None = None) -> bool:
        age = (now or datetime.now(UTC)) - self.trained_at
        return age.days >= MAX_MODEL_AGE_DAYS or self.sklearn_version != sklearn.__version__

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, path)

    @staticmethod
    def load(path: Path) -> TrainedModel:
        model: TrainedModel = joblib.load(path)
        return model


def fill_values(frame: pd.DataFrame) -> dict[str, float]:
    """Medians of the observed values. A missing bid window or bidder count means
    "not a tender", not zero: filling with 0 would make every direct award look
    like a one-bidder tender closed the same day."""
    x = frame.loc[:, list(FEATURES)].astype(float)
    return {str(c): float(v) if pd.notna(v) else 0.0 for c, v in x.median().items()}


def prepare(frame: pd.DataFrame, fill: dict[str, float] | None = None) -> pd.DataFrame:
    x = frame.loc[:, list(FEATURES)].astype(float).fillna(fill or 0.0)
    for col in LOG1P:
        x[col] = np.log1p(x[col].clip(lower=0))
    return x


def train(features: pd.DataFrame, *, n_estimators: int = 200, sample: int = TRAIN_SAMPLE) -> TrainedModel:
    fill = fill_values(features)
    x = prepare(features, fill)
    train_x = x.sample(n=min(sample, len(x)), random_state=RANDOM_STATE) if len(x) > sample else x
    pipeline = Pipeline(
        [
            ("scale", RobustScaler()),
            (
                "forest",
                IsolationForest(
                    n_estimators=n_estimators,
                    max_samples=min(256, len(train_x)),
                    contamination="auto",
                    random_state=RANDOM_STATE,
                    n_jobs=-1,
                ),
            ),
        ]
    )
    pipeline.fit(train_x)
    medians = {c: float(train_x[c].median()) for c in FEATURES}
    # MAD scaled to be comparable to a standard deviation; fall back to the IQR
    # and then to 1 for near-constant features.
    scales: dict[str, float] = {}
    for c in FEATURES:
        mad = float((train_x[c] - medians[c]).abs().median()) * 1.4826
        iqr = float(train_x[c].quantile(0.75) - train_x[c].quantile(0.25))
        scales[c] = mad or iqr / 1.349 or 1.0
    # The version names the code, the library and the exact training rows, so two
    # different models never share a version.
    params = {
        "features": FEATURES,
        "n_estimators": n_estimators,
        "n": len(train_x),
        "sklearn": sklearn.__version__,
        "rows": int(pd.util.hash_pandas_object(train_x, index=False).sum()),
    }
    digest = hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()[:8]
    now = datetime.now(UTC)
    return TrainedModel(
        pipeline=pipeline,
        medians=medians,
        scales=scales,
        version=f"iforest-{now:%Y%m%d}-{digest}",
        trained_at=now,
        n_train=len(train_x),
        fill=fill,
    )


def score(
    model: TrainedModel, features: pd.DataFrame, *, top_k: int = 3, explain: bool = True
) -> pd.DataFrame:
    """Return ``id_contrato``, ``anomaly_score`` (higher = more unusual) and
    ``top_features``: a JSON array (as text) of the features that deviate most.

    The explanation is built column-wise with NumPy/pandas string operations, not
    a Python loop per contract: millions of rows take seconds.
    """
    x = prepare(features, model.fill)
    # score_samples is higher for normal points; flip it so higher means riskier.
    raw = -model.pipeline.score_samples(x)
    out = pd.DataFrame({"id_contrato": features["id_contrato"].to_numpy(), "anomaly_score": raw})
    if not explain:
        return out
    med = np.array([model.medians[c] for c in FEATURES])
    scl = np.array([model.scales[c] for c in FEATURES])
    zv = (x.to_numpy() - med) / scl
    order = np.argsort(-np.abs(zv), axis=1)[:, :top_k]
    names = np.array(FEATURES, dtype=object)
    labels = np.array([json.dumps(FEATURE_LABELS[c], ensure_ascii=False) for c in FEATURES], dtype=object)
    parts: list[pd.Series] = []
    for k in range(order.shape[1]):
        idx = order[:, k]
        z = zv[np.arange(len(zv)), idx]
        keep = np.abs(z) >= MIN_EXPLAINED_Z
        item = (
            '{"feature": "'
            + pd.Series(names[idx], dtype=str)
            + '", "label": '
            + pd.Series(labels[idx], dtype=str)
            + ', "z": '
            + pd.Series(np.round(z, 2).astype(str), dtype=str)
            + ', "direction": "'
            + pd.Series(np.where(z > 0, "alto", "bajo"), dtype=str)
            + '"}'
        )
        parts.append(item.where(keep, ""))
    # Sorted by |z|, so the kept items are always a prefix: join without a row loop.
    joined = parts[0] if parts else pd.Series([""] * len(out))
    for part in parts[1:]:
        joined = joined + np.where(part != "", ", ", "") + part
    out["top_features"] = ("[" + joined + "]").to_numpy()
    return out
