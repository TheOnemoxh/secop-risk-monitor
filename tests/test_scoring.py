from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from secop.scoring.model import FEATURES, TrainedModel, score, train


def synthetic(n: int, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    return pd.DataFrame(
        {
            "id_contrato": [f"N{i}" for i in range(n)],
            "log_valor": rng.normal(16.5, 1.0, n),
            "razon_mediana_categoria": rng.lognormal(0, 0.4, n),
            "oferentes": rng.integers(1, 6, n).astype(float),
            "dias_para_ofertar": rng.normal(10, 2, n),
            "duracion_dias": rng.normal(180, 40, n),
            "razon_adicion": rng.uniform(0, 0.2, n),
            "participacion_proveedor": rng.uniform(0, 0.1, n),
            "contratos_proveedor_entidad_anio": rng.integers(1, 4, n).astype(float),
            "antiguedad_proveedor_dias": rng.normal(900, 200, n),
        }
    )


@pytest.fixture(scope="module")
def data() -> tuple[pd.DataFrame, set[str]]:
    normal = synthetic(4000)
    odd = synthetic(40, seed=1)
    odd["id_contrato"] = [f"X{i}" for i in range(40)]
    odd["razon_mediana_categoria"] *= 60  # far above its category's median
    odd["razon_adicion"] = 1.5  # extended by 150 % of the original duration
    odd["participacion_proveedor"] = 0.8
    return pd.concat([normal, odd], ignore_index=True), set(odd["id_contrato"])


def test_injected_anomalies_rank_at_the_top(data: tuple[pd.DataFrame, set[str]]) -> None:
    frame, injected = data
    model = train(frame, n_estimators=100)
    scores = score(model, frame).sort_values("anomaly_score", ascending=False)
    top = set(scores.head(int(len(frame) * 0.02))["id_contrato"])
    recall = len(top & injected) / len(injected)
    assert recall >= 0.9


def test_explanations_name_the_deviating_features(data: tuple[pd.DataFrame, set[str]]) -> None:
    frame, _ = data
    model = train(frame, n_estimators=50)
    scored = score(model, frame).set_index("id_contrato")
    top = json.loads(scored.loc["X0", "top_features"])
    features = {e["feature"] for e in top}
    assert {"razon_mediana_categoria", "razon_adicion", "participacion_proveedor"} & features
    explanation = top[0]
    assert explanation["direction"] == "alto"
    assert explanation["label"]
    assert len(top) <= 3


def test_typical_contracts_get_few_or_no_explanations(data: tuple[pd.DataFrame, set[str]]) -> None:
    frame, _ = data
    model = train(frame, n_estimators=50)
    scored = score(model, frame)
    normal = scored[scored["id_contrato"].str.startswith("N")]
    assert normal["top_features"].map(lambda t: len(json.loads(t))).mean() < 2


def test_missing_values_and_small_samples() -> None:
    frame = synthetic(30)
    frame.loc[0, "oferentes"] = np.nan
    model = train(frame, n_estimators=10, sample=20)
    assert model.n_train == 20
    out = score(model, frame)
    assert len(out) == 30
    assert out["anomaly_score"].notna().all()


def test_save_and_load_roundtrip(tmp_path: Path) -> None:
    frame = synthetic(200)
    model = train(frame, n_estimators=10)
    path = tmp_path / "m" / "model.joblib"
    model.save(path)
    loaded = TrainedModel.load(path)
    assert loaded.version == model.version
    assert loaded.version.startswith("iforest-")
    assert set(loaded.medians) == set(FEATURES)
    pd.testing.assert_series_equal(
        score(model, frame)["anomaly_score"], score(loaded, frame)["anomaly_score"]
    )


def test_planted_anomaly_evaluation_reports_every_profile() -> None:
    from secop.scoring.evaluate import PROFILES, evaluate, to_markdown

    frame = synthetic(1500)
    result = evaluate(frame, seeds=(1,))
    assert result["planted_per_profile"] == 15
    assert [p["profile"] for p in result["profiles"]] == list(PROFILES)
    for p in result["profiles"]:
        assert 0 <= p["recall_top_1pct"] <= p["recall_top_5pct"] <= 1
        assert 0 <= p["median_percentile"] <= 100
    dominant = next(p for p in result["profiles"] if p["profile"] == "proveedor_dominante")
    assert dominant["recall_top_5pct"] >= 0.8
    table = to_markdown(result)
    assert table.count("\n") == len(PROFILES) + 1
    assert "In top 5 %" in table
