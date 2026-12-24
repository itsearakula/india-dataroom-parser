"""Top-level Python API and JSON/CSV exporters for india-dataroom-parser."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from india_dataroom_parser.crosschecks import CrossCheckConfig, run_crosschecks
from india_dataroom_parser.llm_fallback import LLMConfig
from india_dataroom_parser.models import DataRoomReport
from india_dataroom_parser.parsers import classify_and_parse
from india_dataroom_parser.utils import OcrFunc

SUPPORTED_EXTENSIONS = {".json", ".pdf", ".xml", ".xlsx", ".xlsm"}
SKIP_FILENAMES = {"answer_key.json"}


def parse_dataroom(
    folder: str | Path,
    *,
    enable_ocr: bool = True,
    ocr_fn: OcrFunc | None = None,
    llm_config: LLMConfig | None = None,
    crosscheck_config: CrossCheckConfig | None = None,
) -> DataRoomReport:
    """Parse all supported Indian deal-room files under `folder` and run cross-checks."""
    root = Path(folder).resolve()
    if not root.exists() or not root.is_dir():
        raise FileNotFoundError(f"Data room folder not found: {root}")

    report = DataRoomReport(root_dir=str(root))

    files = sorted(
        p
        for p in root.rglob("*")
        if p.is_file()
        and not any(part.startswith(".") for part in p.relative_to(root).parts)
        and p.suffix.lower() in SUPPORTED_EXTENSIONS
        and p.name not in SKIP_FILENAMES
    )

    for path in files:
        rel_path = path.relative_to(root).as_posix()
        doc = classify_and_parse(
            path,
            rel_path,
            enable_ocr=enable_ocr,
            ocr_fn=ocr_fn,
            llm_config=llm_config,
        )
        report.documents.append(doc)

        for field in doc.fields:
            if field.name == "company_name" and not report.company_name:
                report.company_name = str(field.value)
            if field.name in {"pan", "gstin", "cin"} and field.name not in report.identifiers:
                report.identifiers[field.name] = field

    report.flags = run_crosschecks(report.documents, config=crosscheck_config)

    report.summary = {
        "documents_parsed": len(report.documents),
        "fields_extracted": sum(len(d.fields) for d in report.documents),
        "bank_transactions_extracted": sum(len(d.transactions) for d in report.documents),
        "tally_ledgers_extracted": sum(len(d.ledgers) for d in report.documents),
        "related_parties_extracted": sum(len(d.related_parties) for d in report.documents),
        "flags_raised": len(report.flags),
        "high_severity_flags": sum(1 for f in report.flags if f.severity == "HIGH"),
        "warnings": sum(len(d.warnings) for d in report.documents),
    }
    return report


def export_report(report: DataRoomReport, out_dir: str | Path) -> dict[str, Path]:
    """Write structured JSON and CSV outputs into `out_dir`."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    written: dict[str, Path] = {}

    # 1. Full JSON report
    report_json = out / "report.json"
    report_json.write_text(json.dumps(report.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
    written["report_json"] = report_json

    # 2. Extracted fields CSV
    fields_csv = out / "fields.csv"
    with fields_csv.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["file", "doc_type", "field", "value", "unit", "extractor", "location", "snippet"])
        for doc in report.documents:
            for f in doc.fields:
                writer.writerow([
                    doc.file,
                    doc.doc_type,
                    f.name,
                    f.value,
                    f.unit or "",
                    f.extractor,
                    f.citation.location,
                    f.citation.snippet,
                ])
    written["fields_csv"] = fields_csv

    # 3. Cross-check flags CSV
    flags_csv = out / "flags.csv"
    with flags_csv.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["check_id", "severity", "title", "detail", "left_citations", "right_citations"])
        for fl in report.flags:
            left_str = "; ".join(f"{c.file} ({c.location})" for c in fl.left_citations)
            right_str = "; ".join(f"{c.file} ({c.location})" for c in fl.right_citations)
            writer.writerow([fl.check_id, fl.severity, fl.title, fl.detail, left_str, right_str])
    written["flags_csv"] = flags_csv

    # 4. Bank transactions CSV
    txns = [(d.file, t) for d in report.documents for t in d.transactions]
    if txns:
        bank_csv = out / "bank_transactions.csv"
        with bank_csv.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(["file", "date", "counterparty", "debit", "credit", "balance", "is_cash", "location", "narration"])
            for fpath, t in txns:
                writer.writerow([
                    fpath,
                    t.date,
                    t.counterparty,
                    t.debit,
                    t.credit,
                    t.balance if t.balance is not None else "",
                    t.is_cash,
                    t.citation.location,
                    t.narration,
                ])
        written["bank_transactions_csv"] = bank_csv

    # 5. Tally ledgers CSV
    ledgers = [(d.file, l) for d in report.documents for l in d.ledgers]
    if ledgers:
        ledgers_csv = out / "tally_ledgers.csv"
        with ledgers_csv.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(["file", "ledger_name", "group", "opening_balance", "debit_total", "credit_total", "closing_balance", "location"])
            for fpath, l in ledgers:
                writer.writerow([
                    fpath,
                    l.name,
                    l.group,
                    l.opening_balance,
                    l.debit_total,
                    l.credit_total,
                    l.closing_balance,
                    l.citation.location,
                ])
        written["tally_ledgers_csv"] = ledgers_csv

    return written
