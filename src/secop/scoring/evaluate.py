"""How well does the unsupervised model surface what a reviewer would call odd?

There are no labels, so we plant them: copy real contracts, distort each copy in
one of the ways the red flags describe, mix them back in, retrain on the mixture
and measure how many of the planted contracts land in the top of the ranking.
Random ranking would put ``k`` percent of them in the top ``k`` percent.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np
import pandas as pd

from secop.scoring.model import RANDOM_STATE, score, train

Distortion = Callable[[pd.DataFrame], pd.DataFrame]


def _overprice(df: pd.DataFrame) -> pd.DataFrame:
    df["razon_mediana_categoria"] = df["razon_mediana_categoria"].clip(lower=1) * 30
    df["log_valor"] = df["log_valor"] + np.log(30)
    return df


def _extension(df: pd.DataFrame) -> pd.DataFrame:
    df["razon_adicion"] = 2.0
    return df


def _dominant_supplier(df: pd.DataFrame) -> pd.DataFrame:
    df["participacion_proveedor"] = 0.9
    df["contratos_proveedor_entidad_anio"] = 40
    return df


def _new_supplier_big_contract(df: pd.DataFrame) -> pd.DataFrame:
    df["antiguedad_proveedor_dias"] = 0
    df["razon_mediana_categoria"] = df["razon_mediana_categoria"].clip(lower=1) * 10
    df["log_valor"] = df["log_valor"] + np.log(10)
    return df


def _rushed_tender(df: pd.DataFrame) -> pd.DataFrame:
    df["es_competitiva"] = 1
    df["dias_para_ofertar"] = 0.5
    df["oferentes"] = 1
    return df


PROFILES: dict[str, tuple[str, Distortion]] = {
    "sobrecosto": ("Value 30x its category median", _overprice),
    "prorroga": ("Extended by 200 % of the original term", _extension),
    "proveedor_dominante": (
        "Supplier with 90 % of the entity's spend, 40 contracts a year",
        _dominant_supplier,
    ),
    "proveedor_nuevo": ("First-day supplier winning a contract 10x the median", _new_supplier_big_contract),
    "licitacion_express": ("Competitive tender, half a day to bid, one bidder", _rushed_tender),
}


def _plant(features: pd.DataFrame, name: str, distort: Distortion, n: int, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    sample = features.iloc[rng.choice(len(features), n, replace=False)].copy()
    sample = distort(sample.astype({c: float for c in sample.columns if c != "id_contrato"}))
    sample["id_contrato"] = [f"PLANTED-{name}-{i}" for i in range(n)]
    return sample


def evaluate(
    features: pd.DataFrame,
    *,
    share: float = 0.01,
    top: tuple[float, ...] = (0.01, 0.05),
    seeds: tuple[int, ...] = (RANDOM_STATE, 7, 2024),
) -> dict[str, Any]:
    """For each profile on its own, plant ``share`` of the rows, retrain on the
    mixture and report recall at each ``top`` fraction, averaged over ``seeds``."""
    n_each = max(5, int(len(features) * share))
    result: dict[str, Any] = {
        "contracts": len(features),
        "planted_per_profile": n_each,
        "seeds": list(seeds),
        "profiles": [],
    }
    for name, (description, distort) in PROFILES.items():
        recalls: dict[float, list[float]] = {k: [] for k in top}
        percentiles: list[float] = []
        for seed in seeds:
            planted = _plant(features, name, distort, n_each, seed)
            mixture = pd.concat([features, planted], ignore_index=True)
            model = train(mixture)
            ranked = (
                score(model, mixture, explain=False)
                .sort_values("anomaly_score", ascending=False)
                .reset_index(drop=True)
            )
            ranks = ranked.index[ranked["id_contrato"].str.startswith("PLANTED-")].to_numpy()
            for k in top:
                recalls[k].append(float((ranks < len(ranked) * k).mean()))
            percentiles.append(float(100 * (1 - np.median(ranks) / len(ranked))))
        row: dict[str, Any] = {"profile": name, "description": description}
        for k in top:
            row[f"recall_top_{round(k * 100)}pct"] = round(float(np.mean(recalls[k])), 3)
        row["median_percentile"] = round(float(np.mean(percentiles)), 1)
        result["profiles"].append(row)
    return result


def to_markdown(result: dict[str, Any]) -> str:
    keys = [k for k in result["profiles"][0] if k.startswith("recall_top_")]
    head = [
        "Planted pattern",
        *(f"In top {k.split('_')[2].removesuffix('pct')} %" for k in keys),
        "Median percentile",
    ]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for p in result["profiles"]:
        cells = [p["description"], *(f"{p[k]:.0%}" for k in keys), f"{p['median_percentile']}"]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)
