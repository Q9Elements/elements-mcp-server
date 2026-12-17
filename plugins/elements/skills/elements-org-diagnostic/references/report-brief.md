# Build brief: org diagnostic report

## Deliverable

In report folder R alongside `org-diagnostic.md`, first run the following command, substituting values from the saved replies and the report path. Repeat `--org 'NAME[:sandbox]'` for each org, adding `:sandbox` only for a sandbox. Pass `--data-as-of YYYY-MM-DD` only when known; omit the brackets.

`{skill-dir}` is the absolute path of the folder containing this skill's `SKILL.md`.

`python3 {skill-dir}/assets/brand/brand_css.py shell --report-name 'Org Diagnostic' --org 'NAME[:sandbox]' --space 'SPACE' [--data-as-of YYYY-MM-DD] --plugin-manifest {skill-dir}/../../.claude-plugin/plugin.json --tab overview:Overview --tab structure:Structure --tab automation:Automation --tab 'tech_debt:Tech Debt' --tab compliance:Compliance --tab governance:Governance --tab objects:Objects --tab evidence:Evidence > org-diagnostic.html`

Fill each panel at its `<!-- content:ID -->` marker. Add page-specific Cascading Style Sheets (CSS) in a second `<style>` block without restyling the header, logo, tabs or column. Use generous typography, cards, compact tables and evidence disclosures. Use inline Scalable Vector Graphics (SVG) and no external scripts, fonts, images or links. Inline script may implement interaction. Avoid horizontal page scroll at phone width. Define acronyms on first use per tab. Use no em-dashes. Wrap every table in a `div` with class `brand-table-scroll`, as specified in components.md Tables. Every colour and font in page-specific styles and inline SVG uses only the shell's custom properties `--heading`, `--accent`, `--text`, `--muted`, `--page`, `--surface`, `--rule`, `--warn`, `--warn-bg`, `--font-heading` and `--font-body`, through `var(--...)` or `color-mix()` of them; never use hex values, `rgb()`, `hsl()`, named colours or a font-family name.

## Audience

Write for an administrator or architect and an executive skimming Overview. Address the reader as you. Distinguish tool evidence from judgement in plain language, without claim tags.

## Evidence

Read saved replies under R. Context replies are `context/*.json`, health replies are `health/<area>.json`, object analytics are `objects/<analysis>.json`, and drills are `drills/<slug>.json`. A saved drill is an object with merged `items` and its reported `totalRows`; an exhaustive object corpus has merged `items` and reported `pagination.totalItems`. List sources on each tab and list saved raw files in Evidence. Name partial coverage and explain missing evidence; never invent a result or substitute zero for missing evidence.

Every tool-derived figure must be inside an element with `data-fact="<file>#<path>"`, where the file is relative to R and the path uses dot-separated keys, `[n]` indices or `[field=value]` selectors matching exactly one array element. For a sum, put whitespace-separated references in `data-fact` and set `data-fact-op="sum"`; for a percentage use `pct` with numerator and denominator references; for an array length use `count` with one reference. Display a number rounded to its shown decimal places. Use `data-fact-unknown="<file>#<path>"` for a displayed `Unknown` backed by a missing key or null value in an existing file. If the file is unavailable, state the evidence gap in prose. Every digit in visible body text, including headings, key performance indicator (KPI) labels, table column headers and band names, must be covered by one of these attributes; use `data-nofact` for dates, ranks, identifiers, versions and labels containing digits. Selector values cannot contain square brackets (`[` or `]`). Percent-escape path keys and selector values (for example `Apex%20Trigger`, `Workflow%20Rule`, and `%25` for `%`); an empty path such as `file.json#` selects the document root.

For counts of drill rows by type, use `data-fact-op="count"` with one array reference in `data-fact` and `data-fact-where` containing one or more `<field>=<value>` conditions joined by `&`. Fields are dot paths within each element without brackets; values are compared as text, with booleans written `true` or `false`. The displayed number is the count of matching elements. For example, count Workflow Rule rows with `data-fact="drills/<slug>.json#items" data-fact-op="count" data-fact-where="sfType=Workflow Rule"`.

## Content and story

Lead with actionable findings and decisions. Use component labels and plain customer language. Keep counts consistent across tabs, format dates as 6 Nov 2026 and use thousands separators. The Markdown cache retains reference model names and identifiers; the HTML shows names only. Keep internal identifiers, tool error codes and author notes out of visible HTML text. Identifiers in `data-fact`, `data-fact-unknown` and `data-fact-where` attribute values are allowed. Explain the scope of each result and distinguish an assessment from a measured count.

## Tabs

Use these panel IDs:

- `tab-overview`: overall risk with its two to three sentence rationale, five area severity tiles, coverage gaps, data as of and core assessment age from `coreGeneratedAt` in the Markdown cache header. Measure that age at `generatedAt` and mark it with `data-nofact`.
- `tab-structure`, `tab-automation`, `tab-tech_debt`, `tab-compliance`, `tab-governance`: each area's severity, one-sentence summary, three to five concerns, and bar charts for each item's breakdown using inline SVG or CSS bars.
- `tab-objects`: show available field population bands and top dependent objects. Report acquired rows and the server's total when available, for each analysis. For each refusal or failure, name the affected analysis, quote the server's `message` verbatim when present, otherwise describe the refusal or failure in plain language. For example, say that the connection lacks a required permission. State the coverage gap and fill this panel even when both analyses are unavailable.
- `tab-evidence`: each drilled slice's rows and that slice's own reported total, plus the saved raw files.

When a set of items or breakdown keys exceeds about 12 readable bars, chart totals per item or the top keys by value with an other remainder computed using `data-fact-op="sum"`. Put the full per-key split in a table inside an evidence disclosure and say on the page what was grouped. Every shown figure carries `data-fact`.

## Branding

Take the space name from `context/space.json` and the reference model name and sandbox status from the selected `refModelId` entry in `context/reference-models.json`. Take Data as of from the health replies' `dataAsOf`; omit it when absent. The shell uses the plugin manifest when present. `assets/brand/components.md` describes the look.

## Done when

Run `python3 {skill-dir}/assets/brand/check_facts.py <path-to-org-diagnostic.html> --tab overview --tab structure --tab automation --tab tech_debt --tab compliance --tab governance --tab objects --tab evidence` and fix failures and rerun until it exits 0. Check the structural and accessibility requirements above, evidence coverage and consistency. Open the page at desktop and 375px widths in light and dark modes; check keyboard navigation, readable charts and tables, and HTML parsing. State any check or evidence that could not be completed.
