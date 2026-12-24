"""Generate a realistic synthetic Indian M&A/PE deal room with planted discrepancies.

All identifiers (PAN, GSTIN, CIN, account numbers, company and person names) are
explicitly DUMMY synthetic data. No real client data is used.
"""

from __future__ import annotations

import json
from pathlib import Path

import openpyxl
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parent
ROOM = ROOT / "synthetic_company"

COMPANY = "Kaveri Precision Components Private Limited (DUMMY)"
PAN = "DUMMY0000K"
GSTIN = "27DUMMY0000K1Z0"
CIN = "U29999MH2019PTC000000"


def _write_pdf(path: Path, pages: list[list[str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(path), pagesize=A4)
    width, height = A4
    for lines in pages:
        y = height - 48
        c.setFont("Courier", 9)
        for line in lines:
            if y < 48:
                c.showPage()
                c.setFont("Courier", 9)
                y = height - 48
            c.drawString(36, y, line)
            y -= 14
        c.showPage()
    c.save()


def _write_scanned_pdf(path: Path, lines: list[str]) -> None:
    """Create a genuine image-only PDF with zero selectable text to test OCR."""
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (1240, 1754), color="white")
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default()
    y = 60
    for line in lines:
        draw.text((50, y), line, fill="black", font=font)
        y += 28
    tmp_png = path.with_suffix(".tmp.png")
    img.save(tmp_png)
    try:
        c = canvas.Canvas(str(path), pagesize=A4)
        w, h = A4
        c.drawImage(str(tmp_png), 0, 0, width=w, height=h)
        c.showPage()
        c.save()
    finally:
        if tmp_png.exists():
            tmp_png.unlink()


def generate_all() -> None:
    for sub in ("01_gst", "02_itr", "03_mca", "04_tally", "05_bank"):
        (ROOM / sub).mkdir(parents=True, exist_ok=True)

    # 1. GST: GSTR-1 JSON (Total taxable outward supplies = 14,85,00,000)
    gstr1_json = {
        "gstin": GSTIN,
        "fp": "032025",
        "note": "SYNTHETIC DUMMY DATA FOR TESTING ONLY",
        "b2b": [
            {
                "ctin": "27DUMMY0001A1Z1",
                "inv": [
                    {
                        "inum": "KPC/24-25/001",
                        "idt": "15-06-2024",
                        "val": 82600000.00,
                        "itms": [{"num": 1, "itm_det": {"rt": 18, "txval": 70000000.00, "iamt": 0.0, "camt": 6300000.00, "samt": 6300000.00}}],
                    },
                    {
                        "inum": "KPC/24-25/002",
                        "idt": "18-11-2024",
                        "val": 66080000.00,
                        "itms": [{"num": 1, "itm_det": {"rt": 18, "txval": 56000000.00, "iamt": 10080000.00, "camt": 0.0, "samt": 0.0}}],
                    },
                ],
            }
        ],
        "b2cs": [{"sply_ty": "INTRA", "rt": 18, "txval": 4500000.00, "camt": 405000.00, "samt": 405000.00}],
        "exp": [
            {
                "exp_typ": "WOPAY",
                "inv": [{"inum": "EXP/24-25/01", "idt": "10-01-2025", "val": 22000000.00, "itms": [{"txval": 22000000.00}]}],
            }
        ],
        "cdnr": [
            {
                "ctin": "27DUMMY0001A1Z1",
                "nt": [
                    {
                        "ntty": "C",
                        "nt_num": "CN/24-25/01",
                        "itms": [{"num": 1, "itm_det": {"rt": 18, "txval": 4000000.00}}],
                    }
                ],
            }
        ],
    }
    # 70,000,000 + 56,000,000 + 4,500,000 + 22,000,000 - 4,000,000 = 148,500,000
    (ROOM / "01_gst" / f"GSTR1_{GSTIN}_FY2024_25.json").write_text(json.dumps(gstr1_json, indent=2), encoding="utf-8")

    # 2. GST: GSTR-3B JSON (Total outward supplies = 14,12,00,000 -> planted 73L mismatch vs GSTR-1)
    gstr3b_json = {
        "gstin": GSTIN,
        "ret_period": "032025",
        "note": "SYNTHETIC DUMMY DATA FOR TESTING ONLY",
        "sup_details": {
            "osup_det": {"txval": 119200000.00, "iamt": 10080000.00, "camt": 5688000.00, "samt": 5688000.00},
            "osup_zero": {"txval": 22000000.00, "iamt": 0.0},
            "osup_nil_exmp": {"txval": 0.0},
        },
        "itc_elg": {
            "itc_net": {"iamt": 6250000.00, "camt": 4000000.00, "samt": 4000000.00},
        },
    }
    (ROOM / "01_gst" / f"GSTR3B_{GSTIN}_FY2024_25.json").write_text(json.dumps(gstr3b_json, indent=2), encoding="utf-8")

    # 3. GST PDFs
    _write_pdf(
        ROOM / "01_gst" / "GSTR1_Summary_FY2024_25.pdf",
        [
            [
                "FORM GSTR-1 ANNUAL SUMMARY (SYNTHETIC DUMMY DATA)",
                f"Legal Name: {COMPANY}",
                f"GSTIN: {GSTIN}",
                "Financial Year: 2024-25",
                "------------------------------------------------------------------------",
                "Table 4A - B2B Taxable Supplies          : Rs. 12,60,00,000.00",
                "Table 7  - B2CS Supplies                 : Rs.    45,00,000.00",
                "Table 6A - Export Supplies (WOPAY)       : Rs.  2,20,00,000.00",
                "Table 9B - Credit Notes (Less)           : Rs.   (40,00,000.00)",
                "Total Outward Taxable Supplies           : Rs. 14,85,00,000.00",
                "Total Output Tax Liability               : Rs.  2,34,90,000.00",
            ]
        ],
    )
    _write_pdf(
        ROOM / "01_gst" / "GSTR3B_Summary_FY2024_25.pdf",
        [
            [
                "FORM GSTR-3B ANNUAL SUMMARY (SYNTHETIC DUMMY DATA)",
                f"Legal Name: {COMPANY}",
                f"GSTIN: {GSTIN}",
                "Financial Year: 2024-25",
                "------------------------------------------------------------------------",
                "3.1(a) Outward taxable supplies          : Rs. 11,92,00,000.00",
                "3.1(b) Zero rated supplies (Exports)     : Rs.  2,20,00,000.00",
                "Total Outward Taxable Supplies           : Rs. 14,12,00,000.00",
                "Total Output Tax Liability               : Rs.  2,14,56,000.00",
                "Net ITC Available                        : Rs.  1,42,50,000.00",
            ]
        ],
    )

    # 4. ITR: ITR-6 JSON + Acknowledgement PDF + Computation PDF
    itr_json = {
        "ITR": {
            "ITR6": {
                "Form_ITR6": {"AssessmentYear": "2025-26", "FormName": "ITR-6"},
                "PartA_GEN1": {
                    "OrgFirmInfo": {
                        "PAN": PAN,
                        "AssesseeName": {"SurNameOrOrgName": COMPANY},
                    }
                },
                "PartA_PL": {
                    "CreditsToPL": {"TotRevenueFrmOperations": 141200000.00},
                    "ProfitBeforeTax": 18640000.00,
                },
                "PartB_TI": {"TotalIncome": 19210000.00},
                "PartB_TTI": {"ComputationOfTaxLiability": {"GrossTaxLiability": 4834773.00}},
            }
        }
    }
    (ROOM / "02_itr" / "ITR6_FY2024_25.json").write_text(json.dumps(itr_json, indent=2), encoding="utf-8")

    _write_pdf(
        ROOM / "02_itr" / "ITR_Acknowledgement_AY2025_26.pdf",
        [
            [
                "INDIAN INCOME TAX RETURN ACKNOWLEDGEMENT (ITR-V) - SYNTHETIC DUMMY",
                f"Name                  : {COMPANY}",
                f"PAN                   : {PAN}",
                "Assessment Year       : 2025-26",
                "Form Number           : ITR-6",
                "Acknowledgement No.   : 999900001111222",
                "------------------------------------------------------------------------",
                "Total Income          : Rs. 1,92,10,000.00",
                "Total Tax Payable     : Rs.   48,34,773.00",
            ]
        ],
    )
    _write_pdf(
        ROOM / "02_itr" / "ITR_Computation_FY2024_25.pdf",
        [
            [
                "STATEMENT OF COMPUTATION OF TOTAL INCOME (SYNTHETIC DUMMY)",
                f"Assessee              : {COMPANY}",
                f"PAN                   : {PAN}",
                "Assessment Year       : 2025-26 (FY 2024-25)",
                "------------------------------------------------------------------------",
                "Revenue from Operations    : Rs. 14,12,00,000.00",
                "Net Profit Before Tax      : Rs.  1,86,40,000.00",
                "Disallowances u/s 43B      : Rs.     5,70,000.00",
                "Total Taxable Income       : Rs.  1,92,10,000.00",
                "Gross Tax Liability        : Rs.    48,34,773.00",
            ]
        ],
    )

    # 5. MCA: Master Data, AOC-4, MGT-7 PDFs
    _write_pdf(
        ROOM / "03_mca" / "MCA_Master_Data.pdf",
        [
            [
                "MINISTRY OF CORPORATE AFFAIRS - COMPANY MASTER DATA (SYNTHETIC DUMMY)",
                f"CIN                       : {CIN}",
                f"Company Name              : {COMPANY}",
                "ROC Code                  : RoC-Pune",
                "Date of Incorporation     : 14/05/2019",
                "Authorised Capital (Rs)   : 2,00,00,000.00",
                "Paid-up Capital (Rs)      : 1,50,00,000.00",
                "Company Status            : Active",
                "Registered Address        : Plot D-42, Chakan MIDC, Pune, Maharashtra 410501 (DUMMY)",
                "Directors                 : Vikram Deshmukh (DIN: 00000001), Ananya Joshi (DIN: 00000002)",
            ]
        ],
    )
    _write_pdf(
        ROOM / "03_mca" / "AOC4_FY2024_25.pdf",
        [
            [
                "FORM AOC-4 - FILING OF FINANCIAL STATEMENTS (SYNTHETIC DUMMY)",
                f"CIN                       : {CIN}",
                f"Company Name              : {COMPANY}",
                "Financial Year            : 2024-25",
                "------------------------------------------------------------------------",
                "Revenue from Operations   : Rs. 13,40,00,000.00",
                "Profit After Tax          : Rs.  1,38,05,227.00",
                "Total Assets              : Rs. 11,80,00,000.00",
            ],
            [
                "NOTE 24: RELATED PARTY DISCLOSURES (AS-18) - SYNTHETIC DUMMY",
                "Name of Related Party | Relationship | Amount (INR)",
                "1. Kaveri Logistics LLP | Entity controlled by Director | 62,00,000.00",
                "2. Meera Deshmukh | Relative of Director (KMP) | 12,00,000.00",
                "3. Deccan Tooling Solutions Pvt Ltd | Associate Company | 35,00,000.00",
                "Declaration: Synthetic dummy filing for software testing.",
            ],
        ],
    )
    _write_pdf(
        ROOM / "03_mca" / "MGT7_FY2024_25.pdf",
        [
            [
                "FORM MGT-7 - ANNUAL RETURN (SYNTHETIC DUMMY)",
                f"CIN                       : {CIN}",
                f"Company Name              : {COMPANY}",
                "Financial Year            : 2024-25",
                "------------------------------------------------------------------------",
                "Turnover of the company   : Rs. 13,40,00,000.00",
                "Net Worth                 : Rs.  6,45,00,000.00",
                "",
                "Associate Companies and Related Party Entities:",
                "1. Deccan Tooling Solutions Pvt Ltd | Associate Company (26% stake) | 35,00,000.00",
                "2. Kaveri Logistics LLP | Promoter Group Entity | 62,00,000.00",
                "Signatory: Vikram Deshmukh (Director - DUMMY)",
            ]
        ],
    )

    # 6. Tally: XML + Excel Trial Balance (Sales = 13,40,00,000 -> planted mismatch vs GST & ITR)
    tally_ledgers = [
        ("Sales - Domestic OEM", "Sales Accounts", 0.0, 0.0, 112000000.0, -112000000.0),
        ("Sales - Export", "Sales Accounts", 0.0, 0.0, 22000000.0, -22000000.0),
        ("Raw Material Purchases", "Purchase Accounts", 0.0, 74500000.0, 0.0, 74500000.0),
        ("Bharat Auto OEM Ltd", "Sundry Debtors", 8500000.0, 70000000.0, 66000000.0, 12500000.0),
        ("Kaveri Logistics LLP", "Sundry Creditors", -400000.0, 5800000.0, 6200000.0, -800000.0),
        ("Deccan Tooling Solutions Pvt Ltd", "Sundry Creditors", 0.0, 3500000.0, 3500000.0, 0.0),
        ("HDFC Bank - Current A/c", "Bank Accounts", 4200000.0, 124000000.0, 119500000.0, 8700000.0),
        ("Salary and Wages", "Indirect Expenses", 0.0, 18400000.0, 0.0, 18400000.0),
    ]

    xml_lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        "<ENVELOPE><BODY><IMPORTDATA><REQUESTDATA>",
    ]
    for name, parent, op, dr, cr, cl in tally_ledgers:
        xml_lines.append(
            f'  <TALLYMESSAGE><LEDGER NAME="{name}">'
            f"<PARENT>{parent}</PARENT>"
            f"<OPENINGBALANCE>{op:.2f}</OPENINGBALANCE>"
            f"<DEBITTOTAL>{dr:.2f}</DEBITTOTAL>"
            f"<CREDITTOTAL>{cr:.2f}</CREDITTOTAL>"
            f"<CLOSINGBALANCE>{cl:.2f}</CLOSINGBALANCE>"
            f"</LEDGER></TALLYMESSAGE>"
        )
    xml_lines.append("</REQUESTDATA></IMPORTDATA></BODY></ENVELOPE>")
    (ROOM / "04_tally" / "Tally_Export_FY2024_25.xml").write_text("\n".join(xml_lines), encoding="utf-8")

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Trial Balance"
    ws.append([f"{COMPANY} - Trial Balance FY 2024-25 (SYNTHETIC DUMMY)"])
    ws.append([])
    ws.append(["Ledger Name", "Group", "Opening Balance", "Debit", "Credit", "Closing Balance"])
    for name, parent, op, dr, cr, cl in tally_ledgers:
        ws.append([name, parent, op, dr, cr, cl])
    wb.save(ROOM / "04_tally" / "Trial_Balance_and_Ledgers_FY2024_25.xlsx")

    # 7. Bank Statements: Text PDF + Scanned Image-only PDF
    bank_page1 = [
        "HDFC BANK - STATEMENT OF ACCOUNT (SYNTHETIC DUMMY DATA)",
        f"Account Holder : {COMPANY}",
        "Account Number : 50200000000001 (DUMMY)",
        "Period         : 01-04-2024 to 31-03-2025",
        "Date | Narration | Debit | Credit | Balance",
        "------------------------------------------------------------------------",
        "2024-06-20 | NEFT-BHARAT AUTO OEM LTD-1042 | 0.00 | 3,50,00,000.00 | 3,92,00,000.00",
        "2024-07-15 | NEFT-KAVERI LOGISTICS LLP-2210 | 24,50,000.00 | 0.00 | 3,67,50,000.00",
        "2024-09-05 | RTGS-MEERA DESHMUKH-CONSULTANCY-3319 | 12,00,000.00 | 0.00 | 3,55,50,000.00",
        "2024-11-14 | CASH DEPOSIT - BRANCH PUNE MIDC | 0.00 | 4,50,000.00 | 3,60,00,000.00",
        "2024-12-01 | NEFT-KAVERI LOGISTICS LLP-5512 | 15,00,000.00 | 0.00 | 3,45,00,000.00",
    ]
    bank_page2 = [
        "HDFC BANK - STATEMENT OF ACCOUNT (Page 2 - SYNTHETIC DUMMY DATA)",
        "Date | Narration | Debit | Credit | Balance",
        "------------------------------------------------------------------------",
        "2025-01-10 | RTGS-DECCAN TOOLING SOLUTIONS-6601 | 18,50,000.00 | 0.00 | 3,26,50,000.00",
        "2025-01-12 | RTGS-DECCAN TOOLING SOLUTIONS-6609 | 0.00 | 18,40,000.00 | 3,44,90,000.00",
        "2025-02-19 | BY CASH DEP - CHAKAN BRANCH | 0.00 | 6,25,000.00 | 3,51,15,000.00",
        "2025-03-04 | NEFT-KAVERI LOGISTICS LLP-7701 | 9,00,000.00 | 0.00 | 3,42,15,000.00",
        "2025-03-06 | NEFT-KAVERI LOGISTICS LLP-7705 | 0.00 | 9,00,000.00 | 3,51,15,000.00",
        "2025-03-25 | NEFT-BHARAT AUTO OEM LTD-8890 | 0.00 | 3,10,00,000.00 | 6,61,15,000.00",
    ]
    _write_pdf(ROOM / "05_bank" / "Bank_Statement_HDFC_FY2024_25.pdf", [bank_page1, bank_page2])

    # Scanned image-only bank statement (tests OCR detection & optional OCR extraction)
    _write_scanned_pdf(
        ROOM / "05_bank" / "Bank_Statement_Scanned_Q4_FY25.pdf",
        [
            "ICICI BANK - SCANNED STATEMENT (SYNTHETIC DUMMY)",
            "Account Number : 00040500000099",
            "Date | Narration | Debit | Credit | Balance",
            "2025-03-10 | NEFT-WESTERN STEEL TRADERS-901 | 5,00,000.00 | 0.00 | 12,40,000.00",
            "2025-03-18 | CASH DEPOSIT - PUNE CAMP | 0.00 | 2,50,000.00 | 14,90,000.00",
        ],
    )

    # 8. Ground-truth Answer Key
    answer_key = {
        "company_name": COMPANY,
        "identifiers": {"pan": PAN, "gstin": GSTIN, "cin": CIN},
        "expected_fields": {
            "gstr1_taxable_turnover": 148500000.0,
            "gstr3b_taxable_turnover": 141200000.0,
            "gstr3b_itc_claimed": 14250000.0,
            "itr_revenue_from_operations": 141200000.0,
            "itr_profit_before_tax": 18640000.0,
            "itr_total_income": 19210000.0,
            "itr_tax_payable": 4834773.0,
            "authorized_capital": 20000000.0,
            "paid_up_capital": 15000000.0,
            "mca_revenue_from_operations": 134000000.0,
            "mca_profit_after_tax": 13805227.0,
            "mca_net_worth": 64500000.0,
            "tally_sales_turnover": 134000000.0,
            "tally_excel_sales_turnover": 134000000.0,
        },
        "expected_related_parties": [
            "Kaveri Logistics LLP",
            "Meera Deshmukh",
            "Deccan Tooling Solutions Pvt Ltd",
        ],
        "expected_flag_counts": {
            "gstr1_vs_gstr3b_mismatch": 1,
            "turnover_gst_vs_itr": 1,
            "turnover_gst_vs_tally": 1,
            "turnover_itr_vs_tally": 1,
            "related_party_bank_match": 3,
            "related_party_tally_match": 2,
            "large_cash_deposit": 2,
            "round_tripping_hint": 2,
        },
    }
    (ROOT / "answer_key.json").write_text(json.dumps(answer_key, indent=2), encoding="utf-8")
    print(f"Generated synthetic data room at {ROOM} and answer key at {ROOT / 'answer_key.json'}")


if __name__ == "__main__":
    generate_all()
