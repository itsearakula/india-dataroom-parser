"""Shared helpers: Indian currency parsing, PDF text/OCR extraction, name normalization."""

from __future__ import annotations

import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Callable

from pypdf import PdfReader

OcrFunc = Callable[[Path, int], str]

_ENTITY_SUFFIXES = re.compile(
    r"\b(private|pvt|limited|ltd|llp|inc|corp|co|company|solutions|enterprises|industries)\b",
    re.IGNORECASE,
)


def parse_indian_number(raw: str | int | float | None) -> float | None:
    """Parse Indian-formatted numbers like '14,85,00,000.00', 'Rs. 14.85 Cr', '(4,50,000)', '12.5 L'."""
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return float(raw)

    text = str(raw).strip()
    if not text or text in {"-", "--", "nil", "NIL", "N/A", "NA"}:
        return None

    negative = False
    if text.startswith("(") and text.endswith(")"):
        negative = True
        text = text[1:-1].strip()
    if text.endswith("Dr") or text.endswith("DR"):
        text = text[:-2].strip()
    elif text.endswith("Cr.") or text.endswith("CR"):
        # Careful: 'Cr' after a space with decimal like '14.85 Cr' means Crores,
        # whereas '1,20,000 CR' in Tally means Credit. Handle Crore first below.
        pass

    # Detect Crore / Lakh multipliers explicitly
    multiplier = 1.0
    crore_match = re.search(r"\b(crores?|cr\.?)(?=\s*$)", text, re.IGNORECASE)
    lakh_match = re.search(r"\b(lakhs?|lacs?|l\.?)(?=\s*$)", text, re.IGNORECASE)
    # Only treat trailing 'Cr' as Crore if the numeric part is relatively small (< 10000)
    cleaned_num_probe = re.sub(r"[^0-9.-]", "", text)
    if crore_match:
        try:
            probe_val = abs(float(cleaned_num_probe)) if cleaned_num_probe else 0.0
        except ValueError:
            probe_val = 0.0
        if probe_val < 10000 and ("crore" in crore_match.group(1).lower() or "." in cleaned_num_probe or probe_val < 1000):
            multiplier = 1e7
        text = text[: crore_match.start()].strip()
    elif lakh_match:
        multiplier = 1e5
        text = text[: lakh_match.start()].strip()

    # Strip currency symbols and labels
    text = re.sub(r"(?:INR|Rs\.?|₹)", "", text, flags=re.IGNORECASE).strip()
    text = text.replace(",", "").replace(" ", "")

    if text.startswith("-"):
        negative = not negative
        text = text[1:]
    elif text.startswith("+"):
        text = text[1:]

    try:
        val = float(text) * multiplier
    except ValueError:
        return None
    return -val if negative else val


def format_inr(amount: float) -> str:
    """Format a rupee amount in Indian numbering (e.g. ₹14,85,00,000)."""
    sign = "-" if amount < 0 else ""
    n = round(abs(amount))
    s = str(n)
    if len(s) <= 3:
        return f"{sign}₹{s}"
    last3 = s[-3:]
    rest = s[:-3]
    parts = []
    while len(rest) > 2:
        parts.append(rest[-2:])
        rest = rest[:-2]
    if rest:
        parts.append(rest)
    parts.reverse()
    return f"{sign}₹{','.join(parts)},{last3}"


def normalize_entity_name(name: str) -> str:
    """Normalize a company/person name for cross-document matching."""
    s = name.upper()
    s = re.sub(r"[^A-Z0-9\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def core_entity_tokens(name: str) -> list[str]:
    """Return meaningful tokens after removing generic Indian entity suffixes."""
    norm = normalize_entity_name(name)
    stripped = _ENTITY_SUFFIXES.sub(" ", norm)
    tokens = [t for t in stripped.split() if len(t) >= 3]
    if not tokens:
        tokens = [t for t in norm.split() if len(t) >= 2]
    return tokens


def entity_matches(related_party_name: str, candidate_text: str) -> bool:
    """Return True if a related party name matches a bank narration or ledger name."""
    norm_rp = normalize_entity_name(related_party_name)
    norm_cand = normalize_entity_name(candidate_text)
    if not norm_rp or not norm_cand:
        return False
    if norm_rp in norm_cand:
        return True
    tokens = core_entity_tokens(related_party_name)
    if len(tokens) >= 2 and all(t in norm_cand for t in tokens):
        return True
    return False


def parse_date_flexible(raw: str) -> str | None:
    """Parse common Indian statement dates into YYYY-MM-DD."""
    raw = raw.strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d-%b-%Y", "%d %b %Y", "%d/%m/%y", "%d-%m-%y"):
        try:
            return datetime.strptime(raw, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def make_snippet(text: str, max_len: int = 180) -> str:
    """Collapse whitespace and trim a citation snippet."""
    cleaned = re.sub(r"\s+", " ", text).strip()
    if len(cleaned) <= max_len:
        return cleaned
    return cleaned[: max_len - 3].rstrip() + "..."


def tesseract_available() -> bool:
    """Check whether both pytesseract and the tesseract binary are available."""
    if shutil.which("tesseract") is None:
        return False
    try:
        import pytesseract  # noqa: F401
        return True
    except ImportError:
        return False


def _default_ocr_page(pdf_path: Path, page_index: int) -> str:
    """Render a PDF page via PyMuPDF and run Tesseract OCR."""
    import pymupdf
    import pytesseract
    from PIL import Image

    doc = pymupdf.open(str(pdf_path))
    try:
        page = doc[page_index]
        pix = page.get_pixmap(dpi=200)
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        return pytesseract.image_to_string(img)
    finally:
        doc.close()


def extract_pdf_pages(
    pdf_path: Path,
    enable_ocr: bool = True,
    ocr_fn: OcrFunc | None = None,
) -> tuple[list[tuple[int, str]], bool, list[str]]:
    """Extract (1-based page_num, text) tuples from a PDF, using OCR for image-only pages.

    Returns (pages, used_ocr, warnings).
    """
    reader = PdfReader(str(pdf_path))
    pages: list[tuple[int, str]] = []
    used_ocr = False
    warnings: list[str] = []

    for idx, page in enumerate(reader.pages):
        page_num = idx + 1
        text = (page.extract_text() or "").strip()
        if len(text) < 25 and enable_ocr:
            runner = ocr_fn if ocr_fn is not None else (_default_ocr_page if tesseract_available() else None)
            if runner is not None:
                try:
                    ocr_text = runner(pdf_path, idx).strip()
                    if ocr_text:
                        text = ocr_text
                        used_ocr = True
                except Exception as exc:
                    warnings.append(f"OCR failed on page {page_num}: {exc}")
            else:
                warnings.append(
                    f"Page {page_num} appears scanned (no selectable text) and Tesseract OCR is not installed. "
                    "Install optional extra 'india-dataroom-parser[ocr]' and system tesseract-ocr."
                )
        pages.append((page_num, text))

    return pages, used_ocr, warnings
