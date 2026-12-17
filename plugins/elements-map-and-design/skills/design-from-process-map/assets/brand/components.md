# Shared report components

## Page layout

Every report uses one centred content column shared by the masthead, tab labels and panels. Wrap the masthead and panels in `.brand-container`: maximum width 1080px, width `calc(100% - 32px)` and automatic inline margins give 16px side gutters on phones. The body has zero margin. Place `.brand-tabs` outside the column, as a direct child of `body` or a full-width wrapper. The bar uses `width: 100%` and `box-sizing: border-box` to fill its containing block; `padding-inline: max(16px, calc((100% - 1080px) / 2))` aligns its labels with the column's content edge. The tab background and bottom rule span the full width. Tab-bar and column layout must not use viewport units.

Model-written reports start from the `shell` command (or `shell_html(...)`) and fill the `<!-- content:ID -->` panel markers; script-built reports call the functions.

## Colour and typography

Use the shell's custom properties for colours and fonts in page-specific Cascading Style Sheets (CSS) and inline Scalable Vector Graphics (SVG). In `color-mix()`, weights can be percentage expressions such as `calc(100% / 4)`, and colours can be nested mixes whose leaf colours use `var()`. Use `var(--font-heading)` or `var(--font-body)` for the family in a `font` shorthand, or use `inherit`, `initial` or `unset` for the entire shorthand.

The checker skips CSS comments. It flags hex, `rgb()`, `hsl()` and other literal colour functions in all CSS properties, and named colours in colour-bearing properties. It applies the corresponding property checks to inline SVG presentation attributes such as `fill`, `stroke`, `filter`, `flood-color` and `lighting-color`.

Use `var(--warn)` for warning pill text and borders and `var(--warn-bg)` for the background, such as for a stale or failing sync. The background mixes the warning colour with the surface colour. The kit defaults meet Web Content Accessibility Guidelines (WCAG) AA text contrast of 4.5:1 in light and dark mode. Set `colors.light.warn` or `colors.dark.warn` in `branding.json` to override that theme's default.

Keep the kit's generated style and masthead logo markup intact. The first `<style data-brand="css">` element is exempt from colour and font checks when its contents exactly match `css()` from the local kit. The masthead logo uses embedded PNG or JPEG data URIs without `srcset`. Inline styles and SVG inside any logo wrapper receive the usual checks. Put page-specific rules in a separate style block.

## Tables

Model-written pages filling shell panels and script-built pages must wrap every
table inside a `.brand-panel` in a `div` with class `brand-table-scroll`.
The wrapper fills the available panel width and contains horizontal scrolling;
the native table fills the wrapper when it fits and grows inside it when needed,
keeping the page within its width. This preserves full-width columns and native
column alignment without viewport units; table headers align left, while numeric columns align right.

Header and body cells wrap at spaces, using normal `overflow-wrap` and
`word-break`; long unbroken tokens make the table scroll. Headers use `var(--muted)`
and weight 600; cells have 7px by 10px padding and 1px `var(--rule)` row lines.
Put class `num` on numeric header and body cells for right alignment. Pages may
add styling in their own style block while preserving containment and word wrapping.

## Masthead logo

Supply a Portable Network Graphics (PNG) or RGB or greyscale Joint Photographic Experts Group (JPEG) image for the required `logo.light` in `branding.json`, and optionally for `logo.dark`. `logo_html()` detects the format from the file contents and embeds each logo in an `<img>` with a base64 data Uniform Resource Identifier (URI) and `alt=""`. The images share one wrapper with `role="img"` and an `aria-label` set to the brand name from `branding.json`. Cascading Style Sheets (CSS) size the images to 56px high with automatic width and show one at a time. The dark logo uses `@media (prefers-color-scheme: dark)` guarded by `:root:not([data-theme="light"])` and the explicit `:root[data-theme="dark"]` selector. When `logo.dark` is omitted or null, the light logo appears in both modes. Missing files, an absent light logo, and unsupported image data produce usage errors from the command line.

## Masthead header

The heading (`h1`) is the `name` from `branding.json`, followed by a space and the report name supplied by the skill, with no colon or other separator. For example, `Elements.cloud Org Diagnostic`. The Hypertext Markup Language (HTML) `<title>` uses the same text. Pass at least one org to `header_html()`.

Directly under the heading, the org line reads `Salesforce org: <reference model name> · Space: <Elements space name> · Data as of <date>`. Use exactly these labels and order, with a space on each side of each middle dot, and nothing else on the line. The reference model name is the analyzed org's name; append ` (sandbox)` when the reference model is a sandbox. The `Data as of` date is when Elements last synced that org, taken from a tool reply. When no reply provides it, omit the entire ` · Data as of <date>` part. For a report covering several orgs, the line reads `Salesforce orgs: <name>, <name>, ... · Space: <space> · Data as of <date>`; when their sync dates differ, the date part is `<earliest> to <latest>`.

