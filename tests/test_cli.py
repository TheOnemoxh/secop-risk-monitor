"""The command line: argument validation and wiring, with the heavy steps stubbed."""

from __future__ import annotations

import re
from datetime import date
from types import SimpleNamespace
from typing import Any

import pytest
from typer.testing import CliRunner

from secop import extract, pipeline, snapshot
from secop.cli import _month, app

runner = CliRunner()


def test_month_must_be_yyyy_mm() -> None:
    assert _month("2025-03") == date(2025, 3, 1)
    assert _month(None) is None
    for bad in ("2025-13", "2025-3", "marzo"):
        with pytest.raises(Exception, match="YYYY-MM"):
            _month(bad)


def test_window_mode_needs_a_month() -> None:
    result = runner.invoke(app, ["extract", "contratos", "--mode", "window"])
    assert result.exit_code == 2
    # Typer renders errors with rich: colours and a boxed, wrapped message
    # whose width depends on the terminal, so compare the bare text.
    text = re.sub(r"\x1b\[[0-9;]*m|[\s│╭╮╰╯─]", "", result.output)
    assert "windowmodeneeds--month" in text


def test_unknown_dataset_and_mode_are_rejected() -> None:
    assert runner.invoke(app, ["extract", "proveedores"]).exit_code == 2
    assert runner.invoke(app, ["extract", "contratos", "--mode", "weekly"]).exit_code == 2


def test_extract_passes_mode_and_month(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, Any]] = []

    def fake_run(settings: Any, spec: Any, **kw: Any) -> tuple[Any, Any]:
        calls.append({"dataset": spec.name, **kw})
        return SimpleNamespace(rows_extracted=10), SimpleNamespace(inserted=4, updated=1)

    monkeypatch.setattr(extract, "run", fake_run)
    result = runner.invoke(
        app, ["extract", "procesos", "--mode", "window", "--month", "2025-02", "--run-id", "r1"]
    )
    assert result.exit_code == 0, result.output
    assert "procesos: 10 rows, 4 new, 1 changed" in result.output
    assert calls[0]["mode"] == "window"
    assert calls[0]["month"] == date(2025, 2, 1)
    assert calls[0]["run_id"] == "r1"

    calls.clear()
    assert runner.invoke(app, ["extract"]).exit_code == 0
    assert [c["dataset"] for c in calls] == ["contratos", "procesos", "sanciones", "sancionados"]


def test_steps_call_the_pipeline_functions(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []
    monkeypatch.setattr(pipeline, "transform_and_score", lambda s: seen.append("transform") or {"ok": 1})
    monkeypatch.setattr(snapshot, "snapshot", lambda s: seen.append("snapshot") or {"rows": 1})
    monkeypatch.setattr(snapshot, "restore", lambda s: seen.append("restore") or {"rows": 1})
    monkeypatch.setattr(
        pipeline, "run_all", lambda s, **kw: seen.append(f"run:{kw['mode']}:{kw['skip_extract']}") or {}
    )
    for args in (["transform"], ["snapshot"], ["restore"], ["run", "--mode", "full", "--skip-extract"]):
        result = runner.invoke(app, args)
        assert result.exit_code == 0, result.output
    assert seen == ["transform", "snapshot", "restore", "run:full:True"]
