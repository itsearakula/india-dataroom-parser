"""Diligence cross-checks across GST, ITR, MCA, Tally, and Bank Statements."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from india_dataroom_parser.models import (
    BankTransaction,
    Citation,
    CrossCheckFlag,
    ExtractedField,
    LedgerEntry,
    ParsedDocument,
    RelatedParty,
)
from india_dataroom_parser.utils import entity_matches, format_inr, normalize_entity_name


@dataclass
class CrossCheckConfig:
    """Configurable thresholds for diligence cross-checks."""

    turnover_tolerance_pct: float = 2.0
    gstr1_vs_3b_tolerance_pct: float = 1.0
    large_cash_threshold_inr: float = 200_000.0
    round_trip_max_days: int = 5
    round_trip_amount_tolerance_pct: float = 2.0
    round_trip_min_amount_inr: float = 100_000.0


def _first_field(docs: list[ParsedDocument], *names: str) -> ExtractedField | None:
    for name in names:
        for doc in docs:
            f = doc.get_field(name)
            if f is not None and isinstance(f.value, (int, float)):
                return f
    return None


def _pct_diff(a: float, b: float) -> float:
    denom = max(abs(a), abs(b), 1.0)
    return round(abs(a - b) / denom * 100.0, 2)


def run_crosschecks(
    docs: list[ParsedDocument],
    config: CrossCheckConfig | None = None,
) -> list[CrossCheckFlag]:
    """Run all deterministic cross-checks and return flags with citations on both sides."""
    cfg = config or CrossCheckConfig()
    flags: list[CrossCheckFlag] = []

    # 1. GSTR-1 vs GSTR-3B outward supply mismatch
    gstr1 = _first_field(docs, "gstr1_taxable_turnover", "gstr1_pdf_taxable_turnover")
    gstr3b = _first_field(docs, "gstr3b_taxable_turnover", "gstr3b_pdf_taxable_turnover")
    if gstr1 and gstr3b:
        diff = round(float(gstr1.value) - float(gstr3b.value), 2)
        diff_pct = _pct_diff(float(gstr1.value), float(gstr3b.value))
        if diff_pct > cfg.gstr1_vs_3b_tolerance_pct:
            flags.append(
                CrossCheckFlag(
                    check_id="gstr1_vs_gstr3b_mismatch",
                    severity="HIGH" if diff_pct >= 3.0 else "MEDIUM",
                    title="GSTR-1 vs GSTR-3B outward supply mismatch",
                    detail=(
                        f"GSTR-1 outward taxable supplies ({format_inr(float(gstr1.value))}) differ from "
                        f"GSTR-3B ({format_inr(float(gstr3b.value))}) by {format_inr(abs(diff))} ({diff_pct:.2f}%), "
                        f"exceeding tolerance of {cfg.gstr1_vs_3b_tolerance_pct:.1f}%."
                    ),
                    metrics={
                        "gstr1_turnover": float(gstr1.value),
                        "gstr3b_turnover": float(gstr3b.value),
                        "diff_inr": diff,
                        "diff_pct": diff_pct,
                    },
                    left_citations=[gstr1.citation],
                    right_citations=[gstr3b.citation],
                )
            )

    # 2. GST vs ITR vs Books (Tally) turnover reconciliation
    gst_turn = gstr1 or gstr3b
    itr_turn = _first_field(docs, "itr_revenue_from_operations")
    tally_turn = _first_field(docs, "tally_sales_turnover", "tally_excel_sales_turnover")

    turnover_pairs = [
        ("turnover_gst_vs_itr", "GST", gst_turn, "ITR", itr_turn),
        ("turnover_gst_vs_tally", "GST", gst_turn, "Tally Books", tally_turn),
        ("turnover_itr_vs_tally", "ITR", itr_turn, "Tally Books", tally_turn),
    ]
    for check_id, left_label, left_f, right_label, right_f in turnover_pairs:
        if left_f and right_f:
            lv = float(left_f.value)
            rv = float(right_f.value)
            diff = round(lv - rv, 2)
            diff_pct = _pct_diff(lv, rv)
            if diff_pct > cfg.turnover_tolerance_pct:
                flags.append(
                    CrossCheckFlag(
                        check_id=check_id,
                        severity="HIGH" if diff_pct >= 5.0 else "MEDIUM",
                        title=f"{left_label} vs {right_label} turnover mismatch",
                        detail=(
                            f"{left_label} turnover ({format_inr(lv)}) differs from {right_label} turnover "
                            f"({format_inr(rv)}) by {format_inr(abs(diff))} ({diff_pct:.2f}%), "
                            f"exceeding {cfg.turnover_tolerance_pct:.1f}% tolerance."
                        ),
                        metrics={
                            "left_source": left_label,
                            "right_source": right_label,
                            "left_value": lv,
                            "right_value": rv,
                            "diff_inr": diff,
                            "diff_pct": diff_pct,
                        },
                        left_citations=[left_f.citation],
                        right_citations=[right_f.citation],
                    )
                )

    # 3. Related-party matches (MCA AOC-4/MGT-7 vs Bank Statements and Tally Ledgers)
    rp_map: dict[str, tuple[RelatedParty, list[Citation]]] = {}
    for doc in docs:
        for rp in doc.related_parties:
            key = normalize_entity_name(rp.name)
            if key not in rp_map:
                rp_map[key] = (rp, [rp.citation])
            else:
                rp_map[key][1].append(rp.citation)

    all_txns: list[BankTransaction] = [t for d in docs for t in d.transactions]
    all_ledgers: list[LedgerEntry] = [l for d in docs for l in d.ledgers]

    for _key, (rp, mca_cits) in rp_map.items():
        matched_txns = [
            t for t in all_txns if entity_matches(rp.name, t.counterparty) or entity_matches(rp.name, t.narration)
        ]
        if matched_txns:
            total_out = round(sum(t.debit for t in matched_txns), 2)
            total_in = round(sum(t.credit for t in matched_txns), 2)
            flags.append(
                CrossCheckFlag(
                    check_id="related_party_bank_match",
                    severity="HIGH" if (total_out + total_in) >= 1_000_000 else "MEDIUM",
                    title=f"Related-party bank transfers: {rp.name}",
                    detail=(
                        f"Related party '{rp.name}' ({rp.relationship}) appears in {len(matched_txns)} bank "
                        f"transaction(s): debits {format_inr(total_out)}, credits {format_inr(total_in)}."
                    ),
                    metrics={
                        "related_party": rp.name,
                        "relationship": rp.relationship,
                        "transaction_count": len(matched_txns),
                        "total_debits_inr": total_out,
                        "total_credits_inr": total_in,
                    },
                    left_citations=mca_cits,
                    right_citations=[t.citation for t in matched_txns],
                )
            )

        matched_ledgers = [l for l in all_ledgers if entity_matches(rp.name, l.name)]
        if matched_ledgers:
            max_closing = round(max(abs(l.closing_balance) for l in matched_ledgers), 2)
            flags.append(
                CrossCheckFlag(
                    check_id="related_party_tally_match",
                    severity="MEDIUM",
                    title=f"Related-party Tally ledger: {rp.name}",
                    detail=(
                        f"Related party '{rp.name}' ({rp.relationship}) matched {len(matched_ledgers)} Tally "
                        f"ledger record(s) (max closing balance {format_inr(max_closing)})."
                    ),
                    metrics={
                        "related_party": rp.name,
                        "relationship": rp.relationship,
                        "ledger_matches": len(matched_ledgers),
                        "max_closing_balance_inr": max_closing,
                    },
                    left_citations=mca_cits,
                    right_citations=[l.citation for l in matched_ledgers],
                )
            )

    # 4a. Large cash deposits in bank statements
    for txn in all_txns:
        if txn.is_cash and txn.credit >= cfg.large_cash_threshold_inr:
            flags.append(
                CrossCheckFlag(
                    check_id="large_cash_deposit",
                    severity="HIGH" if txn.credit >= 500_000 else "MEDIUM",
                    title=f"Large cash deposit ({format_inr(txn.credit)}) on {txn.date}",
                    detail=(
                        f"Cash deposit of {format_inr(txn.credit)} on {txn.date} ('{txn.narration}') "
                        f"exceeds threshold of {format_inr(cfg.large_cash_threshold_inr)}."
                    ),
                    metrics={
                        "date": txn.date,
                        "amount_inr": txn.credit,
                        "threshold_inr": cfg.large_cash_threshold_inr,
                        "narration": txn.narration,
                    },
                    left_citations=[txn.citation],
                    right_citations=[
                        Citation(
                            file=txn.citation.file,
                            location="policy:large_cash_threshold",
                            snippet=f"Threshold >= {format_inr(cfg.large_cash_threshold_inr)} (Section 269ST / diligence cash check)",
                        )
                    ],
                )
            )

    # 4b. Round-tripping hints in bank statements
    used_pairs: set[tuple[int, int]] = set()
    for i, t1 in enumerate(all_txns):
        if t1.debit < cfg.round_trip_min_amount_inr or t1.is_cash:
            continue
        cp1 = normalize_entity_name(t1.counterparty)
        if len(cp1) < 4:
            continue
        try:
            d1 = datetime.strptime(t1.date, "%Y-%m-%d")
        except ValueError:
            continue

        for j, t2 in enumerate(all_txns):
            if i == j or (i, j) in used_pairs or t2.credit < cfg.round_trip_min_amount_inr or t2.is_cash:
                continue
            try:
                d2 = datetime.strptime(t2.date, "%Y-%m-%d")
            except ValueError:
                continue
            day_gap = (d2 - d1).days
            if not (0 <= day_gap <= cfg.round_trip_max_days):
                continue
            if not entity_matches(t1.counterparty, t2.counterparty):
                continue
            amt_diff_pct = _pct_diff(t1.debit, t2.credit)
            if amt_diff_pct <= cfg.round_trip_amount_tolerance_pct:
                used_pairs.add((i, j))
                flags.append(
                    CrossCheckFlag(
                        check_id="round_tripping_hint",
                        severity="HIGH",
                        title=f"Potential round-tripping with {t1.counterparty} ({day_gap}d gap)",
                        detail=(
                            f"Debit of {format_inr(t1.debit)} on {t1.date} to '{t1.counterparty}' was followed "
                            f"{day_gap} day(s) later by credit of {format_inr(t2.credit)} on {t2.date} "
                            f"({amt_diff_pct:.2f}% variance)."
                        ),
                        metrics={
                            "counterparty": t1.counterparty,
                            "debit_date": t1.date,
                            "debit_inr": t1.debit,
                            "credit_date": t2.date,
                            "credit_inr": t2.credit,
                            "day_gap": day_gap,
                            "amount_diff_pct": amt_diff_pct,
                        },
                        left_citations=[t1.citation],
                        right_citations=[t2.citation],
                    )
                )

    return flags
