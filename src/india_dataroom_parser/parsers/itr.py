"""Parsers for Indian Income Tax Returns (ITR JSON, Acknowledgement & Computation PDFs)."""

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

_PAN_RE = re.compile(r"\b([A-Z]{5}\d{4}[A-Z])\b")


def _dig(data: dict[str, Any], *keys: str) -> Any:
    cur: Any = data
    for k in keys:
        if isinstance(cur, dict) and k in cur:
            cur = cur[k]
        else:
            return None
    return cur


def parse_itr_json(path: Path, rel_path: str) -> ParsedDocument:
    """Parse Income Tax portal ITR JSON (ITR-6 / ITR-3 / ITR-5)."""
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    doc = ParsedDocument(file=rel_path, doc_type="itr_json")

    itr_root = data.get("ITR", data)
    form_key = next((k for k in ("ITR6", "ITR5", "ITR3", "ITR4") if k in itr_root), None)
    body = itr_root[form_key] if form_key else itr_root
    base_path = f"json:$.ITR.{form_key}" if form_key else "json:$"

    pan = (
        _dig(body, "PartA_GEN1", "OrgFirmInfo", "PAN")
        or _dig(body, "PartA_GEN1", "PersonalInfo", "PAN")
        or data.get("pan")
    )
    if pan:
        doc.fields.append(
            ExtractedField(
                name="pan",
                value=str(pan),
                unit="text",
                citation=Citation(file=rel_path, location=f"{base_path}.PartA_GEN1.PAN", snippet=f'"PAN": "{pan}"'),
            )
        )

    company = (
        _dig(body, "PartA_GEN1", "OrgFirmInfo", "AssesseeName", "SurNameOrOrgName")
        or data.get("assessee_name")
    )
    if company:
        doc.fields.append(
            ExtractedField(
                name="company_name",
                value=str(company),
                unit="text",
                citation=Citation(
                    file=rel_path,
                    location=f"{base_path}.PartA_GEN1.OrgFirmInfo.AssesseeName",
                    snippet=f'"SurNameOrOrgName": "{company}"',
                ),
            )
        )

    ay = _dig(body, "Form_ITR6", "AssessmentYear") or _dig(body, "AssessmentYear") or data.get("assessment_year")
    if ay:
        doc.fields.append(
            ExtractedField(
                name="assessment_year",
                value=str(ay),
                unit="text",
                citation=Citation(file=rel_path, location=f"{base_path}.AssessmentYear", snippet=f'"AssessmentYear": "{ay}"'),
            )
        )

    revenue = (
        _dig(body, "PartA_PL", "CreditsToPL", "TotRevenueFrmOperations")
        or _dig(body, "PartA_PL", "CreditsToPL", "SalesGrossReceiptsOfBusiness")
        or data.get("revenue_from_operations")
    )
    if revenue is not None:
        val = parse_indian_number(revenue)
        if val is not None:
            doc.fields.append(
                ExtractedField(
                    name="itr_revenue_from_operations",
                    value=round(val, 2),
                    unit="INR",
                    citation=Citation(
                        file=rel_path,
                        location=f"{base_path}.PartA_PL.CreditsToPL.TotRevenueFrmOperations",
                        snippet=f'"TotRevenueFrmOperations": {val:,.2f}',
                    ),
                )
            )

    pbt = _dig(body, "PartA_PL", "ProfitBeforeTax") or data.get("profit_before_tax")
    if pbt is not None:
        val = parse_indian_number(pbt)
        if val is not None:
            doc.fields.append(
                ExtractedField(
                    name="itr_profit_before_tax",
                    value=round(val, 2),
                    unit="INR",
                    citation=Citation(
                        file=rel_path,
                        location=f"{base_path}.PartA_PL.ProfitBeforeTax",
                        snippet=f'"ProfitBeforeTax": {val:,.2f}',
                    ),
                )
            )

    total_income = _dig(body, "PartB_TI", "TotalIncome") or data.get("total_income")
    if total_income is not None:
        val = parse_indian_number(total_income)
        if val is not None:
            doc.fields.append(
                ExtractedField(
                    name="itr_total_income",
                    value=round(val, 2),
                    unit="INR",
                    citation=Citation(
                        file=rel_path,
                        location=f"{base_path}.PartB_TI.TotalIncome",
                        snippet=f'"TotalIncome": {val:,.2f}',
                    ),
                )
            )

    tax_payable = (
        _dig(body, "PartB_TTI", "ComputationOfTaxLiability", "GrossTaxLiability")
        or data.get("tax_payable")
    )
    if tax_payable is not None:
        val = parse_indian_number(tax_payable)
        if val is not None:
            doc.fields.append(
                ExtractedField(
                    name="itr_tax_payable",
                    value=round(val, 2),
                    unit="INR",
                    citation=Citation(
                        file=rel_path,
                        location=f"{base_path}.PartB_TTI.ComputationOfTaxLiability.GrossTaxLiability",
                        snippet=f'"GrossTaxLiability": {val:,.2f}',
                    ),
                )
            )

    return doc


