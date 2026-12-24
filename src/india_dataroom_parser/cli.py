"""Command-line interface for india-dataroom-parser (idp)."""

from __future__ import annotations

import os
from pathlib import Path

import click

from india_dataroom_parser.crosschecks import CrossCheckConfig
from india_dataroom_parser.llm_fallback import LLMConfig
from india_dataroom_parser.pipeline import export_report, parse_dataroom


@click.group()
@click.version_option(package_name="india-dataroom-parser")
def main() -> None:
    """Deterministic parser & cross-checker for Indian M&A/PE deal rooms."""


@main.command("parse")
@click.argument("folder", type=click.Path(exists=True, file_okay=False, path_type=Path))
@click.option("--out", "-o", "out_dir", type=click.Path(path_type=Path), default=Path("out"), show_default=True, help="Output directory for JSON and CSV files.")
@click.option("--turnover-tolerance-pct", type=float, default=2.0, show_default=True, help="Allowed percentage variance between GST, ITR, and Tally turnover.")
@click.option("--gstr-tolerance-pct", type=float, default=1.0, show_default=True, help="Allowed percentage variance between GSTR-1 and GSTR-3B.")
@click.option("--cash-threshold", type=float, default=200_000.0, show_default=True, help="Minimum INR amount to flag a bank cash deposit.")
@click.option("--no-ocr", is_flag=True, default=False, help="Disable Tesseract OCR on image-only scanned PDFs.")
@click.option("--llm-fallback", is_flag=True, default=False, help="Enable optional OpenAI-compatible LLM fallback for messy PDFs.")
@click.option("--llm-base-url", type=str, envvar="IDP_LLM_BASE_URL", default="http://localhost:11434/v1", show_default=True, help="OpenAI-compatible base URL (Ollama, vLLM, OpenRouter).")
@click.option("--llm-model", type=str, envvar="IDP_LLM_MODEL", default="qwen2.5:7b", show_default=True, help="Model name for optional LLM fallback.")
def parse_cmd(
    folder: Path,
    out_dir: Path,
    turnover_tolerance_pct: float,
    gstr_tolerance_pct: float,
    cash_threshold: float,
    no_ocr: bool,
    llm_fallback: bool,
    llm_base_url: str,
    llm_model: str,
) -> None:
    """Parse an Indian deal-room folder into cited JSON/CSV and run cross-checks."""
    api_key = os.environ.get("IDP_LLM_API_KEY") or os.environ.get("OPENROUTER_API_KEY")
    llm_cfg = LLMConfig(
        enabled=llm_fallback,
        base_url=llm_base_url,
        model=llm_model,
        api_key=api_key,
    )
    cc_cfg = CrossCheckConfig(
        turnover_tolerance_pct=turnover_tolerance_pct,
        gstr1_vs_3b_tolerance_pct=gstr_tolerance_pct,
        large_cash_threshold_inr=cash_threshold,
    )

    report = parse_dataroom(
        folder,
        enable_ocr=not no_ocr,
        llm_config=llm_cfg,
        crosscheck_config=cc_cfg,
    )
    written = export_report(report, out_dir)

    click.secho("=== india-dataroom-parser ===", fg="cyan", bold=True)
    click.echo(f"Company : {report.company_name or 'Unknown'}")
    for key, field in report.identifiers.items():
        click.echo(f"  {key.upper():<5} : {field.value}  [{field.citation.file} @ {field.citation.location}]")

    s = report.summary
    click.echo(
        f"Parsed  : {s['documents_parsed']} files | {s['fields_extracted']} fields | "
        f"{s['tally_ledgers_extracted']} Tally ledgers | {s['bank_transactions_extracted']} bank txns | "
        f"{s['related_parties_extracted']} related parties"
    )
    click.echo("")

    if report.flags:
        click.secho(f"CROSS-CHECK FLAGS ({len(report.flags)} total, {s['high_severity_flags']} HIGH):", fg="yellow", bold=True)
        for fl in report.flags:
            color = "red" if fl.severity == "HIGH" else "yellow"
            click.secho(f"  [{fl.severity}] {fl.title}", fg=color, bold=True)
            click.echo(f"      {fl.detail}")
            if fl.left_citations:
                c = fl.left_citations[0]
                click.echo(f"      Left  -> {c.file} ({c.location})")
            if fl.right_citations:
                c = fl.right_citations[0]
                click.echo(f"      Right -> {c.file} ({c.location})")
    else:
        click.secho("No cross-check flags raised.", fg="green")

    click.echo("")
    click.secho("Outputs written:", fg="green")
    for label, path in written.items():
        click.echo(f"  - {path}")


if __name__ == "__main__":
    main()
