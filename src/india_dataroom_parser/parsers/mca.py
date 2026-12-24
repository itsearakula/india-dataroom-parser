"""Parsers for MCA filings: Master Data, AOC-4, and MGT-7 PDFs."""

from __future__ import annotations

import re
from pathlib import Path

from india_dataroom_parser.models import Citation, ExtractedField, ParsedDocument, RelatedParty
from india_dataroom_parser.utils import (
    OcrFunc,
    extract_pdf_pages,
    make_snippet,
    parse_indian_number,
)

_CIN_RE = re.compile(r"\b([LU]\d{5}[A-Z]{2}\d{4}[A-Z]{3}\d{6})\b")

# Matches lines in Related Party Disclosures like:
# "1. Kaveri Logistics LLP | Entity controlled by Director | 62,00,000"
# or "RP: Meera Deshmukh - Relative of Director - Rs. 12,00,000"
_RP_PIPE_RE = re.compile(
    r"^(?:\d+\.?\s*)?([A-Za-z][A-Za-z0-9 &.,'\-]{2,60})\s*\|\s*([A-Za-z][A-Za-z0-9 /(),\-]{2,60})(?:\s*\|\s*(?:Rs\.?|INR|₹)?\s*([0-9,]+(?:\.\d{1,2})?))?",
)


def parse_mca_pdf(
    path: Path,
    rel_path: str,
    doc_type: str,
    enable_ocr: bool = True,
    ocr_fn: OcrFunc | None = None,
) -> ParsedDocument:
    """Parse MCA Master Data, AOC-4, or MGT-7 PDF."""
    pages, used_ocr, warnings = extract_pdf_pages(path, enable_ocr=enable_ocr, ocr_fn=ocr_fn)
    doc = ParsedDocument(file=rel_path, doc_type=doc_type, used_ocr=used_ocr, warnings=warnings)
    extractor = "ocr" if used_ocr else "deterministic"

    field_patterns: list[tuple[str, str, re.Pattern[str]]] = [
        ("company_name", "text", re.compile(r"Company\s+Name\s*[:\-]\s*(.+)$", re.IGNORECASE)),
        ("company_status", "text", re.compile(r"Company\s+Status\s*(?:\(for\s+efiling\))?\s*[:\-]\s*([A-Za-z ]+)", re.IGNORECASE)),
        ("date_of_incorporation", "text", re.compile(r"Date\s+of\s+Incorporation\s*[:\-]\s*([0-9/\-A-Za-z ]{6,20})", re.IGNORECASE)),
        ("authorized_capital", "INR", re.compile(r"Authorised\s+Capital[^0-9\n]{0,30}([0-9,]+(?:\.\d{1,2})?)", re.IGNORECASE)),
        ("paid_up_capital", "INR", re.compile(r"Paid[\- ]?up\s+Capital[^0-9\n]{0,30}([0-9,]+(?:\.\d{1,2})?)", re.IGNORECASE)),
        ("mca_revenue_from_operations", "INR", re.compile(r"(?:Revenue\s+from\s+Operations|Turnover\s+of\s+the\s+company)[^0-9\n]{0,35}([0-9,]+(?:\.\d{1,2})?)", re.IGNORECASE)),
        ("mca_profit_after_tax", "INR", re.compile(r"(?:Profit\s*/\s*\(Loss\)\s+After\s+Tax|Profit\s+After\s+Tax)[^0-9\n]{0,35}([0-9,]+(?:\.\d{1,2})?)", re.IGNORECASE)),
        ("mca_net_worth", "INR", re.compile(r"Net\s+Worth[^0-9\n]{0,35}([0-9,]+(?:\.\d{1,2})?)", re.IGNORECASE)),
    ]

    seen: set[str] = set()
    in_rp_section = False

    for page_num, text in pages:
        if "cin" not in seen:
            m_cin = _CIN_RE.search(text)
            if m_cin:
                seen.add("cin")
                doc.fields.append(
                    ExtractedField(
                        name="cin",
                        value=m_cin.group(1),
                        unit="text",
                        extractor=extractor,
                        citation=Citation(file=rel_path, location=f"page {page_num}", page=page_num, snippet=make_snippet(m_cin.group(0))),
                    )
                )

        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line:
                continue

            low = line.lower()
            if "related party" in low or "associate companies" in low:
                in_rp_section = True
                continue
            if in_rp_section and (low.startswith("section ") or low.startswith("note ") or low.startswith("signatory") or low.startswith("declaration")):
                in_rp_section = False

            if in_rp_section:
                if "name of related party" in low or "relationship" in low and "amount" in low:
                    continue
                m_rp = _RP_PIPE_RE.match(line)
                if m_rp:
                    rp_name = m_rp.group(1).strip()
                    rp_rel = m_rp.group(2).strip()
                    rp_amt = parse_indian_number(m_rp.group(3)) if m_rp.group(3) else None
                    if len(rp_name) >= 3:
                        doc.related_parties.append(
                            RelatedParty(
                                name=rp_name,
                                relationship=rp_rel,
                                transaction_amount=round(rp_amt, 2) if rp_amt is not None else None,
                                citation=Citation(
                                    file=rel_path,
                                    location=f"page {page_num}",
                                    page=page_num,
                                    snippet=make_snippet(line),
                                ),
                            )
                        )
                        continue

            for field_name, unit, pat in field_patterns:
                if field_name in seen:
                    continue
                m = pat.search(line)
                if m:
                    raw = m.group(1).strip()
                    if unit == "INR":
                        val = parse_indian_number(raw)
                        if val is None:
                            continue
                        val = round(val, 2)
                    else:
                        val = raw
                    seen.add(field_name)
                    doc.fields.append(
                        ExtractedField(
                            name=field_name,
                            value=val,
                            unit=unit,
                            extractor=extractor,
                            citation=Citation(
                                file=rel_path,
                                location=f"page {page_num}",
                                page=page_num,
                                snippet=make_snippet(line),
                            ),
                        )
                    )

    return doc
