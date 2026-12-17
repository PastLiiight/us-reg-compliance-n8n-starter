from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import pathlib
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

FR_ENDPOINT = "https://www.federalregister.gov/api/v1/documents.json"
USER_AGENT = "PastLight-RegComplianceStarter/1.0 (+https://pastlight.dev/)"
APIFY_ACTOR_URL = "https://apify.com/zhengheee/us-reg-compliance-diff"
PASTLIGHT_URL = "https://pastlight.dev/"

FR_FIELDS = [
    "document_number",
    "title",
    "type",
    "action",
    "dates",
    "publication_date",
    "effective_on",
    "comments_close_on",
    "significant",
    "agencies",
    "cfr_references",
    "docket_ids",
    "regulation_id_numbers",
    "abstract",
    "html_url",
    "pdf_url",
]

AGENCY_ALIAS_MAP = {
    "SEC": "securities-and-exchange-commission",
    "FDA": "food-and-drug-administration",
    "EPA": "environmental-protection-agency",
    "FTC": "federal-trade-commission",
    "DOJ": "justice-department",
    "HHS": "health-and-human-services-department",
    "FCC": "federal-communications-commission",
    "CFPB": "consumer-financial-protection-bureau",
    "TREASURY": "treasury-department",
    "COMMERCE": "commerce-department",
    "CFTC": "commodity-futures-trading-commission",
    "FINCEN": "financial-crimes-enforcement-network",
    "CMS": "centers-for-medicare-medicaid-services",
    "OSHA": "occupational-safety-and-health-administration",
    "FED": "federal-reserve-system",
    "DOT": "transportation-department",
    "DOD": "defense-department",
    "DOE": "energy-department",
    "DHS": "homeland-security-department",
    "HUD": "housing-and-urban-development-department",
    "IRS": "internal-revenue-service",
    "BIS": "industry-and-security-bureau",
    "OFAC": "foreign-assets-control-office",
}

HIGH_IMPACT_SLUGS = {
    "securities-and-exchange-commission",
    "food-and-drug-administration",
    "environmental-protection-agency",
    "federal-trade-commission",
    "justice-department",
    "health-and-human-services-department",
    "federal-communications-commission",
    "consumer-financial-protection-bureau",
    "treasury-department",
    "financial-crimes-enforcement-network",
    "commerce-department",
    "commodity-futures-trading-commission",
    "federal-reserve-system",
    "centers-for-medicare-medicaid-services",
    "occupational-safety-and-health-administration",
    "industry-and-security-bureau",
    "foreign-assets-control-office",
}

PRIORITY_RANK = {"HIGH": 3, "MEDIUM": 2, "LOW": 1}


def clean_text(val: object) -> str:
    if val is None:
        return ""
    return re.sub(r"\s+", " ", str(val)).strip()


def normalize_date(raw: object) -> str | None:
    text = clean_text(raw)
    if not text:
        return None
    m = re.match(r"^(\d{4}-\d{2}-\d{2})", text)
    return m.group(1) if m else text


def days_until(date_str: str | None, today: datetime.date) -> int | None:
    if not date_str or not re.match(r"^\d{4}-\d{2}-\d{2}$", date_str):
        return None
    try:
        dt = datetime.date.fromisoformat(date_str)
    except ValueError:
        return None
    return (dt - today).days


def resolve_agency_slug(raw: str) -> str:
    cleaned = clean_text(raw)
    if not cleaned:
        return ""
    upper = cleaned.upper()
    if upper in AGENCY_ALIAS_MAP:
        return AGENCY_ALIAS_MAP[upper]
    return re.sub(r"\s+", "-", cleaned.lower())


