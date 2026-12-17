# Build brief for the org-to-process report

## Deliverable

Save a self-contained HyperText Markup Language (HTML) file named `org-to-process.html` in the repository.
Run the bundled shell command with the skill directory's path and the values in Branding. The command
calls `shell_html()`, which supplies the `header_html()` masthead and keyboard-enabled tabs. Use the
masthead as generated. The kit header owns the text-only `Powered by Elements.cloud` credit independently
of publisher branding.

```sh
python3 {skill-dir}/assets/brand/brand_css.py shell \
  --report-name 'Org-to-Process Report' --org 'ORG' --space 'SPACE' \
  --plugin-manifest {skill-dir}/../../.claude-plugin/plugin.json \
  --tab 'record-type-1:RECORD TYPE' --tab 'recommendations:Agent Recommendations' \
  > org-to-process.html
```

Replace `ORG`, `SPACE` and `RECORD TYPE` with the report values. Supply one `--tab 'record-type-N:LABEL'`
per diagram with a unique sequential identifier (ID), in the report's diagram order. Pass the
`recommendations` tab last. Fill every panel at its `<!-- content:ID -->` marker.

Use the shared layout, tabs and table styles in [components.md](../assets/brand/components.md).
Wrap each table in a `div` with class `brand-table-scroll` and use `num` for numeric columns.
Use headings and short paragraphs for process summaries and native `details` and `summary` elements
for expandable evidence. Put any page-specific Cascading Style Sheets (CSS) in a separate `style`
block. Use only `--heading`, `--accent`, `--text`, `--muted`, `--page`, `--surface`, `--rule`,
`--font-heading` and `--font-body` via `var()` or `color-mix()` for page-specific colours and fonts.
Keep the shell's header, logo, tabs, column and tab script intact. Embed all styles and assets in the
page. Source diagram links may point to Elements. Define acronyms at first use in each tab.

## Audience

Write for the people who own the process and decide which activities to automate. Use business language
and identify which statements describe the existing process and which express a recommendation.

## Evidence

Keep each hydrated process map result and any recovered transitions paired with its diagram link and
record type. Use the activity and transition counts verified in workflow step 6 and count the returned
`lifecycleStates` for the state count. Describe unavailable evidence explicitly. Cite each trigger and
outcome with its saved transition label, transition identifier and source diagram link. Escape data
inserted into the markup so that org-authored text appears as literal text.

## Content and story

Use the [persistent report contract](agent-finder.md#persistent-report). Each record-type tab explains
the entry path, main loops and closure paths, then shows lifecycle states, existing automation, counts
for activities, transitions and states, the source diagram link and any warnings. Agent Recommendations
shows the ranked opportunities, evidence and rubric reason with confidence, patterns across diagrams,
and activities assessed but excluded. If the assessment yields no recommendations, give the result and
the exclusions in that tab.

## Tabs

- `tab-record-type-N`: One panel per record-type diagram. Use the record type as the label, or the
  diagram name for a map without a named record type. Use the diagram name to distinguish duplicate labels.
- `tab-recommendations`: Final tab and the one open on load.

Set `button-recommendations` to `aria-selected="true"` and `tabindex="0"`, and remove `hidden` from
`tab-recommendations`. Set every record-type button to `aria-selected="false"` and `tabindex="-1"`,
and put `hidden` on its panel. The bundled tab script reads this initial selection and handles interaction.

## Branding

Use the space name returned by `get_space_context` or `set_active_space` for the selected `teamId`.
Use the Salesforce org name and sandbox status from the `list_reference_models` entry for the diagram's
reference model. For an existing diagram, use its source reference model when available. If the org
cannot be resolved from the evidence or confirmed by the user, use `Unknown` for the org name.
Add `:sandbox` to the `--org` value only for a confirmed sandbox. Pass `--data-as-of YYYY-MM-DD` when a
tool reply establishes the org's sync date. The shell reads the plugin version from the supplied manifest
when present and sets the run date.

## Done when

Open the report at desktop and phone widths in light and dark modes. Confirm that Agent Recommendations
opens first, the tab order follows the diagram order with recommendations last, keyboard navigation
works, and wide tables scroll within their wrapper. Confirm that every panel has its required content and
that its counts, quoted labels and diagram links match the evidence. State any check you could not complete.
