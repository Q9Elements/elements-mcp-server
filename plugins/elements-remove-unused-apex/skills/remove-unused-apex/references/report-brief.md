# Build brief: Apex removal review

## Deliverable

Run the packaged renderer from the engagement directory to write `report/04-review-pack.html`, one self-contained HyperText Markup Language (HTML) file.

```sh
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/review_page.py" --engagement . --org-name '<slots.org_label>' --space-name '<slots.space_name>' --ref-model-id '<slots.model_id>'
```

Pass the customer-confirmed reviewer using `--reviewer` when available. Omit `--space-name` or `--ref-model-id` if the corresponding value is unavailable. Use `--out` to override the default path.

The renderer calls `header_html()`, `title_text()` and `css()` from `assets/brand/brand_css.py`. The masthead carries the Salesforce org, Elements space, bundle sync date when available, run date and installed plugin version. The shared masthead supplies the fixed "Powered by Elements.cloud" credit. The page uses the kit's Cascading Style Sheets (CSS) tokens for colours and typography. The group navigation and toolbar serve the review workflow. The candidate table scrolls inside its own container.

## Audience and evidence

Write for the customer who rules on the selected packages. Follow card 04 for evidence and presentation. Use `work/triage/packages.json`, `work/reasoned-candidates.csv` and the saved bundle for package and candidate facts. Show the telemetry window and blind spots above the table in All groups. Show candidate dependencies, reasons for doubt and any recorded rulings. Label unreconciled capacity figures and preserve unknown lengths.

## Done when

Open the generated file in light and dark modes and check that controls and evidence remain legible. Confirm that the reviewer can open evidence, rule on a row or group, save rulings, declare the review finished and export comma-separated values (CSV). The export is a standalone dispositions file.