def compute_snapshot_sha256(record: dict) -> str:
    canonical = {
        "document_number": record["document_number"],
        "document_type": record["document_type"],
        "significant": record["significant"],
        "title": record["title"],
        "action": record["action"],
        "agency_slugs": record["agency_slugs"],
        "publication_date": record["publication_date"],
        "effective_on": record["effective_on"],
        "comments_close_on": record["comments_close_on"],
        "cfr_citations": record["cfr_citations"],
        "docket_ids": record["docket_ids"],
        "html_url": record["html_url"],
    }
    payload = json.dumps(canonical, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def normalize_document(doc: dict, today: datetime.date) -> dict | None:
    doc_num = clean_text(doc.get("document_number"))
    if not doc_num:
        return None

    doc_type = clean_text(doc.get("type")) or "Rule"
    significant = bool(doc.get("significant"))
    title = clean_text(doc.get("title"))
    action = clean_text(doc.get("action")) or None
    pub_date = normalize_date(doc.get("publication_date")) or today.isoformat()
    effective_on = normalize_date(doc.get("effective_on"))
    comments_close = normalize_date(doc.get("comments_close_on"))

    days_eff = days_until(effective_on, today)
    days_cmt = days_until(comments_close, today)

    upcoming: list[tuple[int, str]] = []
    if effective_on and days_eff is not None and days_eff >= 0:
        upcoming.append((days_eff, effective_on))
    if comments_close and days_cmt is not None and days_cmt >= 0:
        upcoming.append((days_cmt, comments_close))
    upcoming.sort(key=lambda pair: pair[0])
    next_days = upcoming[0][0] if upcoming else None
    next_date = upcoming[0][1] if upcoming else None

    agencies: list[str] = []
    slugs: list[str] = []
    for ag in doc.get("agencies") or []:
        if not isinstance(ag, dict):
            continue
        name = clean_text(ag.get("name") or ag.get("raw_name"))
        slug = clean_text(ag.get("slug"))
        if name and name not in agencies:
            agencies.append(name)
        if slug and slug not in slugs:
            slugs.append(slug)

    cfr_citations: list[str] = []
    for ref in doc.get("cfr_references") or []:
        if isinstance(ref, dict) and ref.get("title") is not None and ref.get("part") is not None:
            cite = f"{ref['title']} CFR {ref['part']}"
            if cite not in cfr_citations:
                cfr_citations.append(cite)

    docket_ids = list(dict.fromkeys(clean_text(x) for x in (doc.get("docket_ids") or []) if clean_text(x)))
    rin_numbers = list(dict.fromkeys(clean_text(x) for x in (doc.get("regulation_id_numbers") or []) if clean_text(x)))

    flags: list[str] = []
    if significant:
        flags.append("SIGNIFICANT_RULE")
    if doc_type == "Rule":
        flags.append("FINAL_RULE")
    if doc_type == "Proposed Rule":
        flags.append("PROPOSED_RULE")
    if doc_type == "Presidential Document":
        flags.append("PRESIDENTIAL_DOCUMENT")

    if days_eff is not None and 0 <= days_eff <= 60:
        flags.append("IMMINENT_EFFECTIVE_DATE")
    elif days_eff is not None and 60 < days_eff <= 180:
        flags.append("UPCOMING_EFFECTIVE_DATE")

    if days_cmt is not None and 0 <= days_cmt <= 30:
        flags.append("URGENT_COMMENT_DEADLINE")
    elif days_cmt is not None and days_cmt > 30:
        flags.append("OPEN_COMMENT_PERIOD")

    if re.search(
        r"\b(extension|delay|stay|compliance date|correct|amendment|interim final)\b",
        f"{action or ''} {title}",
        flags=re.IGNORECASE,
    ):
        flags.append("COMPLIANCE_EXTENSION_OR_CORRECTION")

    if any(s in HIGH_IMPACT_SLUGS for s in slugs):
        flags.append("HIGH_IMPACT_AGENCY")

    priority = "LOW"
    if (
        significant
        or "IMMINENT_EFFECTIVE_DATE" in flags
        or "URGENT_COMMENT_DEADLINE" in flags
        or ("FINAL_RULE" in flags and "HIGH_IMPACT_AGENCY" in flags)
    ):
        priority = "HIGH"
    elif any(
        f in flags
        for f in (
            "OPEN_COMMENT_PERIOD",
            "UPCOMING_EFFECTIVE_DATE",
            "COMPLIANCE_EXTENSION_OR_CORRECTION",
            "HIGH_IMPACT_AGENCY",
        )
    ):
        priority = "MEDIUM"

    html_url = clean_text(doc.get("html_url")) or f"https://www.federalregister.gov/d/{urllib.parse.quote(doc_num, safe='')}"

    record = {
        "document_number": doc_num,
        "document_type": doc_type,
        "significant": significant,
        "priority": priority,
        "signal_flags": flags,
        "title": title,
        "action": action,
        "agencies": agencies,
        "agency_slugs": slugs,
        "publication_date": pub_date,
        "effective_on": effective_on,
        "comments_close_on": comments_close,
        "days_until_effective": days_eff,
        "days_until_comment_close": days_cmt,
        "next_deadline_date": next_date,
        "next_deadline_days": next_days,
        "dates_text": clean_text(doc.get("dates")) or None,
        "cfr_citations": cfr_citations,
        "docket_ids": docket_ids,
        "rin_numbers": rin_numbers,
        "abstract": clean_text(doc.get("abstract")) or None,
        "html_url": html_url,
        "pdf_url": clean_text(doc.get("pdf_url")) or None,
    }
    record["snapshot_sha256"] = compute_snapshot_sha256(record)
    return record


def get_json_with_retry(url: str, timeout: float = 20.0, attempts: int = 3) -> dict:
    last_err: Exception | None = None
    for attempt in range(1, attempts + 1):
        req = urllib.request.Request(
            url,
            method="GET",
            headers={
                "Accept": "application/json",
                "User-Agent": USER_AGENT,
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as exc:
            last_err = exc
            if exc.code in {429, 500, 502, 503, 504} and attempt < attempts:
                time.sleep(0.8 * attempt)
                continue
            raise
        except urllib.error.URLError as exc:
            last_err = exc
            if attempt < attempts:
                time.sleep(0.8 * attempt)
                continue
            raise
    raise RuntimeError(f"Federal Register request failed: {last_err}")


def fetch_rules(
    days_back: int = 45,
    doc_types: list[str] | None = None,
    only_significant: bool = True,
    agencies: list[str] | None = None,
    keyword: str = "",
    upcoming_only: bool = False,
    limit: int = 30,
    timeout: float = 20.0,
) -> tuple[list[dict], dict]:
    days_back = max(1, min(365, int(days_back)))
    limit = max(1, min(200, int(limit)))
    types = doc_types or ["RULE", "PRORULE"]
    agency_slugs = [resolve_agency_slug(a) for a in (agencies or []) if resolve_agency_slug(a)]
    today = datetime.datetime.now(datetime.timezone.utc).date()
    start_date = (today - datetime.timedelta(days=days_back)).isoformat()

    per_page = 100 if upcoming_only else min(100, max(25, limit))
    max_pages = 4 if upcoming_only else min(4, (limit + per_page - 1) // per_page + 1)

    collected: list[dict] = []
    seen: set[str] = set()

    for page in range(1, max_pages + 1):
        if len(collected) >= limit:
            break
        pairs: list[tuple[str, str]] = [
            ("per_page", str(per_page)),
            ("page", str(page)),
            ("order", "newest"),
            ("conditions[publication_date][gte]", start_date),
        ]
        for t in types:
            pairs.append(("conditions[type][]", t))
        if only_significant:
            pairs.append(("conditions[significant]", "1"))
        for slug in agency_slugs:
            pairs.append(("conditions[agencies][]", slug))
        if clean_text(keyword):
            pairs.append(("conditions[term]", clean_text(keyword)))
        for f in FR_FIELDS:
            pairs.append(("fields[]", f))

        url = f"{FR_ENDPOINT}?{urllib.parse.urlencode(pairs)}"
        data = get_json_with_retry(url, timeout=timeout)
        rows = data.get("results") or []
        if not rows:
            break
        for row in rows:
            rec = normalize_document(row, today)
            if not rec or rec["document_number"] in seen:
                continue
            seen.add(rec["document_number"])
            if upcoming_only and rec["next_deadline_date"] is None:
                continue
            collected.append(rec)
            if len(collected) >= limit:
                break
        total_pages = int(data.get("total_pages") or 1)
        if page >= total_pages or len(rows) < per_page:
            break

    collected.sort(
        key=lambda r: (
            -PRIORITY_RANK.get(r["priority"], 0),
            r["next_deadline_days"] if r["next_deadline_days"] is not None else 999999,
            r["publication_date"],
        )
    )

    summary = {
        "returned_records": len(collected),
        "significant_rules": sum(1 for r in collected if r["significant"]),
        "final_rules": sum(1 for r in collected if r["document_type"] == "Rule"),
        "proposed_rules": sum(1 for r in collected if r["document_type"] == "Proposed Rule"),
        "high_priority_records": sum(1 for r in collected if r["priority"] == "HIGH"),
        "upcoming_deadlines_count": sum(1 for r in collected if r["next_deadline_date"] is not None),
        "days_back": days_back,
        "only_significant": only_significant,
        "agencies_requested": agency_slugs,
        "queried_at_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    return collected, summary


def escape_md(val: object) -> str:
    return clean_text(val).replace("|", "\\|")


def render_markdown(records: list[dict], summary: dict) -> str:
    lines = [
        "# US Federal Register Compliance Deadlines Brief",
        "",
        f"- Generated (UTC): `{summary['queried_at_utc']}`",
        f"- Lookback: `{summary['days_back']}` days | Significant only: `{summary['only_significant']}`",
        f"- Returned rules: **{summary['returned_records']}** (`{summary['significant_rules']}` Significant, `{summary['final_rules']}` Final Rules, `{summary['proposed_rules']}` Proposed Rules, `{summary['upcoming_deadlines_count']}` Upcoming Deadlines)",
        "",
    ]

    if records:
        lines.extend(
            [
                "| Priority | Doc # | Type | Agencies | Effective | Comments Close | Next Deadline | CFR | Title | Link |",
                "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
            ]
        )
        for r in records:
            ags = ", ".join(r["agencies"][:2]) or "--"
            cfr = ", ".join(r["cfr_citations"][:2]) or "--"
            next_str = f"{r['next_deadline_date']} ({r['next_deadline_days']}d)" if r["next_deadline_date"] else "--"
            title = escape_md(r["title"])
            if len(title) > 95:
                title = title[:92] + "..."
            lines.append(
                f"| **{r['priority']}** | `{r['document_number']}` | {escape_md(r['document_type'])} | {escape_md(ags)} | "
                f"{r['effective_on'] or '--'} | {r['comments_close_on'] or '--'} | {next_str} | `{escape_md(cfr)}` | {title} | [Rule]({r['html_url']}) |"
            )
        lines.append("")
    else:
        lines.extend(["No matching Federal Register compliance rules found for the selected filters.", ""])

    lines.extend(
        [
            "---",
            f"Automate daily Federal Register compliance alerts (128 MB, n8n/MCP ready) via the hosted Apify Actor: {APIFY_ACTOR_URL}",
            f"Need custom multi-agency RegTech watchlists or executive regulatory briefings? Visit {PASTLIGHT_URL}",
        ]
    )
    return "\n".join(lines) + "\n"


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="fetch_reg_deadlines.py",
        description="Fetch live US Federal Register significant rules, effective dates, and comment deadlines via official public API v1.",
    )
    parser.add_argument("--days", type=int, default=45, help="Publication lookback window in days (1-365).")
    parser.add_argument("--types", default="RULE,PRORULE", help="Comma-separated types: RULE,PRORULE,PRESDOCU,NOTICE.")
    parser.add_argument("--all-rules", action="store_true", help="Include non-significant rules in addition to EO 12866 significant rules.")
    parser.add_argument("--agencies", default="", help="Comma-separated agency acronyms (SEC,FDA,EPA,CFPB,FTC,DOJ,HHS,FCC) or slugs.")
    parser.add_argument("--query", default="", help="Optional full-text Federal Register search query.")
    parser.add_argument("--upcoming-only", action="store_true", help="Keep only rules with a future effective date or comment deadline.")
    parser.add_argument("--limit", type=int, default=25, help="Maximum deduplicated records (1-200).")
    parser.add_argument("--json", action="store_true", help="Output structured JSON instead of Markdown.")
    parser.add_argument("--out", default="", help="Optional output file path.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv if argv is not None else sys.argv[1:])
    types = [clean_text(t).upper() for t in args.types.split(",") if clean_text(t)]
    agencies = [clean_text(a) for a in args.agencies.split(",") if clean_text(a)]

    records, summary = fetch_rules(
        days_back=args.days,
        doc_types=types or ["RULE", "PRORULE"],
        only_significant=not args.all_rules,
        agencies=agencies or None,
        keyword=args.query,
        upcoming_only=bool(args.upcoming_only),
        limit=args.limit,
    )

    if args.json:
        output = json.dumps({"summary": summary, "records": records}, indent=2, ensure_ascii=False) + "\n"
    else:
        output = render_markdown(records, summary)

    if args.out:
        pathlib.Path(args.out).write_text(output, encoding="utf-8", newline="\n")
    else:
        sys.stdout.write(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
