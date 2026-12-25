"""Command line entry point: ``secop <command>``."""

from __future__ import annotations

import re
from datetime import date
from enum import StrEnum
from pathlib import Path
from typing import Annotated

import typer

from secop.config import get_settings, today_bogota


class ModeOpt(StrEnum):
    incremental = "incremental"
    window = "window"
    full = "full"


class DatasetOpt(StrEnum):
    all = "all"
    contratos = "contratos"
    procesos = "procesos"
    sanciones = "sanciones"
    sancionados = "sancionados"


def _month(value: str | None) -> date | None:
    if value is None:
        return None
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", value):
        raise typer.BadParameter("use YYYY-MM, e.g. 2025-03", param_hint="--month")
    return date.fromisoformat(f"{value}-01")


app = typer.Typer(no_args_is_help=True, add_completion=False)


@app.callback()
def main() -> None:
    """SECOP II procurement pipeline."""
    from secop.logging import configure

    configure()
    # One invocation, one environment: settings are re-read on every command
    # (matters when commands run in-process, as in the tests).
    get_settings.cache_clear()


@app.command()
def fixtures(
    out: Annotated[Path, typer.Option(help="Output folder")] = Path("tests/fixtures/secop"),
    departments: Annotated[str, typer.Option(help="Comma-separated departments")] = "Guaviare,Guainía,Vaupés",
    signed_from: Annotated[str, typer.Option(help="First signing date (YYYY-MM-DD)")] = "2024-01-01",
) -> None:
    """Download a small linked slice of real data used by the tests."""
    from secop import fixtures as fx
    from secop.soda import SodaClient

    settings = get_settings()
    with SodaClient(settings.socrata_base_url, timeout_s=settings.request_timeout_s) as client:
        counts = fx.fetch(
            client, [d.strip() for d in departments.split(",")], date.fromisoformat(signed_from), out
        )
    typer.echo(counts)


@app.command("load-fixtures")
def load_fixtures(
    path: Annotated[Path, typer.Option(help="Fixtures folder")] = Path("tests/fixtures/secop"),
) -> None:
    """Load the committed real-data fixtures into the raw tables (local runs, CI)."""
    from secop import fixtures as fx

    typer.echo(fx.load_into_warehouse(get_settings(), path))


@app.command()
def score(
    retrain: Annotated[
        bool | None,
        typer.Option(
            "--retrain/--reuse-model",
            help="Force retraining, or force reusing the saved model."
            " Default: reuse it while it is under a week old.",
        ),
    ] = None,
) -> None:
    """Score every contract with the anomaly model (trained weekly)."""
    from secop.scoring.run import run

    typer.echo(run(get_settings(), retrain=retrain))


@app.command()
def evaluate(
    out: Annotated[Path | None, typer.Option(help="Write the result as JSON here")] = None,
    sample: Annotated[
        int, typer.Option(help="Evaluate on a random sample of this many contracts (0 = all)")
    ] = 0,
) -> None:
    """Plant synthetic anomalies among the real contracts and measure the model's recall."""
    import json

    from secop import warehouse
    from secop.scoring.evaluate import evaluate as run_evaluation
    from secop.scoring.evaluate import to_markdown
    from secop.scoring.run import read_features

    with warehouse.connect(get_settings().database_url) as conn:
        features = read_features(conn)
    if sample and len(features) > sample:
        features = features.sample(n=sample, random_state=42).reset_index(drop=True)
    result = run_evaluation(features)
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    typer.echo(to_markdown(result))


@app.command()
def extract(
    dataset: Annotated[DatasetOpt, typer.Argument(help="Dataset to extract, or all")] = DatasetOpt.all,
    mode: Annotated[ModeOpt, typer.Option(help="incremental, window or full")] = ModeOpt.incremental,
    month: Annotated[str | None, typer.Option(help="Month for window mode (YYYY-MM)")] = None,
    run_id: Annotated[str | None, typer.Option(help="Run id (defaults to a timestamp)")] = None,
) -> None:
    """Extract from datos.gov.co into the landing zone and load the raw tables."""
    from secop import extract as ex
    from secop.datasets import DATASETS

    settings = get_settings()
    rid = run_id or _run_id()
    first = _month(month)
    if mode is ModeOpt.window and first is None:
        raise typer.BadParameter("window mode needs --month", param_hint="--month")
    names = list(DATASETS) if dataset is DatasetOpt.all else [dataset.value]
    for name in names:
        ext, loaded = ex.run(
            settings, DATASETS[name], mode=mode.value, run_id=rid, today=today_bogota(), month=first
        )
        typer.echo(f"{name}: {ext.rows_extracted} rows, {loaded.inserted} new, {loaded.updated} changed")


@app.command()
def transform() -> None:
    """dbt seed + build, anomaly scoring, then the risk marts."""
    from secop.pipeline import transform_and_score

    typer.echo(transform_and_score(get_settings()))


@app.command("export")
def export_cmd() -> None:
    """Write the dashboard data files (JSON + Parquet)."""
    from secop.export import export

    typer.echo(export(get_settings()))


@app.command("check-export")
def check_export_cmd(
    previous: Annotated[
        Path | None, typer.Option(help="The summary.json currently published, to compare against")
    ] = None,
    max_change: Annotated[
        float, typer.Option(help="Largest accepted change in contracts (0.10 = ±10%)")
    ] = 0.10,
) -> None:
    """Smoke check the exported files before publishing; exit 1 on any problem."""
    import json

    from secop.export import check_export

    before = (
        json.loads(previous.read_text(encoding="utf-8"))
        if previous and previous.exists() and previous.stat().st_size
        else None
    )
    problems = check_export(get_settings().export_dir, before, max_change=max_change)
    for problem in problems:
        typer.echo(f"FAIL {problem}", err=True)
    if problems:
        raise typer.Exit(1)
    typer.echo("export ok")


@app.command()
def run(
    mode: Annotated[ModeOpt, typer.Option(help="incremental or full")] = ModeOpt.incremental,
    skip_extract: Annotated[bool, typer.Option(help="Reuse what is already in the raw tables")] = False,
) -> None:
    """Run the whole pipeline: extract, transform, score and export."""
    from secop.pipeline import run_all

    typer.echo(
        run_all(
            get_settings(), mode=mode.value, run_id=_run_id(), today=today_bogota(), skip_extract=skip_extract
        )
    )


@app.command("snapshot")
def snapshot_cmd() -> None:
    """Compact the landing zone into one snapshot of the raw tables."""
    from secop.snapshot import snapshot

    typer.echo(snapshot(get_settings()))


@app.command("restore")
def restore_cmd() -> None:
    """Load the landing snapshot into an empty warehouse (ephemeral runs)."""
    from secop.snapshot import restore

    typer.echo(restore(get_settings()))


def _run_id() -> str:
    from datetime import UTC, datetime

    return datetime.now(UTC).strftime("%Y%m%dT%H%M%S")


if __name__ == "__main__":
    app()
