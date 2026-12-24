"""CLI tests for idp parse."""

from __future__ import annotations

import json
from pathlib import Path

from click.testing import CliRunner

from india_dataroom_parser.cli import main

ROOM = Path(__file__).resolve().parent.parent / "examples" / "synthetic_company"


def test_cli_parse_creates_json_and_csv(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    runner = CliRunner()
    result = runner.invoke(main, ["parse", str(ROOM), "--out", str(out_dir), "--no-ocr"])
    assert result.exit_code == 0, result.output
    assert "CROSS-CHECK FLAGS" in result.output

    assert (out_dir / "report.json").exists()
    assert (out_dir / "fields.csv").exists()
    assert (out_dir / "flags.csv").exists()
    assert (out_dir / "bank_transactions.csv").exists()
    assert (out_dir / "tally_ledgers.csv").exists()

    data = json.loads((out_dir / "report.json").read_text(encoding="utf-8"))
    assert data["summary"]["documents_parsed"] == 14
    assert data["summary"]["flags_raised"] == 13
