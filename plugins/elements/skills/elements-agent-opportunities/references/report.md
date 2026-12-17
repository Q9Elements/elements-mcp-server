# Report values and replay

Use `values.json`, a JavaScript Object Notation (JSON) object, with one value per template token
plus `DIGEST` and `REPORT_CONTEXT`. Omit the script-owned `BRAND_*` tokens.
Content values are text or finite numbers. Plain values are escaped for HyperText Markup
Language (HTML); keys ending `_HTML` contain locally constructed markup, with org text escaped.
Use explicit unavailable reasons for missing evidence. For fewer than three finalists, leave an
unused `F2_NAME` or `F3_NAME` empty (tab stays disabled and hidden, outside keyboard navigation) and fill its other values with “Unavailable:
no finalist.” The report filler validates all keys before writing either output; exit 2 means fix
all named missing, unknown, empty or leftover tokens and rerun. Exit 0 means open the report.

`REPORT_CONTEXT` is an object copied from saved tool evidence, with these fields:

| Field | Source and contract |
|---|---|
| `space` | Nonempty Elements space name from the listing's `activeSpace.name` or resolved space-context reply |
| `orgs` | Nonempty array of `{ "name": "Production", "sandbox": false }`, using each selected reference model's returned name and sandbox flag as a boolean |
| `data_as_of` | Optional array of sync date strings from retained tool replies such as health `dataAsOf`; accept ISO 8601 dates or timestamps. Omit or use `[]` when none were returned. The masthead shows the earliest and latest dates, or one date when equal. |

For example, a scan of Production and a Development sandbox in Customer Space carries two
`orgs` entries with `sandbox` false and true respectively. Copy names and flags from
`reference-models.json`, and sync dates from `health-*.json`; preserve any `space-context.json`
used to resolve the space. Do not substitute the run date for a missing sync date.

The masthead and panels use `.brand-container` for the shared content column.
The tab bar sits between those containers, with full-window background and rule
and labels aligned to the column through the shared brand styles.

The required `scripts/fill_report.py` step loads `assets/brand/brand_css.py` by file path.
It injects `css()`, `header_html("Agent Opportunities", ...)`, `title_text("Agent Opportunities")`
and `tabs_js()`. The header helper owns the inline logo. The model supplies evidence and content;
the synced brand kit owns colours, fonts, masthead wording and tab appearance and navigation.
The renderer reads the plugin version from `../../.claude-plugin/plugin.json` when present,
and lets the header helper default the run date to today in Coordinated Universal Time (UTC). The HTML title and heading
read `Elements.cloud Agent Opportunities` with the supplied brand kit.

The five sections use `brand-panel` with `tab-exec`, `tab-ranked`, `tab-f1`, `tab-f2` and
`tab-f3` IDs. Buttons use `brand-tab` inside a `brand-tabs` tablist, following the Accessible
Rich Internet Applications (ARIA) pattern with roving focus and Left, Right, Home and End keys.
Charts and badges use brand custom properties; severity red, amber and green retain their
semantic meanings and have dark-mode variants. Keep locally constructed markup free of literal
brand colours and font stacks; use `var(--accent)`, `var(--heading)`, `var(--muted)` and `var(--rule)`.

| Keys | Meaning |
|---|---|
| `REFMODEL_NAME`, `SCANNED_COUNT` | Selected reference model name; summary `objectsScanned` |
| `EXEC_NARRATIVE`, `N_CANDIDATES` | Summary judgment; summary `objectsWithSignal` |
| `N_CONV`, `N_DET`, `N_WELL`, `N_CLEANUP` | Primary Conversational, automation-gap, well-automated and Cleanup counts |
| `N_OVERLOAD`, `N_ASSIST` | Primary or secondary Cognitive-overload and Assistant / deflection counts |
| `COVERAGE_STATEMENT`, `RANKING_STATUS` | Available and unavailable signals; verified or unresolved ranking with reason |
| `TOP_FINALISTS_HTML`, `RANKED_ROWS_HTML` | Summary list items; one table row per acquired object, including score, source, lane and evidence |
| `F1_NAME`, `F1_CLASS`, `F1_NARRATIVE` | Finalist name, primary lane and evidence-backed narrative |
| `F1_RECORDS`, `F1_UNSTR` | Record count; recomputed/server ratios or explicit unverified status |
| `F1_VELOCITY`, `F1_WINDOW_DAYS` | Usage net delta and its reported snapshot window |
| `F1_FLOWS`, `F1_APEX`, `F1_CONFIG` | Manifest incoming Flow references (edges), Apex Class references (edges), and scan configuration-item count |
| `F1_CONTENT_FIELDS` | Qualifying human-content fields and their field-level population |
| `F1_AUTOMATION`, `F1_RECOMMENDATION` | Current automation map; recommended agent shape and expected-impact framing |
| Corresponding `F2_` and `F3_` keys | Same meanings and tab contents for each other finalist |
| `DIGEST` | Coverage line, ranking status, and one paragraph per finalist with score, one-line receipts and limits |

Record each object once in its primary lane. Secondary opportunities can make lane totals exceed
the candidate total. Wrap every table in a `div` with class `brand-table-scroll`; keep ranked rows
inside the template table. The filler adds missing wrappers and preserves existing ones.
A completed file corpus is required for a complete ranked table. Script output
uses `agent-opportunities.html` and `agent-opportunities.md` in the selected output directory.
After the filler writes the digest, keep the required first-line timestamp, then add a title and put "Powered by Elements.cloud" on its own line directly under that title in each Markdown deliverable. Use the same placement for titled reports in chat. For an accompanying data export README or cover note, include the same credit in that note.

The digest begins with `generatedAt: YYYY-MM-DDTHH:MM:SSZ` in Coordinated Universal Time (UTC),
from the system clock. Every HTML report is rendered through the filler so brand pieces are injected automatically.
Use `.elements/{teamId}/{refModelId}/` at the workspace top as the output directory.

Reuse a cached digest less than 24 hours old, measured from that first-line header against the
system clock; explicit re-scan requests bypass it. An absent, malformed, future or stale header
requires re-scan. On replay, present the cached coverage, ranking status and finalist paragraphs,
identify the cached `generatedAt`, and link the saved HTML. Replay calls no scan tool.