def parse_itr_pdf(
    path: Path,
    rel_path: str,
    doc_type: str,
    enable_ocr: bool = True,
    ocr_fn: OcrFunc | None = None,
) -> ParsedDocument:
    """Parse ITR Acknowledgement (ITR-V) or ITR Computation PDF."""
    pages, used_ocr, warnings = extract_pdf_pages(path, enable_ocr=enable_ocr, ocr_fn=ocr_fn)
    doc = ParsedDocument(file=rel_path, doc_type=doc_type, used_ocr=used_ocr, warnings=warnings)
    extractor = "ocr" if used_ocr else "deterministic"

    patterns: list[tuple[str, str, re.Pattern[str]]] = [
        ("assessment_year", "text", re.compile(r"Assessment\s+Year\s*[:\-]\s*([0-9]{4}[\-–][0-9]{2,4})", re.IGNORECASE)),
        ("acknowledgement_number", "text", re.compile(r"Acknowledgement\s+(?:Number|No\.?)\s*[:\-]\s*([0-9]{10,20})", re.IGNORECASE)),
        ("itr_revenue_from_operations", "INR", re.compile(r"(?:Revenue\s+from\s+Operations|Gross\s+Turnover\s*/\s*Receipts|Gross\s+Turnover)[^0-9\n]{0,35}([0-9,]+(?:\.\d{1,2})?)", re.IGNORECASE)),
        ("itr_profit_before_tax", "INR", re.compile(r"(?:Net\s+Profit\s+Before\s+Tax|Profit\s+Before\s+Tax)[^0-9\n]{0,35}([0-9,]+(?:\.\d{1,2})?)", re.IGNORECASE)),
        ("itr_total_income", "INR", re.compile(r"(?:Total\s+Taxable\s+Income|Total\s+Income)[^0-9\n]{0,35}([0-9,]+(?:\.\d{1,2})?)", re.IGNORECASE)),
        ("itr_tax_payable", "INR", re.compile(r"(?:Total\s+Tax\s+Payable|Gross\s+Tax\s+Liability|Net\s+Tax\s+Payable)[^0-9\n]{0,35}([0-9,]+(?:\.\d{1,2})?)", re.IGNORECASE)),
    ]
    seen: set[str] = set()

    for page_num, text in pages:
        if "pan" not in seen:
            m_pan = _PAN_RE.search(text)
            if m_pan:
                seen.add("pan")
                doc.fields.append(
                    ExtractedField(
                        name="pan",
                        value=m_pan.group(1),
                        unit="text",
                        extractor=extractor,
                        citation=Citation(file=rel_path, location=f"page {page_num}", page=page_num, snippet=make_snippet(m_pan.group(0))),
                    )
                )

        for line in text.splitlines():
            for field_name, unit, pat in patterns:
                if field_name in seen:
                    continue
                m = pat.search(line)
                if m:
                    raw = m.group(1)
                    val: Any = parse_indian_number(raw) if unit == "INR" else raw.strip()
                    if val is None:
                        continue
                    if unit == "INR":
                        val = round(float(val), 2)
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
