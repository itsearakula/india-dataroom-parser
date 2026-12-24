"""Parser for Indian Bank Statement PDFs (text-based and scanned via optional OCR)."""

from __future__ import annotations

import re
from pathlib import Path

from india_dataroom_parser.models import BankTransaction, Citation, ExtractedField, ParsedDocument
from india_dataroom_parser.utils import (
    OcrFunc,
    extract_pdf_pages,
    make_snippet,
    parse_date_flexible,
    parse_indian_number,
)

# Standard pipe or whitespace-delimited bank rows:
# 2024-11-14 | CASH DEPOSIT - BRANCH PUNE MIDC | 0.00 | 4,50,000.00 | 32,40,000.00
# or 14-11-2024   NEFT-KAVERI LOGISTICS LLP-8821   24,50,000.00   0.00   18,20,000.00
_PIPE_TXN_RE = re.compile(
    r"^(\d{4}-\d{2}-\d{2}|\d{2}[-/]\d{2}[-/]\d{2,4})\s*\|\s*(.+?)\s*\|\s*([0-9,\.\-]+)\s*\|\s*([0-9,\.\-]+)\s*\|\s*([0-9,\.\-]+)$"
)
_SPACE_TXN_RE = re.compile(
    r"^(\d{4}-\d{2}-\d{2}|\d{2}[-/]\d{2}[-/]\d{2,4})\s+(.+?)\s+([0-9,]+\.\d{2}|-)\s+([0-9,]+\.\d{2}|-)\s+([0-9,]+\.\d{2})$"
)
_CASH_RE = re.compile(r"\b(cash\s+dep(?:osit)?|by\s+cash|cdm\s+dep|self\s+cash|cash\s+credit)\b", re.IGNORECASE)
_COUNTERPARTY_STRIP_RE = re.compile(
    r"^(?:NEFT|RTGS|IMPS|UPI|ACH|ECS|CHQ|TRF|BY\s+TRANSFER|TO\s+TRANSFER)[\s\-/:]+",
    re.IGNORECASE,
)


def _extract_counterparty(narration: str) -> str:
    cleaned = _COUNTERPARTY_STRIP_RE.sub("", narration.strip())
    # Drop trailing reference numbers like -8821 or /REF12345
    cleaned = re.sub(r"[\-/](?:REF|UTR|TXN)?\d{3,}$", "", cleaned, flags=re.IGNORECASE).strip()
    return cleaned


def parse_bank_statement_pdf(
    path: Path,
    rel_path: str,
    enable_ocr: bool = True,
    ocr_fn: OcrFunc | None = None,
) -> ParsedDocument:
    """Parse a bank statement PDF into transactions and summary totals."""
    pages, used_ocr, warnings = extract_pdf_pages(path, enable_ocr=enable_ocr, ocr_fn=ocr_fn)
    doc = ParsedDocument(file=rel_path, doc_type="bank_statement_pdf", used_ocr=used_ocr, warnings=warnings)
    extractor = "ocr" if used_ocr else "deterministic"

    acct_re = re.compile(r"Account\s+(?:Number|No\.?)\s*[:\-]\s*([A-Z0-9*\-]{6,24})", re.IGNORECASE)
    found_acct = False

    total_debits = 0.0
    total_credits = 0.0

    for page_num, text in pages:
        if not found_acct:
            m_acct = acct_re.search(text)
            if m_acct:
                found_acct = True
                doc.fields.append(
                    ExtractedField(
                        name="bank_account_number",
                        value=m_acct.group(1),
                        unit="text",
                        extractor=extractor,
                        citation=Citation(file=rel_path, location=f"page {page_num}", page=page_num, snippet=make_snippet(m_acct.group(0))),
                    )
                )

        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            m = _PIPE_TXN_RE.match(line) or _SPACE_TXN_RE.match(line)
            if not m:
                continue

            iso_date = parse_date_flexible(m.group(1))
            if not iso_date:
                continue
            narration = m.group(2).strip()
            debit = parse_indian_number(m.group(3)) or 0.0
            credit = parse_indian_number(m.group(4)) or 0.0
            balance = parse_indian_number(m.group(5))

            is_cash = bool(_CASH_RE.search(narration))
            counterparty = _extract_counterparty(narration)

            total_debits += debit
            total_credits += credit

            doc.transactions.append(
                BankTransaction(
                    date=iso_date,
                    narration=narration,
                    counterparty=counterparty,
                    debit=round(debit, 2),
                    credit=round(credit, 2),
                    balance=round(balance, 2) if balance is not None else None,
                    is_cash=is_cash,
                    citation=Citation(
                        file=rel_path,
                        location=f"page {page_num}",
                        page=page_num,
                        snippet=make_snippet(line),
                    ),
                )
            )

    if doc.transactions:
        doc.fields.append(
            ExtractedField(
                name="bank_total_credits",
                value=round(total_credits, 2),
                unit="INR",
                extractor=extractor,
                citation=Citation(
                    file=rel_path,
                    location=f"pages 1-{len(pages)}",
                    page=1,
                    snippet=f"{len(doc.transactions)} transactions parsed; total credits = {total_credits:,.2f}",
                ),
            )
        )
        doc.fields.append(
            ExtractedField(
                name="bank_total_debits",
                value=round(total_debits, 2),
                unit="INR",
                extractor=extractor,
                citation=Citation(
                    file=rel_path,
                    location=f"pages 1-{len(pages)}",
                    page=1,
                    snippet=f"{len(doc.transactions)} transactions parsed; total debits = {total_debits:,.2f}",
                ),
            )
        )

    return doc
