# Branding Elements deliverables

Apply your organisation's branding to supported reports and documents while keeping the Elements credit.

## What you can brand

You can apply your own publisher branding to HTML reports from these core skills:

- Org Diagnostic
- Change Briefing
- Tech Debt
- Package Uninstall
- Agent Opportunities
- Decision Engine
- Multi-Org Analytics
- Org-to-Process (the Agent Finder report)

The Analyze Change Impact, Data Load Impact and Remove Unused Apex playbooks also produce branded HTML reports. Elements Map and Design uses the same branding for its solution overview Word document.


## What the branding controls

Each branded skill has a branding.json file in its assets/brand folder. For example, Example Consulting can set:

- `name`: the publisher name in the report heading and the Word document author, such as Example Consulting.
- `logo.light`: the required logo for light backgrounds, such as example-logo.png. `logo.dark` is optional; without it, the light logo also appears in dark mode.
- `fonts.heading` and `fonts.body`: the typefaces for headings and body text, such as Georgia and Arial.
- `colors.light` and `colors.dark`: the palettes for light and dark mode. Each covers headings, accents, text, muted text, the page background, surfaces and dividing lines, with an optional warning colour. For example, Example Consulting might choose a purple heading and a white surface for light mode. If the dark palette is omitted, it is derived from the light palette.
- `masthead_line`: the sentence under the report header, such as "Prepared by Example Consulting for your team."

The Word document uses the light logo, the light palette, and the first font named in each font setting.


## Choose a logo

Use a PNG or JPEG logo. For JPEG, use red, green and blue (RGB) or greyscale, rather than CMYK. The same logo file works in HTML and Word; SVG and WebP are not supported. The HTML header displays the logo about 56 pixels high, so an image roughly 168 pixels high helps it look sharp.


## Apply your branding

1. Download or fork the plugin so you have your own copy. A plugin installed from the marketplace is replaced when it updates, so changes made there are lost.
2. For each branded skill you use, replace its `branding.json` and the logo files named in it. Keep the logo file names consistent with those in `branding.json`.
3. If you modify an Elements plugin, rename your copy so its plugin name and display name no longer use "Elements".


## The Elements credit

Every deliverable carries the text "Powered by Elements.cloud". It appears in the HTML header, on the Word title page, under the title of Markdown files and titled chat reports, or in the README or cover note accompanying a data export. The credit is separate from `branding.json` and stays when you change your branding. It is governed by the [Elements.cloud App Terms of Service](https://elements.cloud/app-terms-of-service/).


## Check the result

Open an HTML report in a browser in light and dark mode using your system setting, and check it at phone width. Open the Word document and check its title page.

The report checks flag colours and fonts outside the branding settings. Use `branding.json` for your changes instead of editing report pages.
