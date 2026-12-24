# india-dataroom-parser

[![CI](https://github.com/itsearakula/india-dataroom-parser/actions/workflows/ci.yml/badge.svg)](https://github.com/itsearakula/india-dataroom-parser/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![GitHub stars](https://img.shields.io/github/stars/itsearakula/india-dataroom-parser?style=flat)](https://github.com/itsearakula/india-dataroom-parser/stargazers)

Deterministic parser and diligence cross-checker for messy Indian M&A, PE, and credit deal-room files. Turns GST returns, ITRs, MCA filings, Tally exports, and bank statement PDFs into structured JSON/CSV where **every extracted value and every cross-check flag carries exact source citations** (file + page/sheet/cell/JSON-path + verbatim snippet).

![india-dataroom-parser demo](assets/demo.gif)

## Why deterministic first?

Indian diligence rooms are predictable in structure (GSTN portal JSONs, ITR-6 JSONs, Tally XML/Excel exports, MCA AOC-4/MGT-7 PDFs) and unforgiving of hallucinated numbers. `india-dataroom-parser` extracts fields deterministically first, cites every value back to its source, and only invokes an optional local or OpenAI-compatible LLM (Ollama, vLLM, OpenRouter) when a messy PDF yields zero deterministic hits.

## Supported Inputs

| Domain | Formats Supported | Key Extracted Data |
|---|---|---|
| **GST** | GSTR-1 & GSTR-3B portal JSON, GSTR-1/3B summary PDFs | GSTIN, filing period, B2B/B2CS/EXP/CDNR outward taxable supplies, output tax, Net ITC |
| **ITR** | ITR-6/5/3 portal JSON, ITR-V Acknowledgement PDF, Computation PDF | PAN, AY, acknowledgement number, revenue from operations, PBT, total income, tax payable |
| **MCA** | Company Master Data PDF, Form AOC-4 PDF, Form MGT-7 PDF | CIN, status, authorised/paid-up capital, revenue, PAT, net worth, **related-party disclosures** |
| **Tally** | Tally XML export (`defusedxml`), Excel Trial Balance / Ledgers (`openpyxl`) | Ledger names, parent groups, opening/debit/credit/closing balances, Sales Accounts turnover |
| **Bank Statements** | Text PDFs and scanned image-only PDFs (optional Tesseract OCR extra) | Account number, dated transactions, counterparty, debit/credit/balance, cash-deposit detection |

## Cross-Checks (with Citations on Both Sides)

1. **GSTR-1 vs GSTR-3B outward supply mismatch** (configurable tolerance, default `1.0%`)
2. **GST vs ITR vs Tally Books turnover reconciliation** (configurable tolerance, default `2.0%`)
3. **Related-party flags**: related parties disclosed in MCA AOC-4 / MGT-7 matched against counterparties in bank statements and Tally ledgers
4. **Bank statement red flags**:
   - **Large cash deposits** above configurable threshold (default `₹2,00,000`)
   - **Round-tripping hints**: debit followed by a near-identical credit with the same counterparty within a short window (default `<= 5 days`, `<= 2%` amount variance)

## Quickstart

```bash
pip install git+https://github.com/itsearakula/india-dataroom-parser.git
```

Optional OCR extra (requires system `tesseract-ocr`):

```bash
pip install "india-dataroom-parser[ocr] @ git+https://github.com/itsearakula/india-dataroom-parser.git"
```

### CLI

```bash
idp parse examples/synthetic_company --out out/
```

Outputs written to `out/`:
- `report.json` — complete structured JSON with every document, field, transaction, ledger, related party, cross-check flag, and citation
- `fields.csv` — flat table of extracted fields with `file`, `location`, and `snippet`
- `flags.csv` — cross-check flags with `left_citations` and `right_citations`
- `bank_transactions.csv` — parsed bank rows
- `tally_ledgers.csv` — parsed Tally ledgers

### Python API

```python
from india_dataroom_parser import parse_dataroom, export_report
from india_dataroom_parser.crosschecks import CrossCheckConfig

report = parse_dataroom(
    "examples/synthetic_company",
    crosscheck_config=CrossCheckConfig(turnover_tolerance_pct=2.0),
)
export_report(report, "out/")

for flag in report.flags:
    print(flag.severity, flag.title)
    print("  Left :", flag.left_citations[0].file, flag.left_citations[0].location)
    print("  Right:", flag.right_citations[0].file, flag.right_citations[0].location)
```

### Optional Local / OpenAI-Compatible LLM Fallback

For messy, non-standard PDFs where deterministic parsers extract zero fields, enable the optional LLM fallback pointing to a local Ollama/vLLM server (zero data retention) or any OpenAI-compatible endpoint:

```bash
idp parse ./deal-room --out out/ \
  --llm-fallback \
  --llm-base-url http://localhost:11434/v1 \
  --llm-model qwen2.5:7b
```

## Example Output (Synthetic Data Room)

```text
=== india-dataroom-parser ===
Company : Kaveri Precision Components Private Limited (DUMMY)
  GSTIN : 27DUMMY0000K1Z0  [01_gst/GSTR1_27DUMMY0000K1Z0_FY2024_25.json @ json:$.gstin]
  PAN   : DUMMY0000K  [02_itr/ITR6_FY2024_25.json @ json:$.ITR.ITR6.PartA_GEN1.PAN]
  CIN   : U29999MH2019PTC000000  [03_mca/AOC4_FY2024_25.pdf @ page 1]
Parsed  : 14 files | 55 fields | 16 Tally ledgers | 11 bank txns | 5 related parties

CROSS-CHECK FLAGS (13 total, 9 HIGH):
  [HIGH] GSTR-1 vs GSTR-3B outward supply mismatch
      GSTR-1 outward taxable supplies (₹14,85,00,000) differ from GSTR-3B (₹14,12,00,000) by ₹73,00,000 (4.92%), exceeding tolerance of 1.0%.
      Left  -> 01_gst/GSTR1_27DUMMY0000K1Z0_FY2024_25.json (json:$.b2b+$.b2cs+$.exp+$.cdnr)
      Right -> 01_gst/GSTR3B_27DUMMY0000K1Z0_FY2024_25.json (json:$.sup_details.(osup_det+osup_zero+osup_nil_exmp).txval)
  [HIGH] GST vs Tally Books turnover mismatch
      GST turnover (₹14,85,00,000) differs from Tally Books turnover (₹13,40,00,000) by ₹1,45,00,000 (9.76%), exceeding 2.0% tolerance.
      Left  -> 01_gst/GSTR1_27DUMMY0000K1Z0_FY2024_25.json (json:$.b2b+$.b2cs+$.exp+$.cdnr)
      Right -> 04_tally/Tally_Export_FY2024_25.xml (xml://LEDGER[PARENT='Sales Accounts']/CLOSINGBALANCE)
  [HIGH] Related-party bank transfers: Kaveri Logistics LLP
      Related party 'Kaveri Logistics LLP' (Entity controlled by Director) appears in 4 bank transaction(s): debits ₹48,50,000, credits ₹9,00,000.
      Left  -> 03_mca/AOC4_FY2024_25.pdf (page 2)
      Right -> 05_bank/Bank_Statement_HDFC_FY2024_25.pdf (page 1)
  [HIGH] Potential round-tripping with DECCAN TOOLING SOLUTIONS (2d gap)
      Debit of ₹18,50,000 on 2025-01-10 to 'DECCAN TOOLING SOLUTIONS' was followed 2 day(s) later by credit of ₹18,40,000 on 2025-01-12 (0.54% variance).
      Left  -> 05_bank/Bank_Statement_HDFC_FY2024_25.pdf (page 2)
      Right -> 05_bank/Bank_Statement_HDFC_FY2024_25.pdf (page 2)
```

## Accuracy on Synthetic Deal Room

Measured deterministically by `tests/test_accuracy.py` against `examples/answer_key.json` on the bundled synthetic company (`examples/synthetic_company`, 14 files with clearly marked DUMMY identifiers and planted discrepancies):

| Metric | Score | Notes |
|---|---|---|
| Statutory Identifiers (PAN, GSTIN, CIN) | **3 / 3 (100%)** | Exact match with source citations |
| Key Numeric Fields (GST, ITR, MCA, Tally) | **14 / 14 (100%)** | Within ₹1 rounding tolerance |
| Related Parties Extracted (AOC-4 / MGT-7) | **3 / 3 (100%)** | Page-cited disclosures |
| Cross-Check Flag Recall | **13 / 13 (100%)** | All planted mismatches, RPs, cash & round-trips caught |
| Cross-Check Flag Precision | **13 / 13 (100%)** | Zero false positives on synthetic room |
| Citation Coverage (fields + flags) | **100%** | Every field and both sides of every flag cited |

> **Important:** These numbers are on our clean synthetic data room, not real-world client filings. See Limitations below.

## Limitations

- **Bank statement PDFs vary widely by bank**: HDFC, ICICI, SBI, Axis, Kotak, and regional co-operative banks all use different column orders, wrapped narrations, and date formats. The deterministic bank parser handles clean pipe- or space-delimited rows; multi-line wrapped bank PDFs will require bank-specific templates or the optional LLM fallback.
- **Scanned PDFs require Tesseract**: Image-only PDFs are detected automatically and emit a clear warning when `tesseract` is not installed. Low-DPI, skewed, or stamped scans will reduce OCR accuracy.
- **MCA / ITR PDF layouts evolve**: MCA V3 XBRL/PDF forms and Income Tax computation templates vary by CA firm. Portal JSONs (GSTR-1/3B JSON, ITR JSON) and Tally XML/Excel exports are always more reliable than PDF printouts.
- **Heuristic cross-checks**: Round-tripping detection is a time-window + amount-similarity hint for analyst review, not proof of circular trading. Turnover differences between GST and books can have legitimate causes (advances, credit notes, branch transfers, exempt supplies).

## License

MIT — see [LICENSE](LICENSE).

## Related repos

Private, auditable AI agents for finance and deal teams, by [Srinal Earakula](https://github.com/itsearakula).

**Safety rails**

- [agent-pay-guard](https://github.com/itsearakula/agent-pay-guard): Spend caps, approval holds, idempotency ledger and signed receipts for AI agents that move money.
- [dealroom-injection-bench](https://github.com/itsearakula/dealroom-injection-bench): Benchmark of whether AI models follow harmless hidden instructions planted in synthetic deal documents.
- [private-llm-gateway](https://github.com/itsearakula/private-llm-gateway): OpenAI-compatible proxy for private or client-owned models, with PII redaction, audit log, caps and approval hooks.

**Diligence**

- [deal-model-audit](https://github.com/itsearakula/deal-model-audit): One-command audit of Excel deal models: hardcoded cells, broken formulas, circular refs and balance sheets that don't balance.
- [dataroom-redflags](https://github.com/itsearakula/dataroom-redflags): Local open-model diligence agent that writes a red-flag memo with every flag cited to a source page.
- [india-dataroom-parser](https://github.com/itsearakula/india-dataroom-parser) (this repo): Turns Indian deal-room files (GST, ITR, MCA, Tally, bank statements) into cited JSON/CSV with cross-checks.

**Infra**

- [box-sizer](https://github.com/itsearakula/box-sizer): Estimates how many finance users one DGX Spark, Mac Studio or rented GPU can serve, and the cost per seat.
- [teams-deal-agent-starter](https://github.com/itsearakula/teams-deal-agent-starter): Starter kit for a Microsoft Teams deal agent on open models, with progress updates and approval cards (in progress).
