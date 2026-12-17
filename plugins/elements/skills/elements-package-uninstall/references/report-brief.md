# Build brief: package uninstall plan

## Deliverable

In report folder R, first run the following command, substituting values from the saved replies and the report path. Repeat `--org 'NAME[:sandbox]'` for each org, adding `:sandbox` only for a sandbox.

`{skill-dir}` is the folder containing the skill's `SKILL.md`.

`python3 {skill-dir}/assets/brand/brand_css.py shell --report-name 'Package Uninstall Plan' --org 'NAME[:sandbox]' --space 'SPACE' --plugin-manifest {skill-dir}/../../.claude-plugin/plugin.json --tab overview:Overview --tab blockers:Blockers --tab permissions:Permissions --tab execution:Execution --tab evidence:Evidence > package-uninstall.html`

Fill each panel at its `<!-- content:ID -->` marker. Add page-specific Cascading Style Sheets (CSS) in a second `<style>` block without restyling the header, logo, tabs or column. Use generous typography, cards, compact tables and evidence disclosures. Use inline Scalable Vector Graphics (SVG) and no external scripts, fonts, images or links. Inline script may implement interaction. Avoid horizontal page scroll at phone width. Define acronyms on first use per tab. Use no em-dashes. Wrap every table in a `div` with class `brand-table-scroll`, as specified in components.md Tables. Every colour and font in page-specific styles and inline SVG uses only the shell's custom properties `--heading`, `--accent`, `--text`, `--muted`, `--page`, `--surface`, `--rule`, `--warn`, `--warn-bg`, `--font-heading` and `--font-body`, through `var(--...)` or `color-mix()` of them; never use hex values, `rgb()`, `hsl()`, named colours or a font-family name.

## Audience

Write for an administrator or architect and an executive skimming Overview. Address the reader as you. Distinguish tool evidence from judgement in plain language, without claim tags.

## Evidence

Read saved replies under R. Save parsed replies verbatim as they arrive, resolving file-delivered content into each saved reply; keep pages and native job responses separate. Use these names, with distinct slugs for selections and sequential numbers for repeated calls:

- `discovery/space-<n>.json`, `discovery/models-<n>.json`, `discovery/packages-<n>.json`: space context, reference models and package file jobs, respectively; models contain `referenceModels`, package replies contain file job details, and downloaded parts hold the rows.
- `plan.json`: the plan object with `package`, `summary` and `plan` as described in [plan output](plan-output.md).
- `blockers/page-<n>.json` and `permissions/page-<n>.json`: file job replies with `resultId`, `totalRows` and `parts`, with their respective rows in the downloaded parts.
- `search/reply-<n>.json`: code search replies, including native job status, part descriptors and `totalRows` when provided.
- `details/<slug>/reply-<n>.json`: optional criteria, schema, component, dependency and access replies; their shapes follow the relevant workflow references. Native job replies include status, part descriptors and totals where returned; component replies include node details.

Keep verified native parts and failure files alongside their selection as directed by the workflow. List sources on each tab and list saved raw files in Evidence. Name partial coverage and explain missing evidence; never invent a result or substitute zero for missing evidence. Use only figures addressable in saved JSON replies for fact markup; describe interpretations of downloaded rows without unsupported numerical claims. Distinguish confirmed actionable matches from unconfirmed strings and do not claim that search hits are blockers.

Every tool-derived figure must be inside an element with `data-fact="<file>#<path>"`, where the file is relative to R and the path uses dot-separated keys, `[n]` indices or `[field=value]` selectors matching exactly one array element. For a sum, put whitespace-separated references in `data-fact` and set `data-fact-op="sum"`; for a percentage use `pct` with numerator and denominator references; for an array length use `count` with one reference. Display a number rounded to its shown decimal places. Use `data-fact-unknown="<file>#<path>"` for a displayed `Unknown` backed by a missing key or null value in an existing file. If the file is unavailable, state the evidence gap in prose. Every digit in visible body text, including headings, key performance indicator (KPI) labels, table column headers and band names, must be covered by one of these attributes; use `data-nofact` for dates, ranks, identifiers, versions and labels containing digits. Selector values cannot contain square brackets (`[` or `]`). Percent-escape path keys and selector values (for example `Apex%20Trigger`, `Workflow%20Rule`, and `%25` for `%`); an empty path such as `file.json#` selects the document root.

## Content and story

Lead with the package, actionable findings and decisions. Use component labels and plain customer language. Keep counts consistent across tabs, format dates as 6 Nov 2026 and use thousands separators. Do not expose internal identifiers, tool errors or author notes in visible HTML text. Identifiers in `data-fact`, `data-fact-unknown` and `data-fact-where` attribute values are allowed. Explain the scope of each result and distinguish an assessment from a measured count. Show inventory truncation as a lower bound; when both `inventoryCap` and `inventoryTruncated` are absent, inventory is complete, so omit the cap rather than showing an Unknown tile. The saved work list is keyed by stable identifier; show component names in HTML, with identifiers only in `data-fact` attributes. Explain unavailable evidence. Preserve the distinction between assigned counts for individual holders and a deduplicated user total.

## Tabs

Use these panel IDs:

- `tab-overview`: package, principal findings, inventory scope and coverage limits.
- `tab-blockers`: external references, cross-package ownership, deactivations, and checked-and-clear items.
- `tab-permissions`: holders, package-owned assignment findings and cleanup guidance.
- `tab-execution`: ordered remediation, re-sync, sandbox and production verification, and post-removal checks.
- `tab-evidence`: saved raw files, search confirmation coverage, paging and acquisition gaps, and external integration checks.

## Branding

Take the space name from the selected space in the saved `get_space_context` reply and the Salesforce org name and sandbox status from the selected `referenceModels` entry in the saved `list_reference_models` reply. Omit `--data-as-of`: the workflow reply contracts do not identify the last sync date. The shell uses the plugin manifest when present. `assets/brand/components.md` describes the look.

## Done when

Run `python3 {skill-dir}/assets/brand/check_facts.py <path-to-html> --tab overview --tab blockers --tab permissions --tab execution --tab evidence` and fix failures and rerun until it exits 0. Check the structural and accessibility requirements above, evidence coverage and consistency. Open the page at desktop and 375px widths in light and dark modes; check keyboard navigation, readable tables and HTML parsing. State any check or evidence that could not be completed.
