"""Unit tests for individual parsers, OCR hook, and optional LLM fallback."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

from india_dataroom_parser.llm_fallback import LLMConfig
from india_dataroom_parser.parsers import classify_and_parse, detect_doc_type
from india_dataroom_parser.utils import entity_matches, format_inr, parse_indian_number

ROOM = Path(__file__).resolve().parent.parent / "examples" / "synthetic_company"


def test_parse_indian_number_formats() -> None:
    assert parse_indian_number("14,85,00,000.00") == 148_500_000.0
    assert parse_indian_number("Rs. 14.85 Cr") == 148_500_000.0
    assert parse_indian_number("₹12.5 L") == 1_250_000.0
    assert parse_indian_number("(4,50,000)") == -450_000.0
    assert parse_indian_number("-") is None
    assert format_inr(148_500_000) == "₹14,85,00,000"


def test_entity_matches() -> None:
    assert entity_matches("Kaveri Logistics LLP", "NEFT-KAVERI LOGISTICS LLP-2210")
    assert entity_matches("Deccan Tooling Solutions Pvt Ltd", "RTGS-DECCAN TOOLING SOLUTIONS-6601")
    assert entity_matches("Meera Deshmukh", "RTGS-MEERA DESHMUKH-CONSULTANCY-3319")
    assert not entity_matches("Kaveri Logistics LLP", "NEFT-BHARAT AUTO OEM LTD-1042")


def test_gst_parsers_json_and_pdf() -> None:
    g1_json = classify_and_parse(ROOM / "01_gst" / "GSTR1_27DUMMY0000K1Z0_FY2024_25.json", "01_gst/GSTR1_27DUMMY0000K1Z0_FY2024_25.json")
    assert g1_json.doc_type == "gstr1_json"
    assert g1_json.get_field("gstr1_taxable_turnover").value == 148_500_000.0
    assert "json:$" in g1_json.get_field("gstr1_taxable_turnover").citation.location

    g3b_json = classify_and_parse(ROOM / "01_gst" / "GSTR3B_27DUMMY0000K1Z0_FY2024_25.json", "01_gst/GSTR3B_27DUMMY0000K1Z0_FY2024_25.json")
    assert g3b_json.doc_type == "gstr3b_json"
    assert g3b_json.get_field("gstr3b_taxable_turnover").value == 141_200_000.0
    assert g3b_json.get_field("gstr3b_itc_claimed").value == 14_250_000.0

    g1_pdf = classify_and_parse(ROOM / "01_gst" / "GSTR1_Summary_FY2024_25.pdf", "01_gst/GSTR1_Summary_FY2024_25.pdf")
    assert g1_pdf.get_field("gstr1_pdf_taxable_turnover").value == 148_500_000.0
    assert g1_pdf.get_field("gstr1_pdf_taxable_turnover").citation.page == 1

    g3b_pdf = classify_and_parse(ROOM / "01_gst" / "GSTR3B_Summary_FY2024_25.pdf", "01_gst/GSTR3B_Summary_FY2024_25.pdf")
    assert g3b_pdf.get_field("gstr3b_pdf_taxable_turnover").value == 141_200_000.0


def test_itr_parsers() -> None:
    itr_json = classify_and_parse(ROOM / "02_itr" / "ITR6_FY2024_25.json", "02_itr/ITR6_FY2024_25.json")
    assert itr_json.get_field("itr_revenue_from_operations").value == 141_200_000.0
    assert itr_json.get_field("pan").value == "DUMMY0000K"

    ack = classify_and_parse(ROOM / "02_itr" / "ITR_Acknowledgement_AY2025_26.pdf", "02_itr/ITR_Acknowledgement_AY2025_26.pdf")
    assert ack.get_field("acknowledgement_number").value == "999900001111222"
    assert ack.get_field("itr_total_income").value == 19_210_000.0

    comp = classify_and_parse(ROOM / "02_itr" / "ITR_Computation_FY2024_25.pdf", "02_itr/ITR_Computation_FY2024_25.pdf")
    assert comp.get_field("itr_revenue_from_operations").value == 141_200_000.0


def test_mca_parsers_and_related_parties() -> None:
    master = classify_and_parse(ROOM / "03_mca" / "MCA_Master_Data.pdf", "03_mca/MCA_Master_Data.pdf")
    assert master.get_field("cin").value == "U29999MH2019PTC000000"
    assert master.get_field("paid_up_capital").value == 15_000_000.0

    aoc4 = classify_and_parse(ROOM / "03_mca" / "AOC4_FY2024_25.pdf", "03_mca/AOC4_FY2024_25.pdf")
    assert aoc4.get_field("mca_revenue_from_operations").value == 134_000_000.0
    assert len(aoc4.related_parties) == 3
    assert all(rp.citation.page == 2 for rp in aoc4.related_parties)

    mgt7 = classify_and_parse(ROOM / "03_mca" / "MGT7_FY2024_25.pdf", "03_mca/MGT7_FY2024_25.pdf")
    assert mgt7.get_field("mca_net_worth").value == 64_500_000.0
    assert len(mgt7.related_parties) == 2


def test_tally_xml_and_excel_citations() -> None:
    xml_doc = classify_and_parse(ROOM / "04_tally" / "Tally_Export_FY2024_25.xml", "04_tally/Tally_Export_FY2024_25.xml")
    assert xml_doc.get_field("tally_sales_turnover").value == 134_000_000.0
    assert len(xml_doc.ledgers) == 8

    xlsx_doc = classify_and_parse(ROOM / "04_tally" / "Trial_Balance_and_Ledgers_FY2024_25.xlsx", "04_tally/Trial_Balance_and_Ledgers_FY2024_25.xlsx")
    assert xlsx_doc.get_field("tally_excel_sales_turnover").value == 134_000_000.0
    assert xlsx_doc.ledgers[0].citation.sheet == "Trial Balance"
    assert xlsx_doc.ledgers[0].citation.cell is not None


def test_scanned_bank_pdf_ocr_hook() -> None:
    scanned = ROOM / "05_bank" / "Bank_Statement_Scanned_Q4_FY25.pdf"
    assert detect_doc_type(scanned) == "bank_statement_pdf"

    def fake_ocr(_path: Path, _page_idx: int) -> str:
        return (
            "ICICI BANK - SCANNED STATEMENT\n"
            "Account Number : 00040500000099\n"
            "2025-03-10 | NEFT-WESTERN STEEL TRADERS-901 | 5,00,000.00 | 0.00 | 12,40,000.00\n"
            "2025-03-18 | CASH DEPOSIT - PUNE CAMP | 0.00 | 2,50,000.00 | 14,90,000.00\n"
        )

    doc = classify_and_parse(scanned, "05_bank/Bank_Statement_Scanned_Q4_FY25.pdf", enable_ocr=True, ocr_fn=fake_ocr)
    assert doc.used_ocr is True
    assert len(doc.transactions) == 2
    assert doc.transactions[1].is_cash is True
    assert doc.transactions[1].credit == 250_000.0


def test_optional_llm_fallback_mock(tmp_path: Path) -> None:
    from reportlab.pdfgen import canvas

    messy_pdf = tmp_path / "messy_unlabeled_doc.pdf"
    c = canvas.Canvas(str(messy_pdf))
    c.drawString(50, 750, "Unstructured vendor memo: annual sales approx 9.2 crore")
    c.save()

    fake_resp_body = json.dumps(
        {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "fields": [
                                    {
                                        "name": "estimated_sales",
                                        "value": 92000000.0,
                                        "unit": "INR",
                                        "page": 1,
                                        "snippet": "annual sales approx 9.2 crore",
                                    }
                                ]
                            }
                        )
                    }
                }
            ]
        }
    ).encode("utf-8")

    class _FakeResp:
        def read(self) -> bytes:
            return fake_resp_body

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    cfg = LLMConfig(enabled=True, base_url="http://localhost:11434/v1", model="qwen2.5:7b")
    with patch("urllib.request.urlopen", return_value=_FakeResp()):
        doc = classify_and_parse(messy_pdf, "messy_unlabeled_doc.pdf", llm_config=cfg)

    assert doc.used_llm is True
    f = doc.get_field("estimated_sales")
    assert f is not None and f.value == 92_000_000.0
    assert f.extractor == "llm_fallback"
