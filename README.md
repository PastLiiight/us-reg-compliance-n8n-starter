# US Federal Register Compliance Deadlines & Final Rules Starter (CLI + Daily Calendar + n8n)

Zero-dependency Python 3 CLI, daily auto-updating regulatory compliance calendar ([`LIVE-COMPLIANCE-DEADLINES.md`](LIVE-COMPLIANCE-DEADLINES.md)), and ready-to-import 5-node **n8n** workflow template for tracking **EO 12866 Significant US Final Rules, Proposed Rules, Executive Orders, compliance effective dates, and open public comment deadlines** directly from the official **U.S. Federal Register API v1**.

## What Is Included
- **[`LIVE-COMPLIANCE-DEADLINES.md`](LIVE-COMPLIANCE-DEADLINES.md)**: Refreshed automatically every day at `07:45 UTC` via GitHub Actions with active Significant Final & Proposed Rules, `effective_on` & `comments_close_on` countdowns, CFR citations, and SHA-256 diff fingerprints.
- **`fetch_reg_deadlines.py`**: Pure Python 3 standard-library CLI (zero `pip install`) supporting agency acronyms (`SEC`, `FDA`, `EPA`, `FTC`, `CFPB`, `DOJ`, `HHS`, `FCC`, `FINCEN`, `BIS`), deadline urgency flags (`IMMINENT_EFFECTIVE_DATE`, `URGENT_COMMENT_DEADLINE`, `COMPLIANCE_EXTENSION_OR_CORRECTION`), and JSON/Markdown output.
- **`update_index.py`**: Reproducible daily regulatory calendar builder powering `LIVE-COMPLIANCE-DEADLINES.md`.
- **`n8n-reg-compliance-alert.json`**: 5-node n8n workflow (`Daily Trigger -> Apify US Reg Compliance Diff -> IF priority == "HIGH" -> Format Alert -> Slack / Webhook POST`).
- **Hosted Cloud Actor (128 MB, zero proxy cost, MCP/n8n ready)**: [apify.com/zhengheee/us-reg-compliance-diff](https://apify.com/zhengheee/us-reg-compliance-diff)

## Quickstart (CLI)

Requires Python 3.10+ with zero third-party packages:

```bash
python fetch_reg_deadlines.py --days 45 --limit 25
```

Monitor SEC, CFPB, FinCEN, and CFTC rulemakings with upcoming deadlines as JSON:

```bash
python fetch_reg_deadlines.py --agencies SEC,CFPB,FINCEN,CFTC --all-rules --upcoming-only --days 30 --json
```

### CLI Options
| Flag | Default | Description |
| --- | --- | --- |
| `--days` | `45` | Publication lookback window in calendar days (`1` to `365`). |
| `--types` | `RULE,PRORULE` | Comma-separated Federal Register types (`RULE`, `PRORULE`, `PRESDOCU`, `NOTICE`). |
| `--all-rules` | `false` | Include non-significant rules alongside EO 12866 significant rules. |
| `--agencies` | `""` | Comma-separated acronyms (`SEC,FDA,EPA,FTC,CFPB,DOJ,HHS,FCC`) or official agency slugs. |
| `--query` | `""` | Optional Federal Register full-text query. |
| `--upcoming-only` | `false` | Return only rules with an upcoming future effective date or comment close date. |
| `--limit` | `25` | Maximum deduplicated records (`1` to `200`). |
| `--json` | `false` | Emit structured JSON instead of a Markdown brief. |
| `--out` | `""` | Write output to a file instead of stdout. |

## Sample JSON Output

```json
{
  "document_number": "2026-25711",
  "document_type": "Proposed Rule",
  "significant": true,
  "priority": "HIGH",
  "signal_flags": [
    "SIGNIFICANT_RULE",
    "PROPOSED_RULE",
    "IMMINENT_EFFECTIVE_DATE",
    "OPEN_COMMENT_PERIOD",
    "HIGH_IMPACT_AGENCY"
  ],
  "title": "Broker-Dealer Financial Responsibility Rules as Applied to Tokenized Securities and Non-Security Crypto Assets",
  "agencies": ["Securities and Exchange Commission"],
  "publication_date": "2026-12-17",
  "effective_on": "2026-12-17",
  "comments_close_on": "2027-02-16",
  "next_deadline_date": "2026-12-17",
  "next_deadline_days": 0,
  "cfr_citations": ["17 CFR 240", "17 CFR 249"],
  "html_url": "https://www.federalregister.gov/d/2026-25711",
  "snapshot_sha256": "c71e2a..."
}
```

## n8n Workflow Import Guide

1. In n8n, open **Workflows -> Import from File** and upload `n8n-reg-compliance-alert.json`.
2. Add two n8n environment variables:
   - `APIFY_API_TOKEN`: Your Apify API token for calling [apify.com/zhengheee/us-reg-compliance-diff](https://apify.com/zhengheee/us-reg-compliance-diff).
   - `ALERT_WEBHOOK_URL`: Your Slack Incoming Webhook, Microsoft Teams, Discord, or GRC/compliance webhook URL.
3. Optional: customize `agencies` (e.g. `["SEC", "FDA", "EPA", "CFPB"]`), `keywords`, or `onlyUpcomingDeadlines` inside the HTTP Request node.
4. Click **Test Workflow** to verify `HIGH` priority compliance deadlines post cleanly, then toggle **Active**.

## Data Source & Compliance
- Reads exclusively official public U.S. Federal Register API v1 (`federalregister.gov`, public domain U.S. Government publications under 17 U.S.C. § 105). No API key, login, or proxy required.
- Informational workflow aid, not legal advice; always verify the official Federal Register publication link.

## Hosted Cloud Monitor & Custom RegTech Watchlists
- **Hosted Apify Actor**: [apify.com/zhengheee/us-reg-compliance-diff](https://apify.com/zhengheee/us-reg-compliance-diff)
- **Custom Regulatory & Compliance Briefings**: [pastlight.dev](https://pastlight.dev/)
