"""Parsers for Tally Prime / ERP 9 exports: XML and Excel Trial Balance/Ledgers."""

from __future__ import annotations

from pathlib import Path

import defusedxml.ElementTree as ET
import openpyxl

from india_dataroom_parser.models import Citation, ExtractedField, LedgerEntry, ParsedDocument
from india_dataroom_parser.utils import make_snippet, parse_indian_number


def parse_tally_xml(path: Path, rel_path: str) -> ParsedDocument:
    """Parse Tally XML ledger export."""
    tree = ET.parse(str(path))
    root = tree.getroot()
    doc = ParsedDocument(file=rel_path, doc_type="tally_xml")

    sales_total = 0.0
    sales_names: list[str] = []

    for idx, ledger_el in enumerate(root.iter("LEDGER"), start=1):
        name = ledger_el.attrib.get("NAME") or (ledger_el.findtext("NAME") or "").strip()
        if not name:
            continue
        parent = (ledger_el.findtext("PARENT") or "").strip()
        opening = parse_indian_number(ledger_el.findtext("OPENINGBALANCE")) or 0.0
        closing = parse_indian_number(ledger_el.findtext("CLOSINGBALANCE")) or 0.0
        debit = parse_indian_number(ledger_el.findtext("DEBITTOTAL")) or 0.0
        credit = parse_indian_number(ledger_el.findtext("CREDITTOTAL")) or 0.0

        loc = f"xml://LEDGER[@NAME='{name}']"
        snippet = f"LEDGER '{name}' (Parent: {parent}) Opening={opening:,.2f} Closing={closing:,.2f}"
        cit = Citation(file=rel_path, location=loc, snippet=make_snippet(snippet))

        doc.ledgers.append(
            LedgerEntry(
                name=name,
                group=parent,
                opening_balance=round(opening, 2),
                debit_total=round(debit, 2),
                credit_total=round(credit, 2),
                closing_balance=round(closing, 2),
                citation=cit,
            )
        )

        if "sales" in parent.lower():
            sales_total += abs(closing)
            sales_names.append(name)

    if sales_total > 0:
        doc.fields.append(
            ExtractedField(
                name="tally_sales_turnover",
                value=round(sales_total, 2),
                unit="INR",
                citation=Citation(
                    file=rel_path,
                    location="xml://LEDGER[PARENT='Sales Accounts']/CLOSINGBALANCE",
                    snippet=make_snippet(f"Sum of Sales Accounts ({', '.join(sales_names)}) = {sales_total:,.2f}"),
                ),
            )
        )

    doc.fields.append(
        ExtractedField(
            name="tally_ledger_count",
            value=len(doc.ledgers),
            unit="count",
            citation=Citation(file=rel_path, location="xml://LEDGER", snippet=f"{len(doc.ledgers)} Tally ledgers parsed"),
        )
    )
    return doc


def parse_tally_excel(path: Path, rel_path: str) -> ParsedDocument:
    """Parse Tally Excel Trial Balance / Ledger Summary workbook."""
    wb = openpyxl.load_workbook(str(path), data_only=True)
    doc = ParsedDocument(file=rel_path, doc_type="tally_excel")

    sales_total = 0.0
    sales_cells: list[str] = []

    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        header_row = None
        col_map: dict[str, int] = {}

        for r in range(1, min(ws.max_row, 15) + 1):
            row_vals = [str(ws.cell(r, c).value or "").strip().lower() for c in range(1, ws.max_column + 1)]
            if any("ledger" in v or "particulars" in v for v in row_vals) and any(
                "closing" in v or "credit" in v or "debit" in v for v in row_vals
            ):
                header_row = r
                for c, val in enumerate(row_vals, start=1):
                    if "ledger" in val or "particulars" in val:
                        col_map["name"] = c
                    elif "group" in val or "parent" in val:
                        col_map["group"] = c
                    elif "opening" in val:
                        col_map["opening"] = c
                    elif "debit" in val:
                        col_map["debit"] = c
                    elif "credit" in val:
                        col_map["credit"] = c
                    elif "closing" in val:
                        col_map["closing"] = c
                break

        if header_row is None or "name" not in col_map:
            continue

        for r in range(header_row + 1, ws.max_row + 1):
            raw_name = ws.cell(r, col_map["name"]).value
            if not raw_name:
                continue
            name = str(raw_name).strip()
            if name.lower().startswith("total") or name.lower().startswith("grand total"):
                continue

            group = str(ws.cell(r, col_map["group"]).value or "").strip() if "group" in col_map else ""
            opening = parse_indian_number(ws.cell(r, col_map["opening"]).value) if "opening" in col_map else 0.0
            debit = parse_indian_number(ws.cell(r, col_map["debit"]).value) if "debit" in col_map else 0.0
            credit = parse_indian_number(ws.cell(r, col_map["credit"]).value) if "credit" in col_map else 0.0
            closing = parse_indian_number(ws.cell(r, col_map["closing"]).value) if "closing" in col_map else 0.0

            opening = opening or 0.0
            debit = debit or 0.0
            credit = credit or 0.0
            closing = closing or 0.0

            close_col = col_map.get("closing", col_map["name"])
            cell_ref = ws.cell(r, close_col).coordinate
            cit = Citation(
                file=rel_path,
                location=f"sheet '{sheet_name}', cell {cell_ref}",
                sheet=sheet_name,
                cell=cell_ref,
                snippet=make_snippet(f"{name} ({group}) | Dr={debit:,.2f} Cr={credit:,.2f} Closing={closing:,.2f}"),
            )

            doc.ledgers.append(
                LedgerEntry(
                    name=name,
                    group=group,
                    opening_balance=round(opening, 2),
                    debit_total=round(debit, 2),
                    credit_total=round(credit, 2),
                    closing_balance=round(closing, 2),
                    citation=cit,
                )
            )

            if "sales" in group.lower():
                sales_total += abs(closing if closing else credit)
                sales_cells.append(f"{sheet_name}!{cell_ref}")

    if sales_total > 0:
        doc.fields.append(
            ExtractedField(
                name="tally_excel_sales_turnover",
                value=round(sales_total, 2),
                unit="INR",
                citation=Citation(
                    file=rel_path,
                    location=f"cells {', '.join(sales_cells)}",
                    sheet=sales_cells[0].split("!")[0] if sales_cells else None,
                    cell=sales_cells[0].split("!")[1] if sales_cells else None,
                    snippet=make_snippet(f"Excel Trial Balance Sales Accounts sum = {sales_total:,.2f} ({', '.join(sales_cells)})"),
                ),
            )
        )

    return doc
