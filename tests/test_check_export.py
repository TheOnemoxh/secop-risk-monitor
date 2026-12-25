"""The smoke check that runs before the nightly job publishes."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from secop.cli import app
from secop.export import REQUIRED_FILES, check_export


def _export(out: Path, contracts: int) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    for name in REQUIRED_FILES:
        (out / name).write_text(json.dumps({"x": 1}), encoding="utf-8")
    (out / "summary.json").write_text(json.dumps({"kpis": {"contratos": contracts}}), encoding="utf-8")
    (out / "contracts.json").write_text(json.dumps([{"id_contrato": "C1"}]), encoding="utf-8")
    return out


def test_a_normal_night_passes(tmp_path: Path) -> None:
    out = _export(tmp_path / "out", 1050)
    assert check_export(out, {"kpis": {"contratos": 1000}}) == []
    assert check_export(out, None) == []


def test_a_big_swing_blocks_publishing(tmp_path: Path) -> None:
    out = _export(tmp_path / "out", 800)
    problems = check_export(out, {"kpis": {"contratos": 1000}})
    assert len(problems) == 1
    assert "-20.0%" in problems[0]
    assert check_export(out, {"kpis": {"contratos": 1000}}, max_change=0.5) == []


def test_missing_or_empty_files_block_publishing(tmp_path: Path) -> None:
    out = _export(tmp_path / "out", 0)
    (out / "entities.json").unlink()
    assert check_export(out, None) == ["entities.json is missing or empty"]
    (out / "entities.json").write_text("[]", encoding="utf-8")
    problems = check_export(out, None)
    assert "entities.json is missing or empty" in problems[0]
    (out / "entities.json").write_text('[{"a": 1}]', encoding="utf-8")
    assert check_export(out, None) == ["summary.json counts no contracts"]


def test_cli_exit_code(tmp_path: Path) -> None:
    out = _export(tmp_path / "out", 500)
    live = tmp_path / "live.json"
    live.write_text(json.dumps({"kpis": {"contratos": 1000}}), encoding="utf-8")
    env = {"SECOP_EXPORT_DIR": str(out)}
    runner = CliRunner()
    failed = runner.invoke(app, ["check-export", "--previous", str(live)], env=env)
    assert failed.exit_code == 1
    assert "FAIL contracts went from 1,000 to 500" in failed.output
    empty = tmp_path / "empty.json"
    empty.write_text("", encoding="utf-8")  # the live branch could not be read
    ok = runner.invoke(app, ["check-export", "--previous", str(empty)], env=env)
    assert ok.exit_code == 0, ok.output