Under the org line, the run line reads exactly `Run date <date> · Plugin version <x.y.z>`, with nothing else on the line. The run date is the current date in Coordinated Universal Time (UTC), which `header_html()` and the header and shell commands use by default. The version comes from the installed plugin's manifest at `.claude-plugin/plugin.json`, two folders above the skill folder. Pass its path with `--plugin-manifest PATH`; an explicit `--plugin-version` takes precedence. When the manifest is absent, the run line reads exactly `Run date <date>`.

Place `masthead_line` from `branding.json` under the run line. All dates in the header use the form `9 Nov 2026`.

`header_html()` places the fixed text-only credit `Powered by Elements.cloud` under the publisher's masthead line. The credit uses the `--text` colour token in both themes. When `colors.dark` is omitted or null, the kit derives the dark palette from `colors.light`. Rebrand by replacing `branding.json` and the PNG or JPEG logo files it names. The credit stays in the header when the publisher branding changes.

The header has about 24px of space above it and 16px below it before the tab bar. The logo sits to the left of the heading, vertically centred on it, as described in Masthead logo. The org line, run line, masthead line and credit align with the heading text.

Mark the whole header as non-figures (`data-nofact` on the header element), since names, dates and the version in it are descriptive; a skill's brief may instead mark the `Data as of` date as a fact.

## Tabs

The tab bar sticks to the top of the page on the `surface` colour, with a 1px `rule`-coloured bottom border, using the full-width alignment rule in Page layout. Tabs are buttons in a single horizontally scrollable row with a small gap. Each label uses the body font at about 0.95rem, the `muted` colour, no background, a 3px transparent bottom border and about 12px by 14px padding; the first tab keeps this padding and uses a negative inline-start margin so its label aligns with the column edge. Labels do not wrap. The selected tab (`aria-selected="true"`) uses the `heading` colour, weight 600 and a 3px `accent`-coloured bottom border. Keyboard focus shows a 3px `accent` outline inside the tab with an offset of about -3px, so the horizontally scrolling row does not clip it vertically. Hidden panels are not displayed.

Follow the Accessible Rich Internet Applications (ARIA) tab pattern: use `tablist`, `tab` and `tabpanel` roles, `aria-controls`, roving `tabindex`, and Left, Right, Home and End keys.

Replace each `<!-- content:ID -->` marker with visible text, an SVG, an image or a table. The checker identifies panels by `brand-panel`, `role="tabpanel"`, or an `aria-controls` target of a tab button. It names panels with a remaining marker or missing content, including inactive panels.

## Fact markup

Follow the skill brief's checker command. Use `--markup-only` for briefs that verify figures without fact markup.

Mark a whole displayed number with `data-fact="file.json#path"`. Paths use dot-separated keys, array indices such as `[0]`, and selectors such as `[sfType=Workflow%20Rule]`, which must match exactly one element. Use `data-fact-op="sum"` for one or more whitespace-separated refs or `data-fact-op="pct"` for exactly two refs (numerator and denominator).

Use `data-fact-unknown="file.json#path"` for a displayed Unknown backed by a missing key or null value in an existing file.

After splitting refs and path syntax, each key segment and selector value is URL-decoded once using UTF-8 percent escapes. Use `byType.Apex%20Trigger` for a key containing a space, `%25` for a literal percent sign, and `%2E` for a dot inside a key. Encode literal brackets inside selector values as `%5B` and `%5D`; raw selector values cannot contain brackets. Malformed escapes fail validation. This escaping applies to file-ref paths; filter values and `data-fact-field` use literal text.

An empty path, `data-fact="file.json#"`, selects the document root. With a root array, `data-fact-op="count"` counts its elements, and `data-fact-where` may filter first. `data-fact="file.json#[0].x"` selects the first element's `x` value.

Use `data-fact-op="distinct"`, one array ref in `data-fact`, and `data-fact-field="type.name"` to display the number of distinct values at that dot path inside the elements. Elements lacking the field are ignored; null counts as a value. For example, field values Apex, Flow, Apex produce 2. The field path must be nonempty and contain no brackets.

Both `count` and `distinct` accept `data-fact-where="sfType=Workflow Rule&amp;nodeDetails.isManaged=false"`. All conditions must match before counting. Split conditions at the first `=` and trim the field and value; fields are dot paths, with no brackets. Missing fields do not match. Filters and path selectors compare strings as-is, booleans as `true`/`false`, null as `null`, and numbers as written in the saved JavaScript Object Notation (JSON) file. For example, match a saved `0.0000001` with `[x=0.0000001]` or `data-fact-where="x=0.0000001"`. Zero filter matches gives 0. Conditions without `=` or with empty field segments fail validation.
