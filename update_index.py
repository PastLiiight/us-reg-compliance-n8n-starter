from __future__ import annotations

import argparse
import pathlib
import sys

from fetch_reg_deadlines import (
    APIFY_ACTOR_URL,
    PASTLIGHT_URL,
    escape_md,
    fetch_rules,
)


def render_live_calendar(records: list[dict], summary: dict) -> str:
    upcoming = [r for r in records if r["next_deadline_date"] is not None]
    lines = [
        "# Live US Federal Register Significant Rules & Compliance Deadlines Index",
        "",
        "Auto-updated daily compliance calendar of **EO 12866 Significant Final Rules & Proposed Rules** from the official **U.S. Federal Register API v1** (`effective_on`, `comments_close_on`, CFR citations, dockets, and SHA-256 diff hashes).",
        "",
        f"- **Updated (UTC):** `{summary['queried_at_utc']}`",
        f"- **Lookback Window:** Last `{summary['days_back']}` days (`EO 12866 Significant Rules & Proposed Rules`)",
        f"- **Tracked Significant Rules:** `{summary['returned_records']}` | **Final Rules:** `{summary['final_rules']}` | **Proposed Rules:** `{summary['proposed_rules']}` | **Active Upcoming Deadlines:** `{len(upcoming)}`",
        f"- **Hosted Apify Actor (128 MB, Pay-Per-Result, n8n/MCP ready):** [apify.com/zhengheee/us-reg-compliance-diff]({APIFY_ACTOR_URL})",
        f"- **Custom Multi-Agency RegTech & Compliance Watchlists:** [pastlight.dev]({PASTLIGHT_URL})",
        "",
        "## Active Significant Rules & Compliance Calendar",
        "",
        "| Priority | Doc # | Type | Agencies | Effective | Comments Close | Next Deadline | CFR | Signals | SHA-256 | Rule |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]

    for r in records:
        ags = ", ".join(r["agencies"][:2]) or "--"
        cfr = ", ".join(r["cfr_citations"][:2]) or "--"
        next_str = f"{r['next_deadline_date']} ({r['next_deadline_days']}d)" if r["next_deadline_date"] else "--"
        signals = ", ".join(r["signal_flags"][:3]) if r["signal_flags"] else "-"
        sha_short = r["snapshot_sha256"][:12]
        lines.append(
            f"| **{r['priority']}** | `{r['document_number']}` | {escape_md(r['document_type'])} | {escape_md(ags)} | "
            f"{r['effective_on'] or '--'} | {r['comments_close_on'] or '--'} | {next_str} | `{escape_md(cfr)}` | "
            f"`{escape_md(signals)}` | `{sha_short}` | [View]({r['html_url']}) |"
        )

    lines.extend(["", "## Highlighted Regulatory Summaries (Top 10)", ""])
    for r in records[:10]:
        ags = ", ".join(r["agencies"][:2]) or "US Federal Agency"
        summary_txt = escape_md(r["abstract"] or r["action"] or "See official Federal Register text.")
        if len(summary_txt) > 220:
            summary_txt = summary_txt[:217] + "..."
        lines.append(
            f"- **{escape_md(r['title'])}** (`{r['document_number']}`, {escape_md(ags)}, published `{r['publication_date']}`): "
            f"{summary_txt} [Federal Register]({r['html_url']})"
        )

    lines.extend(
        [
            "",
            "---",
            "",
            f"Run automated agency-filtered compliance feeds via the hosted Apify Actor at [{APIFY_ACTOR_URL}]({APIFY_ACTOR_URL}) or import `n8n-reg-compliance-alert.json` into n8n. For private multi-jurisdiction RegTech digests, visit [{PASTLIGHT_URL}]({PASTLIGHT_URL}).",
            "",
        ]
    )
    return "\n".join(lines)


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="update_index.py")
    parser.add_argument("--output", default="LIVE-COMPLIANCE-DEADLINES.md")
    parser.add_argument("--days", type=int, default=60)
    parser.add_argument("--limit", type=int, default=30)
    parser.add_argument("--timeout", type=float, default=20.0)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv if argv is not None else sys.argv[1:])
    try:
        records, summary = fetch_rules(
            days_back=args.days,
            doc_types=["RULE", "PRORULE"],
            only_significant=True,
            limit=args.limit,
            timeout=args.timeout,
        )
    except Exception as exc:
        print(f"error: failed to fetch Federal Register rules: {exc}", file=sys.stderr)
        return 1

    if not records:
        print("error: Federal Register API returned zero significant rules", file=sys.stderr)
        return 1

    rendered = render_live_calendar(records, summary)
    output_path = pathlib.Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    previous = output_path.read_text(encoding="utf-8") if output_path.exists() else ""
    if rendered != previous:
        output_path.write_text(rendered, encoding="utf-8", newline="\n")
        print(f"updated {output_path} ({len(records)} significant rules)")
    else:
        print(f"unchanged {output_path} ({len(records)} significant rules)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
