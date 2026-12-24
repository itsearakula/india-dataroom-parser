"""Unit tests for diligence cross-checks and tolerance configuration."""

from __future__ import annotations

from pathlib import Path

from india_dataroom_parser.crosschecks import CrossCheckConfig
from india_dataroom_parser.pipeline import parse_dataroom

ROOM = Path(__file__).resolve().parent.parent / "examples" / "synthetic_company"


def test_crosschecks_raise_all_planted_flags_with_both_side_citations() -> None:
    report = parse_dataroom(ROOM, enable_ocr=False)
    by_id: dict[str, list] = {}
    for fl in report.flags:
        by_id.setdefault(fl.check_id, []).append(fl)
        assert len(fl.left_citations) >= 1, f"{fl.check_id} missing left_citations"
        assert len(fl.right_citations) >= 1, f"{fl.check_id} missing right_citations"

    assert len(by_id.get("gstr1_vs_gstr3b_mismatch", [])) == 1
    assert len(by_id.get("turnover_gst_vs_itr", [])) == 1
    assert len(by_id.get("turnover_gst_vs_tally", [])) == 1
    assert len(by_id.get("turnover_itr_vs_tally", [])) == 1
    assert len(by_id.get("related_party_bank_match", [])) == 3
    assert len(by_id.get("related_party_tally_match", [])) == 2
    assert len(by_id.get("large_cash_deposit", [])) == 2
    assert len(by_id.get("round_tripping_hint", [])) == 2


def test_configurable_turnover_tolerance_suppresses_small_mismatches() -> None:
    # With a 15% tolerance, all turnover mismatches (4.92%, 5.10%, 9.76%) should be suppressed
    cfg = CrossCheckConfig(turnover_tolerance_pct=15.0, gstr1_vs_3b_tolerance_pct=10.0)
    report = parse_dataroom(ROOM, enable_ocr=False, crosscheck_config=cfg)
    ids = {f.check_id for f in report.flags}
    assert "gstr1_vs_gstr3b_mismatch" not in ids
    assert "turnover_gst_vs_itr" not in ids
    assert "turnover_gst_vs_tally" not in ids
    assert "turnover_itr_vs_tally" not in ids
