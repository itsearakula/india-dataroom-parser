"""Parsers for Indian GST returns: GSTR-1 and GSTR-3B (portal JSON and PDF)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from india_dataroom_parser.models import Citation, ExtractedField, ParsedDocument
from india_dataroom_parser.utils import (
    OcrFunc,
    extract_pdf_pages,
    make_snippet,
    parse_indian_number,
)

_GSTIN_RE = re.compile(r"\b(\d{2}[A-Z0-9]{10}[0-9A-Z]Z[0-9A-Z])\b")


def parse_gstr1_json(path: Path, rel_path: str) -> ParsedDocument:
    """Parse GSTN portal GSTR-1 JSON export."""
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    doc = ParsedDocument(file=rel_path, doc_type="gstr1_json")

    gstin = data.get("gstin")
    if gstin:
        doc.fields.append(
            ExtractedField(
                name="gstin",
                value=str(gstin),
                unit="text",
                citation=Citation(file=rel_path, location="json:$.gstin", snippet=f'"gstin": "{gstin}"'),
            )
        )

    fp = data.get("fp") or data.get("ret_period")
    if fp:
        doc.fields.append(
            ExtractedField(
                name="filing_period",
                value=str(fp),
                unit="text",
                citation=Citation(file=rel_path, location="json:$.fp", snippet=f'"fp": "{fp}"'),
            )
        )

    b2b_txval = 0.0
    b2b_tax = 0.0
    b2b_count = 0
    for party in data.get("b2b", []):
        for inv in party.get("inv", []):
            b2b_count += 1
            for itm in inv.get("itms", []):
                det = itm.get("itm_det", itm)
                b2b_txval += float(det.get("txval", 0.0) or 0.0)
                b2b_tax += (
                    float(det.get("iamt", 0.0) or 0.0)
                    + float(det.get("camt", 0.0) or 0.0)
                    + float(det.get("samt", 0.0) or 0.0)
                )

    b2cs_txval = sum(float(row.get("txval", 0.0) or 0.0) for row in data.get("b2cs", []))
    b2cs_tax = sum(
        float(row.get("iamt", 0.0) or 0.0)
        + float(row.get("camt", 0.0) or 0.0)
        + float(row.get("samt", 0.0) or 0.0)
        for row in data.get("b2cs", [])
    )

    exp_txval = 0.0
    for exp_grp in data.get("exp", []):
        for inv in exp_grp.get("inv", []):
            for itm in inv.get("itms", []):
                det = itm.get("itm_det", itm)
                exp_txval += float(det.get("txval", 0.0) or 0.0)

    cdnr_adj = 0.0
    for party in data.get("cdnr", []):
        for nt in party.get("nt", []):
            sign = -1.0 if str(nt.get("ntty", "C")).upper() == "C" else 1.0
            for itm in nt.get("itms", []):
                det = itm.get("itm_det", itm)
                cdnr_adj += sign * float(det.get("txval", 0.0) or 0.0)

    total_taxable = round(b2b_txval + b2cs_txval + exp_txval + cdnr_adj, 2)
    total_tax = round(b2b_tax + b2cs_tax, 2)

    doc.fields.append(
        ExtractedField(
            name="gstr1_b2b_taxable",
            value=round(b2b_txval, 2),
            unit="INR",
            citation=Citation(
                file=rel_path,
                location="json:$.b2b[*].inv[*].itms[*].itm_det.txval",
                snippet=f"B2B invoices={b2b_count}, sum(txval)={b2b_txval:,.2f}",
            ),
        )
    )
    doc.fields.append(
        ExtractedField(
            name="gstr1_taxable_turnover",
            value=total_taxable,
            unit="INR",
            citation=Citation(
                file=rel_path,
                location="json:$.b2b+$.b2cs+$.exp+$.cdnr",
                snippet=f"GSTR-1 total taxable outward supplies = {total_taxable:,.2f} (B2B={b2b_txval:,.2f}, B2CS={b2cs_txval:,.2f}, EXP={exp_txval:,.2f}, CDNR={cdnr_adj:,.2f})",
            ),
        )
    )
    doc.fields.append(
        ExtractedField(
            name="gstr1_total_tax",
            value=total_tax,
            unit="INR",
            citation=Citation(
                file=rel_path,
                location="json:$.b2b[*].inv[*].itms[*].itm_det.(iamt+camt+samt)",
                snippet=f"GSTR-1 total output tax = {total_tax:,.2f}",
            ),
        )
    )
    return doc


def parse_gstr3b_json(path: Path, rel_path: str) -> ParsedDocument:
    """Parse GSTN portal GSTR-3B JSON export."""
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    doc = ParsedDocument(file=rel_path, doc_type="gstr3b_json")

    gstin = data.get("gstin")
    if gstin:
        doc.fields.append(
            ExtractedField(
                name="gstin",
                value=str(gstin),
                unit="text",
                citation=Citation(file=rel_path, location="json:$.gstin", snippet=f'"gstin": "{gstin}"'),
            )
        )

    ret_period = data.get("ret_period") or data.get("fp")
    if ret_period:
        doc.fields.append(
            ExtractedField(
                name="filing_period",
                value=str(ret_period),
                unit="text",
                citation=Citation(file=rel_path, location="json:$.ret_period", snippet=f'"ret_period": "{ret_period}"'),
            )
        )

    sup = data.get("sup_details", {})
    osup = sup.get("osup_det", {})
    osup_zero = sup.get("osup_zero", {})
    osup_nil = sup.get("osup_nil_exmp", {})

    txval_a = float(osup.get("txval", 0.0) or 0.0)
    txval_b = float(osup_zero.get("txval", 0.0) or 0.0)
    txval_c = float(osup_nil.get("txval", 0.0) or 0.0)
    total_outward = round(txval_a + txval_b + txval_c, 2)

    total_tax = round(
        float(osup.get("iamt", 0.0) or 0.0)
        + float(osup.get("camt", 0.0) or 0.0)
        + float(osup.get("samt", 0.0) or 0.0)
        + float(osup_zero.get("iamt", 0.0) or 0.0),
        2,
    )

    doc.fields.append(
        ExtractedField(
            name="gstr3b_taxable_turnover",
            value=total_outward,
            unit="INR",
            citation=Citation(
                file=rel_path,
                location="json:$.sup_details.(osup_det+osup_zero+osup_nil_exmp).txval",
                snippet=f"GSTR-3B 3.1 outward supplies = {total_outward:,.2f} (3.1a={txval_a:,.2f}, 3.1b={txval_b:,.2f}, 3.1c={txval_c:,.2f})",
            ),
        )
    )
    doc.fields.append(
        ExtractedField(
            name="gstr3b_total_tax",
            value=total_tax,
            unit="INR",
            citation=Citation(
                file=rel_path,
                location="json:$.sup_details.osup_det.(iamt+camt+samt)",
                snippet=f"GSTR-3B output tax = {total_tax:,.2f}",
            ),
        )
    )

    itc_net = data.get("itc_elg", {}).get("itc_net", {})
    if itc_net:
        itc_total = round(
            float(itc_net.get("iamt", 0.0) or 0.0)
            + float(itc_net.get("camt", 0.0) or 0.0)
            + float(itc_net.get("samt", 0.0) or 0.0),
            2,
        )
        doc.fields.append(
            ExtractedField(
                name="gstr3b_itc_claimed",
                value=itc_total,
                unit="INR",
                citation=Citation(
                    file=rel_path,
                    location="json:$.itc_elg.itc_net",
                    snippet=f"GSTR-3B Net ITC = {itc_total:,.2f}",
                ),
            )
        )

    return doc


def parse_gst_pdf(
    path: Path,
    rel_path: str,
    doc_type: str,
    enable_ocr: bool = True,
    ocr_fn: OcrFunc | None = None,
) -> ParsedDocument:
    """Parse a GSTR-1 or GSTR-3B PDF summary."""
    pages, used_ocr, warnings = extract_pdf_pages(path, enable_ocr=enable_ocr, ocr_fn=ocr_fn)
    doc = ParsedDocument(file=rel_path, doc_type=doc_type, used_ocr=used_ocr, warnings=warnings)
    extractor = "ocr" if used_ocr else "deterministic"

    prefix = "gstr1" if doc_type == "gstr1_pdf" else "gstr3b"
    turnover_primary = re.compile(
        r"(?:Total\s+Outward\s+Taxable\s+Supplies|Total\s+Taxable\s+Value|Outward\s+taxable\s+supplies\s*\(other\s+than\s+zero\s+rated[^\)]*\))[^0-9\n]{0,40}([0-9,]+(?:\.\d{1,2})?)",
        re.IGNORECASE,
    )
    turnover_fallback = re.compile(
        r"(?:3\.1\(a\)|Table\s*4A)[^\n]{0,80}?(?:Rs\.?|INR|₹|:)\s*([0-9,]+(?:\.\d{1,2})?)",
        re.IGNORECASE,
    )
    tax_patterns = [
        re.compile(r"(?:Total\s+Tax\s+Liability|Total\s+Output\s+Tax|Total\s+GST\s+Liability)[^0-9\n]{0,40}([0-9,]+(?:\.\d{1,2})?)", re.IGNORECASE),
    ]
    itc_patterns = [
        re.compile(r"(?:Net\s+ITC\s+Available|Total\s+ITC\s+Claimed|Eligible\s+ITC)[^0-9\n]{0,40}([0-9,]+(?:\.\d{1,2})?)", re.IGNORECASE),
    ]

    found_gstin = False
    found_turnover = False
    found_tax = False
    found_itc = False

    for page_num, text in pages:
        if not found_gstin:
            m = _GSTIN_RE.search(text)
            if m:
                found_gstin = True
                doc.fields.append(
                    ExtractedField(
                        name="gstin",
                        value=m.group(1),
                        unit="text",
                        extractor=extractor,
                        citation=Citation(
                            file=rel_path,
                            location=f"page {page_num}",
                            page=page_num,
                            snippet=make_snippet(m.group(0)),
                        ),
                    )
                )

        for line in text.splitlines():
            if not found_turnover:
                m = turnover_primary.search(line)
                if m:
                    val = parse_indian_number(m.group(1))
                    if val is not None and val > 0:
                        found_turnover = True
                        doc.fields.append(
                            ExtractedField(
                                name=f"{prefix}_pdf_taxable_turnover",
                                value=round(val, 2),
                                unit="INR",
                                extractor=extractor,
                                citation=Citation(
                                    file=rel_path,
                                    location=f"page {page_num}",
                                    page=page_num,
                                    snippet=make_snippet(line),
                                ),
                            )
                        )
            if not found_tax:
                for pat in tax_patterns:
                    m = pat.search(line)
                    if m:
                        val = parse_indian_number(m.group(1))
                        if val is not None and val > 0:
                            found_tax = True
                            doc.fields.append(
                                ExtractedField(
                                    name=f"{prefix}_pdf_total_tax",
                                    value=round(val, 2),
                                    unit="INR",
                                    extractor=extractor,
                                    citation=Citation(
                                        file=rel_path,
                                        location=f"page {page_num}",
                                        page=page_num,
                                        snippet=make_snippet(line),
                                    ),
                                )
                            )
                            break
            if doc_type == "gstr3b_pdf" and not found_itc:
                for pat in itc_patterns:
                    m = pat.search(line)
                    if m:
                        val = parse_indian_number(m.group(1))
                        if val is not None and val > 0:
                            found_itc = True
                            doc.fields.append(
                                ExtractedField(
                                    name="gstr3b_pdf_itc_claimed",
                                    value=round(val, 2),
                                    unit="INR",
                                    extractor=extractor,
                                    citation=Citation(
                                        file=rel_path,
                                        location=f"page {page_num}",
                                        page=page_num,
                                        snippet=make_snippet(line),
                                    ),
                                )
                            )
                            break

    if not found_turnover:
        for page_num, text in pages:
            for line in text.splitlines():
                m = turnover_fallback.search(line)
                if m:
                    val = parse_indian_number(m.group(1))
                    if val is not None and val > 0:
                        doc.fields.append(
                            ExtractedField(
                                name=f"{prefix}_pdf_taxable_turnover",
                                value=round(val, 2),
                                unit="INR",
                                extractor=extractor,
                                citation=Citation(
                                    file=rel_path,
                                    location=f"page {page_num}",
                                    page=page_num,
                                    snippet=make_snippet(line),
                                ),
                            )
                        )
                        found_turnover = True
                        break
            if found_turnover:
                break

    return doc
