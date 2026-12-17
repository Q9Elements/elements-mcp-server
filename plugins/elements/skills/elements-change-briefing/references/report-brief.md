# Build brief: change briefing report

## Deliverable

In report folder R, alongside the Markdown report, with date-only filename boundaries, first run the following command, substituting values from the saved replies and the report path. Repeat `--org 'NAME[:sandbox]'` for each org, adding `:sandbox` only for a sandbox. Pass `--data-as-of YYYY-MM-DD` only when known; omit the brackets.

`python3 {skill-dir}/assets/brand/brand_css.py shell --report-name 'Change Briefing' --org 'NAME[:sandbox]' --space 'SPACE' [--data-as-of YYYY-MM-DD] --plugin-manifest {skill-dir}/../../.claude-plugin/plugin.json --tab overview:Overview --tab breakdown:Breakdown --tab movers:Movers --tab evidence:Evidence > change-briefing-{fromDate}-to-{toDate}.html`

Fill each panel at its `<!-- content:ID -->` marker. Add page-specific Cascading Style Sheets (CSS) in a second `<style>` block without restyling the header, logo, tabs or column. Use generous typography, cards, compact tables and evidence disclosures. Use inline Scalable Vector Graphics (SVG) and no external scripts, fonts, images or links. Inline script may implement interaction. Avoid horizontal page scroll at phone width. Define acronyms on first use per tab. Use no em-dashes. Wrap every table in a `div` with class `brand-table-scroll`, as specified in components.md Tables. Every colour and font in page-specific styles and inline SVG uses only the shell's custom properties `--heading`, `--accent`, `--text`, `--muted`, `--page`, `--surface`, `--rule`, `--warn`, `--warn-bg`, `--font-heading` and `--font-body`, through `var(--...)` or `color-mix()` of them; never use hex values, `rgb()`, `hsl()`, named colours or a font-family name.

## Audience

Write for an administrator or architect and an executive skimming Overview. Address the reader as you. Distinguish tool evidence from judgement in plain language, without claim tags.

## Evidence

Read saved replies under R. `manifest.json` is the filtered manifest object with `totalItems`, `window`, `byStatus`, `byType`, `byChangedBy` and `unknownChangedBy`. `governance.json`, when acquired, is the resolved object with `area`, `refModelId`, `timeWindow`, `items`, `cacheAge` and `dataAsOf`. `changes-capture.json` is an array of parsed, hydrated part-loop replies with descriptors and totals; verified row files and `changes-master.ndjson` contain change records; `changes-rows.json` is the verified master saved as a JSON array with `nodeId` on each row. `history/{nodeId}-{historyType}-{skip-or-changeLogId}.json` contains each resolved history or audit reply; history replies contain `changeLogs` and pagination, audit replies contain `auditLog`. `schema.json`, when acquired, contains `types`. Requested current documents are `node/{nodeId}-document.json`. Snapshot files and diffs are local evidence, not tool replies. List sources on each tab and saved raw files in Evidence. Name partial coverage and explain missing evidence; never invent a result or substitute zero for missing evidence.

Every tool-derived figure must be inside an element with `data-fact="<file>#<path>"`, where the file is relative to R and the path uses dot-separated keys, `[n]` indices or `[field=value]` selectors matching exactly one array element. For a sum, put whitespace-separated references in `data-fact` and set `data-fact-op="sum"`; for a percentage use `pct` with numerator and denominator references; for an array length use `count` with one reference. Display a number rounded to its shown decimal places. Use `data-fact-unknown="<file>#<path>"` for a displayed `Unknown` backed by a missing key or null value in an existing file. If the file is unavailable, state the evidence gap in prose. Every digit in visible body text, including headings, key performance indicator (KPI) labels, table column headers and band names, must be covered by one of these attributes; use `data-nofact` for dates, ranks, identifiers, versions and labels containing digits. Selector values cannot contain square brackets (`[` or `]`). Percent-escape path keys and selector values (for example `Apex%20Trigger`, `Workflow%20Rule`, and `%25` for `%`); an empty path such as `file.json#` selects the document root.

For filtered array counts, use `data-fact-op="count"` with one array reference in `data-fact` and `data-fact-where` containing one or more `<field>=<value>` conditions joined by `&`. Fields are dot paths within each element without brackets; values are compared as text, with booleans written `true` or `false`. The displayed number is the count of matching elements. For example, count updated statuses with `data-fact="manifest.json#byStatus" data-fact-op="count" data-fact-where="status=updated"`; this counts matching entries, not their event counts.

Show the distinct-component count in HTML with `data-fact="changes-rows.json#"`, `data-fact-op="distinct"` and `data-fact-field="nodeId"`; use `data-fact-where` when filtering and label partial coverage. Describe velocity (events per day) and diff summaries in words in HTML; show velocity and +N/-M numbers in Markdown. Only show other numeric calculations the checker can validate from saved evidence.

## Content and story

Lead with actionable findings and decisions. Explain the window, filters, event counts versus distinct components, supported anomalies, and coverage. Keep filtered record totals separate from governance context. Distinguish event status from current component state. Summarise snapshot comparisons and limitations, and point readers to the local Markdown and snapshot files in the accompanying response. Keep counts consistent across tabs, format dates as 6 Nov 2026 and use thousands separators. The HTML shows names rather than internal identifiers; identifiers in fact attributes are allowed. Do not expose tool errors or author notes in visible HTML text.

## Tabs

Use these panel IDs:

- `tab-overview`: window, headline changes, supported anomalies and coverage.
- `tab-breakdown`: type, status and author splits, velocity context and available governance context.
- `tab-movers`: selected changes, snapshot comparison summaries and unavailable captures.
- `tab-evidence`: acquisition coverage, reconciliation and saved raw files.

Use compact tables or charts for breakdowns and disclose grouping. Every shown figure carries fact markup.

## Branding

Take the space name from the selected space in the saved `context/space-{skip}.json` replies, and the Salesforce org name and sandbox status from the selected reference model entry in `context/reference-models.json`. Take Data as of from `governance.json` field `dataAsOf` when available; otherwise omit it. The shell uses the plugin manifest when present. `assets/brand/components.md` describes the look.

## Done when

Run `python3 {skill-dir}/assets/brand/check_facts.py <path-to-html> --tab overview --tab breakdown --tab movers --tab evidence` and fix failures and rerun until it exits 0. Check structural and accessibility requirements, evidence coverage and consistency. Open the page at desktop and 375px widths in light and dark modes; check keyboard navigation, readable charts and tables, and HTML parsing. State any check or evidence that could not be completed.
