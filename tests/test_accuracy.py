"""End-to-end accuracy scoring against examples/answer_key.json."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from india_dataroom_parser.pipeline import parse_dataroom
from india_dataroom_parser.utils import normalize_entity_name

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
ROOM = EXAMPLES / "synthetic_company"
ANSWER_KEY = EXAMPLES / "answer_key.json"


def score_against_answer_key() -> dict[str, float | int]:
    key = json.loads(ANSWER_KEY.read_text(encoding="utf-8"))
    report = parse_dataroom(ROOM, enable_ocr=False)

    # 1. Identifiers
    id_correct = sum(
        1
        for k, expected in key["identifiers"].items()
        if k in report.identifiers and report.identifiers[k].value == expected
    )
    id_total = len(key["identifiers"])

    # 2. Numeric fields across documents
    extracted_map: dict[str, float] = {}
    for doc in report.documents:
        for f in doc.fields:
            if isinstance(f.value, (int, float)) and f.name not in extracted_map:
                extracted_map[f.name] = float(f.value)

    field_correct = 0
    for name, expected in key["expected_fields"].items():
        actual = extracted_map.get(name)
        if actual is not None and abs(actual - float(expected)) <= 1.0:
            field_correct += 1
    field_total = len(key["expected_fields"])

    # 3. Related parties
    extracted_rps = {normalize_entity_name(rp.name) for d in report.documents for rp in d.related_parties}
    rp_correct = sum(1 for rp in key["expected_related_parties"] if normalize_entity_name(rp) in extracted_rps)
    rp_total = len(key["expected_related_parties"])

    # 4. Cross-check flags (precision & recall by check_id counts)
    actual_counts = Counter(f.check_id for f in report.flags)
    expected_counts = key["expected_flag_counts"]
    tp = sum(min(actual_counts[k], v) for k, v in expected_counts.items())
    expected_total = sum(expected_counts.values())
    actual_total = sum(actual_counts.values())

    flag_recall = tp / expected_total if expected_total else 1.0
    flag_precision = tp / actual_total if actual_total else 1.0

    # 5. Citation coverage (every field and every flag has valid citations)
    all_fields = [f for d in report.documents for f in d.fields]
    cited_fields = sum(1 for f in all_fields if f.citation.file and f.citation.location and f.citation.snippet)
    citation_coverage = cited_fields / len(all_fields) if all_fields else 1.0

    return {
        "id_correct": id_correct,
        "id_total": id_total,
        "field_correct": field_correct,
        "field_total": field_total,
        "rp_correct": rp_correct,
        "rp_total": rp_total,
        "flag_tp": tp,
        "flag_expected": expected_total,
        "flag_actual": actual_total,
        "flag_recall": round(flag_recall * 100.0, 2),
        "flag_precision": round(flag_precision * 100.0, 2),
        "citation_coverage": round(citation_coverage * 100.0, 2),
    }


def test_synthetic_dataroom_accuracy() -> None:
    scores = score_against_answer_key()
    assert scores["id_correct"] == scores["id_total"]
    assert scores["field_correct"] == scores["field_total"]
    assert scores["rp_correct"] == scores["rp_total"]
    assert scores["flag_recall"] == 100.0
    assert scores["flag_precision"] == 100.0
    assert scores["citation_coverage"] == 100.0
