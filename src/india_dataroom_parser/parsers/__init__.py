"""Auto-classifier and parser registry for Indian deal-room files."""

from __future__ import annotations

import json
from pathlib import Path

from india_dataroom_parser.llm_fallback import LLMConfig, extract_fields_with_llm
from india_dataroom_parser.models import ParsedDocument
from india_dataroom_parser.parsers.bank import parse_bank_statement_pdf
from india_dataroom_parser.parsers.gst import parse_gst_pdf, parse_gstr1_json, parse_gstr3b_json
from india_dataroom_parser.parsers.itr import parse_itr_json, parse_itr_pdf
from india_dataroom_parser.parsers.mca import parse_mca_pdf
from india_dataroom_parser.parsers.tally import parse_tally_excel, parse_tally_xml
from india_dataroom_parser.utils import OcrFunc, extract_pdf_pages


def detect_doc_type(path: Path) -> str:
    """Heuristically classify a deal-room file by extension, filename, and content peek."""
    ext = path.suffix.lower()
    name = path.name.lower()

    if ext == ".json":
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return "unknown"
        if isinstance(data, dict):
            if "sup_details" in data or "gstr3b" in name or "3b" in name:
                return "gstr3b_json"
            if any(k in data for k in ("b2b", "b2cs", "cdnr", "exp")) or "gstr1" in name:
                return "gstr1_json"
            if "ITR" in data or "itr" in name or "PartA_PL" in data:
                return "itr_json"
        return "unknown"

    if ext == ".xml":
        return "tally_xml"

    if ext in {".xlsx", ".xlsm"}:
        return "tally_excel"

    if ext == ".pdf":
        if "gstr1" in name or "gstr-1" in name or "gstr_1" in name:
            return "gstr1_pdf"
        if "gstr3b" in name or "gstr-3b" in name or "gstr_3b" in name:
            return "gstr3b_pdf"
        if "itr" in name and ("ack" in name or "itr-v" in name or "itrv" in name):
            return "itr_ack_pdf"
        if "itr" in name or "computation" in name:
            return "itr_comp_pdf"
        if "aoc4" in name or "aoc-4" in name or "aoc_4" in name:
            return "mca_aoc4_pdf"
        if "mgt7" in name or "mgt-7" in name or "mgt_7" in name:
            return "mca_mgt7_pdf"
        if "mca" in name or "master" in name:
            return "mca_master_pdf"
        if "bank" in name or "statement" in name or "hdfc" in name or "icici" in name or "sbi" in name or "axis" in name:
            return "bank_statement_pdf"

        # Content-based fallback peek for ambiguously named PDFs
        pages, _, _ = extract_pdf_pages(path, enable_ocr=False)
        sample = " ".join(t for _, t in pages[:2]).lower()
        if "gstr-3b" in sample or "3.1(a)" in sample:
            return "gstr3b_pdf"
        if "gstr-1" in sample:
            return "gstr1_pdf"
        if "form aoc-4" in sample or "aoc-4" in sample:
            return "mca_aoc4_pdf"
        if "form mgt-7" in sample or "mgt-7" in sample:
            return "mca_mgt7_pdf"
        if "company master data" in sample:
            return "mca_master_pdf"
        if "income tax return" in sample or "acknowledgement number" in sample:
            return "itr_ack_pdf"
        if "account number" in sample and ("withdrawal" in sample or "debit" in sample):
            return "bank_statement_pdf"

    return "unknown"


def classify_and_parse(
    path: Path,
    rel_path: str,
    enable_ocr: bool = True,
    ocr_fn: OcrFunc | None = None,
    llm_config: LLMConfig | None = None,
) -> ParsedDocument:
    """Detect document type, run deterministic parser, and optionally fall back to an LLM."""
    doc_type = detect_doc_type(path)

    if doc_type == "gstr1_json":
        doc = parse_gstr1_json(path, rel_path)
    elif doc_type == "gstr3b_json":
        doc = parse_gstr3b_json(path, rel_path)
    elif doc_type in {"gstr1_pdf", "gstr3b_pdf"}:
        doc = parse_gst_pdf(path, rel_path, doc_type, enable_ocr=enable_ocr, ocr_fn=ocr_fn)
    elif doc_type == "itr_json":
        doc = parse_itr_json(path, rel_path)
    elif doc_type in {"itr_ack_pdf", "itr_comp_pdf"}:
        doc = parse_itr_pdf(path, rel_path, doc_type, enable_ocr=enable_ocr, ocr_fn=ocr_fn)
    elif doc_type in {"mca_master_pdf", "mca_aoc4_pdf", "mca_mgt7_pdf"}:
        doc = parse_mca_pdf(path, rel_path, doc_type, enable_ocr=enable_ocr, ocr_fn=ocr_fn)
    elif doc_type == "tally_xml":
        doc = parse_tally_xml(path, rel_path)
    elif doc_type == "tally_excel":
        doc = parse_tally_excel(path, rel_path)
    elif doc_type == "bank_statement_pdf":
        doc = parse_bank_statement_pdf(path, rel_path, enable_ocr=enable_ocr, ocr_fn=ocr_fn)
    else:
        doc = ParsedDocument(
            file=rel_path,
            doc_type="unknown",
            warnings=[f"Unrecognized file type for deterministic parser: {rel_path}"],
        )

    # Optional LLM fallback for messy layouts when deterministic extraction yielded nothing
    if (
        llm_config is not None
        and llm_config.enabled
        and not doc.fields
        and not doc.transactions
        and not doc.ledgers
        and path.suffix.lower() == ".pdf"
    ):
        pages, _, _ = extract_pdf_pages(path, enable_ocr=enable_ocr, ocr_fn=ocr_fn)
        raw_text = "\n\n".join(f"[Page {p}]\n{t}" for p, t in pages if t)
        if raw_text.strip():
            llm_fields, llm_warnings = extract_fields_with_llm(rel_path, doc.doc_type, raw_text, llm_config)
            doc.fields.extend(llm_fields)
            doc.warnings.extend(llm_warnings)
            if llm_fields:
                doc.used_llm = True

    return doc
