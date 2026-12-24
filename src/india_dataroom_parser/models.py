"""Core data models for india-dataroom-parser."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Citation:
    """Points to the exact origin of an extracted value."""

    file: str
    location: str
    snippet: str
    page: int | None = None
    sheet: str | None = None
    cell: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if v is not None}


@dataclass
class ExtractedField:
    """A single extracted metric or metadata field with provenance."""

    name: str
    value: Any
    citation: Citation
    unit: str | None = None
    confidence: float = 1.0
    extractor: str = "deterministic"

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "value": self.value,
            "unit": self.unit,
            "confidence": self.confidence,
            "extractor": self.extractor,
            "citation": self.citation.to_dict(),
        }


@dataclass
class BankTransaction:
    """A parsed bank statement row."""

    date: str
    narration: str
    counterparty: str
    debit: float
    credit: float
    balance: float | None
    is_cash: bool
    citation: Citation

    def to_dict(self) -> dict[str, Any]:
        return {
            "date": self.date,
            "narration": self.narration,
            "counterparty": self.counterparty,
            "debit": self.debit,
            "credit": self.credit,
            "balance": self.balance,
            "is_cash": self.is_cash,
            "citation": self.citation.to_dict(),
        }


@dataclass
class LedgerEntry:
    """A Tally ledger or trial-balance row."""

    name: str
    group: str
    opening_balance: float
    debit_total: float
    credit_total: float
    closing_balance: float
    citation: Citation

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "group": self.group,
            "opening_balance": self.opening_balance,
            "debit_total": self.debit_total,
            "credit_total": self.credit_total,
            "closing_balance": self.closing_balance,
            "citation": self.citation.to_dict(),
        }


@dataclass
class RelatedParty:
    """A related party disclosed in MCA filings (AOC-4 / MGT-7)."""

    name: str
    relationship: str
    citation: Citation
    transaction_amount: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "relationship": self.relationship,
            "transaction_amount": self.transaction_amount,
            "citation": self.citation.to_dict(),
        }


@dataclass
class ParsedDocument:
    """Structured output for one deal-room file."""

    file: str
    doc_type: str
    fields: list[ExtractedField] = field(default_factory=list)
    transactions: list[BankTransaction] = field(default_factory=list)
    ledgers: list[LedgerEntry] = field(default_factory=list)
    related_parties: list[RelatedParty] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    used_ocr: bool = False
    used_llm: bool = False

    def get_field(self, name: str) -> ExtractedField | None:
        for f in self.fields:
            if f.name == name:
                return f
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "file": self.file,
            "doc_type": self.doc_type,
            "used_ocr": self.used_ocr,
            "used_llm": self.used_llm,
            "warnings": self.warnings,
            "fields": [f.to_dict() for f in self.fields],
            "transactions": [t.to_dict() for t in self.transactions],
            "ledgers": [l.to_dict() for l in self.ledgers],
            "related_parties": [r.to_dict() for r in self.related_parties],
        }


@dataclass
class CrossCheckFlag:
    """A diligence cross-check finding with citations on both sides."""

    check_id: str
    severity: str
    title: str
    detail: str
    metrics: dict[str, Any] = field(default_factory=dict)
    left_citations: list[Citation] = field(default_factory=list)
    right_citations: list[Citation] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "check_id": self.check_id,
            "severity": self.severity,
            "title": self.title,
            "detail": self.detail,
            "metrics": self.metrics,
            "left_citations": [c.to_dict() for c in self.left_citations],
            "right_citations": [c.to_dict() for c in self.right_citations],
        }


@dataclass
class DataRoomReport:
    """Full parsed output and cross-check report for a deal room."""

    root_dir: str
    company_name: str | None = None
    identifiers: dict[str, ExtractedField] = field(default_factory=dict)
    documents: list[ParsedDocument] = field(default_factory=list)
    flags: list[CrossCheckFlag] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "root_dir": self.root_dir,
            "company_name": self.company_name,
            "identifiers": {k: v.to_dict() for k, v in self.identifiers.items()},
            "summary": self.summary,
            "flags": [f.to_dict() for f in self.flags],
            "documents": [d.to_dict() for d in self.documents],
        }
