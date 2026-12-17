# Build brief: tech debt analysis report

## Deliverable

In report folder R alongside `tech-debt.md` and `candidates.json`, first run the following command, substituting values from the saved replies and the report path. Repeat `--org 'NAME[:sandbox]'` for each org, adding `:sandbox` only for a sandbox. Pass `--data-as-of YYYY-MM-DD` only when known; omit the brackets.

`{skill-dir}` is the folder containing the skill's `SKILL.md`.

`python3 {skill-dir}/assets/brand/brand_css.py shell --report-name 'Tech Debt Analysis' --org 'NAME[:sandbox]' --space 'SPACE' [--data-as-of YYYY-MM-DD] --plugin-manifest {skill-dir}/../../.claude-plugin/plugin.json --tab overview:Overview --tab coverage:Coverage --tab candidates:Candidates --tab followup:Follow-up --tab evidence:Evidence > tech-debt.html`

Fill each panel at its `<!-- content:ID -->` marker. Add page-specific Cascading Style Sheets (CSS) in a second `<style>` block without restyling the header, logo, tabs or column. Use generous typography, cards, compact tables and evidence disclosures. Use inline Scalable Vector Graphics (SVG) and no external scripts, fonts, images or links. Inline script may implement interaction. Avoid horizontal page scroll at phone width. Define acronyms on first use per tab. Use no em-dashes. Wrap every table in a `div` with class `brand-table-scroll`, as specified in components.md Tables. Every colour and font in page-specific styles and inline SVG uses only the shell's custom properties `--heading`, `--accent`, `--text`, `--muted`, `--page`, `--surface`, `--rule`, `--warn`, `--warn-bg`, `--font-heading` and `--font-body`, through `var(--...)` or `color-mix()` of them; never use hex values, `rgb()`, `hsl()`, named colours or a font-family name.

## Audience

Write for an administrator or architect and an executive skimming Overview. Address the reader as you. Distinguish tool evidence from judgement in plain language, without claim tags.

## Evidence

Read saved replies under R. `health/tech_debt.json` is the resolved health reply with `items`, `cacheAge` and `dataAsOf`. `replies/<tool>/<selection>/<sequence>.json` preserves each parsed tool reply verbatim, including refusals and continuation replies. `resolved/<tool>/<selection>/<sequence>.json` contains its hydrated values; verified file rows may remain top-level JSON arrays in `resolved/<tool>/<selection>/rows.json`, referenced as `resolved/<tool>/<selection>/rows.json#`. Criteria replies contain `totalItems`, `viewSpec` and native job fields; chart replies contain `items` and `totalItems`; dependency manifests contain `nodes` with `count` and `byType`, `failed` and `totalItems`; history replies contain `changeLogs` and paging fields; code-search replies contain native job fields and rows with `referencesFound`. Keep selections, pages and result identities distinct. `candidates.json` is derived, with `coverage`, `candidates` and `gaps`; use it to reconcile the report, not as a raw reply. List sources on each tab and saved raw files in Evidence. Name partial coverage and explain missing evidence; never invent a result or substitute zero for missing evidence. Explain derived scores the checker cannot express in words in HTML and show their numbers only in Markdown. Display numeric coverage figures only when the checker can express them from saved evidence; otherwise describe coverage in words and retain the calculation in Markdown.

Every tool-derived figure must be inside an element with `data-fact="<file>#<path>"`, where the file is relative to R and the path uses dot-separated keys, `[n]` indices or `[field=value]` selectors matching exactly one array element. For a sum, put whitespace-separated references in `data-fact` and set `data-fact-op="sum"`; for a percentage use `pct` with numerator and denominator references; for an array length use `count` with one reference. Display a number rounded to its shown decimal places. Use `data-fact-unknown="<file>#<path>"` for a displayed `Unknown` backed by a missing key or null value in an existing file. If the file is unavailable, state the evidence gap in prose. Every digit in visible body text, including headings, key performance indicator (KPI) labels, table column headers and band names, must be covered by one of these attributes; use `data-nofact` for dates, ranks, identifiers, versions and labels containing digits. Selector values cannot contain square brackets (`[` or `]`). Percent-escape path keys and selector values (for example `Apex%20Trigger`, `Workflow%20Rule`, and `%25` for `%`); an empty path such as `file.json#` selects the document root.

For counts of drill rows by type, use `data-fact-op="count"` with one array reference in `data-fact` and `data-fact-where` containing one or more `<field>=<value>` conditions joined by `&`. Fields are dot paths within each element without brackets; values are compared as text, with booleans written `true` or `false`. The displayed number is the count of matching elements. For example, count Workflow Rule rows with `data-fact="drills/<slug>.json#items" data-fact-op="count" data-fact-where="sfType=Workflow Rule"`.


## Content and story

Lead with actionable findings and decisions. Show the selection, shortlist scope, coverage, ranked candidates, evidence follow-up and provenance from the Markdown report. Distinguish incoming dependency edges from components and explain that zero edges alone does not establish safe deletion. State that candidates outside the shortlist are not scored. Preserve slice-only scope and identify unavailable sections when ranking was not requested. Keep counts consistent across tabs, format dates as 6 Nov 2026 and use thousands separators. The HTML shows names only, not internal identifiers, tool errors or author notes. Identifiers in fact attributes are allowed. Explain the scope of each result and distinguish judgement from measured counts.

## Tabs

Use these panel IDs:

- `tab-overview`: executive findings, recommended actions, shortlist scope and coverage gaps.
- `tab-coverage`: per-view coverage, selection and exclusions, with unavailable values qualified.
- `tab-candidates`: ranked shortlist, dependency evidence, recency and next actions.
- `tab-followup`: candidates whose evidence or scores are unknown and the evidence needed.
- `tab-evidence`: provenance, saved replies, limitations and requested chart-slice records with their coverage.

## Branding

Take the space name from the saved `get_space_context` reply and the Salesforce org name and sandbox status from the selected reference model entry in the saved `list_reference_models` reply, resolving file-delivered content as needed. Take Data as of from `health/tech_debt.json` field `dataAsOf`; omit it when unavailable. The shell uses the plugin manifest when present. `assets/brand/components.md` describes the look.

## Done when

Run `python3 {skill-dir}/assets/brand/check_facts.py <path-to-tech-debt.html> --tab overview --tab coverage --tab candidates --tab followup --tab evidence` and fix failures and rerun until it exits 0. Check structure, accessibility, evidence coverage and consistency. Open the page at desktop and 375px widths in light and dark modes; check keyboard navigation, readable charts and tables, and HTML parsing. State any check or evidence that could not be completed.
