"""Generate a clean terminal demo GIF at assets/demo.gif."""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent.parent / "assets" / "demo.gif"
OUT.parent.mkdir(parents=True, exist_ok=True)

W, H = 920, 540
BG = (15, 23, 42)        # slate-900
BAR = (30, 41, 59)       # slate-800
TEXT = (226, 232, 240)   # slate-200
CYAN = (56, 189, 248)
GREEN = (74, 222, 128)
YELLOW = (250, 204, 21)
RED = (248, 113, 113)
MUTED = (148, 163, 184)

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
]
font_path = next((p for p in FONT_CANDIDATES if Path(p).exists()), None)
font = ImageFont.truetype(font_path, 14) if font_path else ImageFont.load_default()
font_bold = ImageFont.truetype(font_path.replace(".ttf", "-Bold.ttf"), 14) if (font_path and Path(font_path.replace(".ttf", "-Bold.ttf")).exists()) else font

LINES: list[tuple[str, tuple[int, int, int]]] = [
    ("$ idp parse examples/synthetic_company --out out/", GREEN),
    ("", TEXT),
    ("=== india-dataroom-parser ===", CYAN),
    ("Company : Kaveri Precision Components Private Limited (DUMMY)", TEXT),
    ("  GSTIN : 27DUMMY0000K1Z0  [01_gst/GSTR1_...json @ json:$.gstin]", MUTED),
    ("  PAN   : DUMMY0000K       [02_itr/ITR6_FY2024_25.json @ json:$.ITR.ITR6...]", MUTED),
    ("  CIN   : U29999MH2019PTC000000  [03_mca/AOC4_FY2024_25.pdf @ page 1]", MUTED),
    ("Parsed  : 14 files | 55 fields | 16 Tally ledgers | 11 bank txns | 5 RPs", TEXT),
    ("", TEXT),
    ("CROSS-CHECK FLAGS (13 total, 9 HIGH):", YELLOW),
    ("  [HIGH] GSTR-1 vs GSTR-3B outward supply mismatch", RED),
    ("    GSTR-1 (Rs 14.85 Cr) vs GSTR-3B (Rs 14.12 Cr) -> diff Rs 73.0L (4.92%)", TEXT),
    ("    Left  -> 01_gst/GSTR1_27DUMMY0000K1Z0_FY2024_25.json (json:$.b2b+...)", MUTED),
    ("    Right -> 01_gst/GSTR3B_27DUMMY0000K1Z0_FY2024_25.json (json:$.sup_details...)", MUTED),
    ("  [HIGH] GST vs Tally Books turnover mismatch", RED),
    ("    GST (Rs 14.85 Cr) vs Tally (Rs 13.40 Cr) -> diff Rs 1.45 Cr (9.76%)", TEXT),
    ("    Left  -> 01_gst/GSTR1_27DUMMY0000K1Z0_FY2024_25.json", MUTED),
    ("    Right -> 04_tally/Tally_Export_FY2024_25.xml (Sales Accounts)", MUTED),
    ("  [HIGH] Related-party bank transfers: Kaveri Logistics LLP", RED),
    ("    4 bank txns: debits Rs 48.5L, credits Rs 9.0L", TEXT),
    ("    Left  -> 03_mca/AOC4_FY2024_25.pdf (page 2)", MUTED),
    ("    Right -> 05_bank/Bank_Statement_HDFC_FY2024_25.pdf (page 1)", MUTED),
    ("  [HIGH] Large cash deposit (Rs 6,25,000) on 2025-02-19", RED),
    ("    Left  -> 05_bank/Bank_Statement_HDFC_FY2024_25.pdf (page 2)", MUTED),
    ("  [HIGH] Potential round-tripping: DECCAN TOOLING SOLUTIONS (2d gap)", RED),
    ("    Debit Rs 18.50L (2025-01-10) -> Credit Rs 18.40L (2025-01-12, 0.54% diff)", TEXT),
    ("", TEXT),
    ("Outputs written: out/report.json, out/fields.csv, out/flags.csv (+2 more)", GREEN),
]


def render_frame(visible_lines: list[tuple[str, tuple[int, int, int]]]) -> Image.Image:
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)
    # Window chrome
    draw.rectangle([(0, 0), (W, 34)], fill=BAR)
    draw.ellipse([(14, 11), (26, 23)], fill=(239, 68, 68))
    draw.ellipse([(34, 11), (46, 23)], fill=(234, 179, 8))
    draw.ellipse([(54, 11), (66, 23)], fill=(34, 197, 94))
    draw.text((86, 9), "india-dataroom-parser — idp parse", fill=MUTED, font=font)

    y = 46
    for text, color in visible_lines:
        if y > H - 20:
            break
        draw.text((18, y), text, fill=color, font=font)
        y += 17
    return img


frames: list[Image.Image] = []
durations: list[int] = []

# Typing effect on command line
cmd = LINES[0][0]
for i in range(4, len(cmd) + 1, 4):
    frames.append(render_frame([(cmd[:i] + "_", GREEN)]))
    durations.append(70)
frames.append(render_frame([(cmd, GREEN)]))
durations.append(450)

# Reveal output in clean chunks
step_indices = [3, 8, 10, 14, 18, 22, 24, 26, len(LINES)]
for idx in step_indices:
    frames.append(render_frame(LINES[:idx]))
    durations.append(450 if idx < len(LINES) else 2600)

frames[0].save(
    OUT,
    save_all=True,
    append_images=frames[1:],
    duration=durations,
    loop=0,
    optimize=True,
)
print(f"Wrote {OUT} ({OUT.stat().st_size:,} bytes, {len(frames)} frames)")
