#!/usr/bin/env python3
"""Shared report branding, using only Python 3.8+ standard library modules.

css() returns Cascading Style Sheets (CSS) and style_html() wraps it for the
checker. logo_html() embeds the named logo images as data Uniform Resource
Identifiers (URIs). Logos must be Portable Network Graphics (PNG) or Joint
Photographic Experts Group (JPEG) images.
tabs_js() returns a script element. header_html(
report_name, orgs, space, run_date=None, plugin_version=None, data_as_of=None) returns the
masthead. title_text(report_name) returns escaped brand and report names,
separated by one space, for a Hypertext Markup Language (HTML) title element.
All assets are read beside this module, including in a synced assets/brand folder.

The header takes a nonempty list of {name, sandbox: bool} org dictionaries,
space and version strings, and datetime.date objects. data_as_of is None, one
date, or an (earliest, latest) tuple; equal endpoints render once. Dates use
English month abbreviations and unpadded days, such as 9 Nov 2026. Text is
HTML-escaped; dates and a supplied version each carry data-nofact. The heading is the
brand name, a space and report_name. The org line uses Salesforce org: (or
Salesforce orgs:), comma-separated names with optional (sandbox) suffixes,
then Space: and optional Data as of, separated by spaced middle dots. The run
line reads Run date <date> · Plugin version <version> when supplied, and Run
date <date> otherwise. The publisher's masthead_line and the text-only
Powered by Elements.cloud credit follow the run line.
An omitted run_date defaults to the current date in Coordinated Universal Time (UTC).

shell_html(report_name, orgs, space, tabs, run_date=None, plugin_version=None,
data_as_of=None) returns a complete self-contained HTML document with inline
styles, masthead, tabs, empty panels and tabs_js().
tabs is a nonempty sequence of (identifier, label) pairs; unique identifiers
use letters A through Z (either case), digits, underscores or hyphens.
Labels are nonempty. Invalid tabs raise
ValueError. Panels have IDs tab-ID and <!-- content:ID --> insertion markers;
the first tab is selected. Tab labels carry data-nofact as descriptive text.
Model-written reports start from the shell and fill the panels; script-built
reports call the functions. Both wrap every panel table in a div with class
brand-table-scroll so fitting tables fill the panel and wide tables scroll
inside their own box. Cells wrap at spaces and preserve unbroken words.

Command line: css, logo and tabs-js print the respective helpers. header
--report-name NAME --org NAME[:sandbox] (repeatable) --space SPACE
[--run-date YYYY-MM-DD] [--plugin-version VERSION] [--plugin-manifest PATH]
[--data-as-of YYYY-MM-DD[:YYYY-MM-DD]] prints the masthead. shell takes the same
arguments plus repeatable --tab ID:LABEL and prints the document. --run-date
defaults to today's UTC date. An existing JavaScript Object Notation (JSON)
manifest supplies its version;
an absent manifest omits the version. --plugin-version takes precedence.
Missing required arguments, malformed dates, invalid tabs, unsupported logo
formats and unreadable or malformed existing manifests produce an argparse
usage error with exit status 2.

Classes: brand-container is the centred 1080px maximum content column with 16px
side gutters on narrow screens. Use it around the masthead and panels.
brand-tabs is a full-width sticky, scrollable tablist outside brand-container,
a direct child of body or a full-width wrapper. Its width is 100% of that
containing block; padding-inline max(16px, calc((100% - 1080px) / 2)) aligns
its labels with the column's content edge. The first brand-tab has zero left
padding to align its label precisely. Tab-bar and column layout must not use
viewport units.
brand-tab marks each
button; brand-panel marks panels; brand-logo wraps brand-logo-light and optional
brand-logo-dark images. The logo wrapper owns the accessible brand name.
brand-header is the masthead grid; brand-header-title is its h1;
brand-header-orgs, brand-header-run, brand-header-line and brand-header-credit
are the following paragraphs. The logo centres vertically beside the heading;
all paragraphs align with the heading text.

Accessible Rich Internet Applications (ARIA) markup contract: give brand-tabs
role="tablist" and an aria-label. Each brand-tab button has role="tab", a unique
id, aria-controls="tab-ID", aria-selected="true" or "false", and tabindex="0"
for the selected button or "-1" otherwise. Each brand-panel has role="tabpanel",
id="tab-ID", aria-labelledby pointing to its button, and tabindex="0". Put
hidden on unselected panels. Include tabs_js() after the markup. Each tablist
owns its buttons; panel IDs are unique across the document. Click, Left/Right,
Home and End select a tab, with selection following keyboard focus.
"""
import argparse
from base64 import b64encode
import colorsys
from datetime import date, datetime, timezone
from html import escape
import json
import re
from pathlib import Path
from stat import S_ISREG


ELEMENTS_CREDIT = 'Powered by Elements.cloud'
LIGHT_WARNING = '#854800'
DARK_WARNING = '#f6bb57'


def _branding():
    return json.loads((Path(__file__).resolve().parent / 'branding.json').read_text(encoding='utf-8'))


def _properties(values):
    return '\n'.join('  --{}: {};'.format(key, value) for key, value in values.items())


def _rgb(value):
    value = value.lstrip('#')
    if len(value) == 3:
        value = ''.join(char * 2 for char in value)
    return tuple(int(value[i:i + 2], 16) / 255 for i in (0, 2, 4))


def _luminance(value):
    # Web Content Accessibility Guidelines (WCAG) relative luminance in sRGB.
    linear = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4
              for v in _rgb(value)]
    return sum(channel * weight for channel, weight in zip(linear, (.2126, .7152, .0722)))


def _shade(value, lightness):
    hue, _, saturation = colorsys.rgb_to_hls(*_rgb(value))
    return '#' + ''.join('{:02x}'.format(round(channel * 255))
                         for channel in colorsys.hls_to_rgb(hue, lightness, saturation))


def _derive_dark(light):
    dark = {key: _shade(light[key], level) for key, level in
            (('page', .06), ('surface', .10), ('rule', .25))}
    surface = _luminance(dark['surface'])
    for key, minimum in (('heading', 7), ('text', 7), ('muted', 4.5), ('accent', 4.5)):
        # Check quantized output, so hex rounding cannot lower the promised ratio.
        for step in range(500, 1001):
            candidate = _shade(light[key], step / 1000)
            if (_luminance(candidate) + .05) / (surface + .05) >= minimum:
                dark[key] = candidate
                break
    return dark


def css():
    """Return one CSS block for local brand colours, fonts and components.

    Wrap each panel table in .brand-table-scroll. The wrapper constrains the
    scroll box while the native table fills its width and can grow for long
    tokens. Making the table itself a block scroll box leaves an anonymous
    inner table whose columns need not fill spare width, so the wrapper
    preserves both full-width columns and local horizontal scrolling.
    """
    brand = _branding()
    colors = brand['colors']
    light_palette = {'warn': LIGHT_WARNING, **colors['light']}
    light = ':root {\n' + _properties(light_palette) + '\n' + _properties({
        'warn-bg': 'color-mix(in srgb, var(--warn) 12%, var(--surface))',
        'font-heading': brand['fonts']['heading'],
        'font-body': brand['fonts']['body']}) + '\n}\n'
    dark_palette = colors.get('dark')
    if dark_palette is None:
        dark_palette = _derive_dark(light_palette)
    dark = _properties({'warn': DARK_WARNING, **dark_palette})
    switch = ''
    if brand['logo'].get('dark') is not None:
        switch = '{selector} .brand-logo-light {{ display: none; }}\n' \
                 '{selector} .brand-logo-dark {{ display: inline; }}\n'
    automatic = ':root:not([data-theme="light"])'
    explicit = ':root[data-theme="dark"]'
    return (light + '@media (prefers-color-scheme: dark) {\n' + automatic + ' {\n' +
            dark + '\n}\n' + switch.format(selector=automatic) + '}\n' +
            explicit + ' {\n' + dark + '\n}\n' + switch.format(selector=explicit) + r"""
body { margin: 0; background: var(--page); color: var(--text); font-family: var(--font-body); }
.brand-container { max-width: 1080px; width: calc(100% - 32px); margin-inline: auto; }
h1, h2, h3, h4, h5, h6 { color: var(--heading); font-family: var(--font-heading); }
.brand-header {
  display: grid; grid-template-columns: auto minmax(0, 1fr); column-gap: 16px; row-gap: 8px;
  padding-top: 24px; padding-bottom: 16px;
}
.brand-header > .brand-logo { grid-column: 1; grid-row: 1; align-self: center; }
.brand-header-title { grid-column: 2; grid-row: 1; margin: 0; align-self: center; }
.brand-header-orgs, .brand-header-run, .brand-header-line, .brand-header-credit {
  grid-column: 2; margin: 0;
}
.brand-header-credit { color: var(--text); font-size: .875rem; }
.brand-tabs {
  width: 100%; box-sizing: border-box;
  padding-inline: max(16px, calc((100% - 1080px) / 2));
  position: sticky; top: 0; z-index: 10; display: flex; gap: 4px;
  overflow-x: auto; background: var(--surface); border-bottom: 1px solid var(--rule);
}
.brand-tab {
  flex: 0 0 auto; font-family: var(--font-body); font-size: .95rem;
  color: var(--muted); background: none; border: 0;
  border-bottom: 3px solid transparent; padding: 12px 14px; white-space: nowrap;
}
.brand-tab[aria-selected="true"] {
  color: var(--heading); font-weight: 600; border-bottom-color: var(--accent);
}
.brand-tab:first-child { margin-inline-start: -14px; }
.brand-tab:focus-visible { outline: 3px solid var(--accent); outline-offset: -3px; }
.brand-panel { min-width: 0; }
.brand-panel[hidden] { display: none; }
.brand-panel .brand-table-scroll {
  width: 100%; max-width: 100%; min-width: 0; box-sizing: border-box; overflow-x: auto;
}
.brand-panel table { width: 100%; table-layout: auto; border-collapse: collapse; }
.brand-panel th, .brand-panel td {
  overflow-wrap: normal; word-break: normal;
  padding: 7px 10px; border-bottom: 1px solid var(--rule);
}
.brand-panel th { color: var(--muted); font-weight: 600; text-align: left; }
.brand-panel th.num, .brand-panel td.num { text-align: right; }
.brand-logo img { height: 56px; width: auto; }
.brand-logo .brand-logo-dark { display: none; }
""")


def style_html():
    """Return the generated style element with its checker marker."""
    return '<style data-brand="css">' + css() + '</style>'


def logo_html():
    """Embed the named masthead logo images in an accessible wrapper."""
    brand = _branding()
    logos = brand['logo']
    if logos.get('light') is None:
        raise ValueError('logo.light is required')
    copies = []
    for mode, filename in (('light', logos['light']), ('dark', logos.get('dark'))):
        if filename is None:
            continue
        try:
            source = (Path(__file__).resolve().parent / filename).read_bytes()
        except OSError as error:
            if isinstance(error, FileNotFoundError):
                raise ValueError('{}: logo file is missing'.format(filename)) from error
            raise
        if source.startswith(b'\x89PNG\r\n\x1a\n'):
            media_type = 'png'
        elif source.startswith(b'\xff\xd8\xff'):
            components = _jpeg_components(source)
            if components not in (1, 3):
                raise ValueError('{}: logos must be PNG or RGB/greyscale JPEG'.format(filename))
            media_type = 'jpeg'
        else:
            raise ValueError('{}: logos must be PNG or RGB/greyscale JPEG'.format(filename))
        payload = b64encode(source).decode('ascii')
        copies.append('<img class="brand-logo-{}" src="data:image/{};base64,{}" alt="" />'
                      .format(mode, media_type, payload))
    return '<span class="brand-logo" role="img" aria-label="{}" data-brand="logo">{}</span>'.format(
        escape(brand['name'], quote=True), ''.join(copies))


def _jpeg_components(source):
    """Return the component count from a JPEG start-of-frame marker."""
    sof_markers = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
                   0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
    index = 2
    while index < len(source):
        if source[index] != 0xFF:
            index += 1
            continue
        while index < len(source) and source[index] == 0xFF:
            index += 1
        if index >= len(source):
            break
        marker = source[index]
        index += 1
        if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7 or marker == 0x01:
            continue
        if index + 2 > len(source):
            break
        length = int.from_bytes(source[index:index + 2], 'big')
        if length < 2 or index + length > len(source):
            break
        if marker in sof_markers:
            if length < 8:
                return None
            return source[index + 7]
        index += length
    return None


def _date_text(value):
    months = ('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
              'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec')
    return '{} {} {}'.format(value.day, months[value.month - 1], value.year)


def _nofact(value):
    return '<span data-nofact="">' + escape(value) + '</span>'


def title_text(report_name):
    """Return escaped brand and report names for an HTML title element."""
    return escape(_branding()['name'] + ' ' + report_name)


def header_html(report_name, orgs, space, run_date=None, plugin_version=None, data_as_of=None):
    """Return escaped masthead markup using the local brand and logo_html().

    orgs is a nonempty list of {name, sandbox: bool} dictionaries. An empty
    list raises ValueError. run_date is
    a datetime.date or None for today's UTC date; data_as_of is None, a date,
    or an (earliest, latest) tuple.
    Equal endpoints render once. English dates and a supplied plugin_version
    each carry data-nofact. The module docstring defines the labels and class
    contract.
    """
    if not orgs:
        raise ValueError('at least one org is required')
    brand = _branding()
    if run_date is None:
        run_date = datetime.now(timezone.utc).date()
    org_names = ', '.join(org['name'] + (' (sandbox)' if org['sandbox'] else '')
                          for org in orgs)
    label = 'Salesforce org: ' if len(orgs) == 1 else 'Salesforce orgs: '
    org_line = label + org_names + ' · Space: ' + space
    org_line = escape(org_line)
    if data_as_of is not None:
        dates = data_as_of if isinstance(data_as_of, tuple) else (data_as_of,)
        if len(dates) == 2 and dates[0] == dates[1]:
            dates = dates[:1]
        org_line += ' · Data as of ' + ' to '.join(_nofact(_date_text(value)) for value in dates)
    run_line = 'Run date ' + _nofact(_date_text(run_date))
    if plugin_version is not None:
        run_line += ' · Plugin version ' + _nofact(plugin_version)
    return ('<header class="brand-header" data-nofact="">' + logo_html() +
            '<h1 class="brand-header-title">' + title_text(report_name) + '</h1>' +
            '<p class="brand-header-orgs">' + org_line + '</p>' +
            '<p class="brand-header-run">' + run_line + '</p>' +
            '<p class="brand-header-line">' + escape(brand['masthead_line']) + '</p>' +
            '<p class="brand-header-credit">' + ELEMENTS_CREDIT + '</p></header>')


class _TabError(ValueError):
    pass


def shell_html(report_name, orgs, space, tabs, run_date=None, plugin_version=None,
               data_as_of=None):
    """Return a self-contained document with (ID, label) tabs and empty panels.

    Fill each content marker with report markup. Wrap every table in a div
    with class brand-table-scroll to contain horizontal scrolling locally.
    """
    tabs = list(tabs)
    seen = set()
    if not tabs:
        raise _TabError('at least one tab is required')
    for tab_id, label in tabs:
        if not re.fullmatch(r'[A-Za-z0-9_-]+', tab_id) or tab_id in seen or not label.strip():
            raise _TabError('tabs require unique IDs using letters, digits, _ or - and nonempty labels')
        seen.add(tab_id)
    buttons = []
    panels = []
    for index, (tab_id, label) in enumerate(tabs):
        selected = index == 0
        buttons.append(
            '<button class="brand-tab" type="button" role="tab" id="button-{id}" '
            'aria-controls="tab-{id}" aria-selected="{selected}" tabindex="{focus}" '
            'data-nofact="">{label}</button>'.format(
                id=escape(tab_id, quote=True), selected='true' if selected else 'false',
                focus='0' if selected else '-1', label=escape(label)))
        panels.append(
            '<section class="brand-panel" role="tabpanel" id="tab-{id}" '
            'aria-labelledby="button-{id}" tabindex="0"{hidden}>'
            '<!-- content:{marker} --></section>'.format(
                id=escape(tab_id, quote=True), marker=tab_id,
                hidden='' if selected else ' hidden'))
    return ('<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            '<title>' + title_text(report_name) + '</title>\n' + style_html() +
            '\n</head>\n<body>\n<div class="brand-container">' +
            header_html(report_name, orgs, space, run_date, plugin_version, data_as_of) +
            '</div>\n<nav class="brand-tabs" role="tablist" aria-label="Report sections">' +
            '\n'.join(buttons) + '</nav>\n<main class="brand-container">' +
            '\n'.join(panels) + '</main>\n' + tabs_js() + '\n</body>\n</html>')


def tabs_js():
    """Return an inline script implementing automatic-selection ARIA tabs."""
    return r"""<script>
(() => {
  document.querySelectorAll('.brand-tabs[role="tablist"]').forEach(list => {
    const tabs = Array.from(list.querySelectorAll('.brand-tab[role="tab"]'))
      .filter(tab => tab.closest('[role="tablist"]') === list);
    if (!tabs.length) return;
    const select = selected => {
      tabs.forEach(tab => {
        const active = tab === selected;
        tab.setAttribute('aria-selected', String(active));
        tab.tabIndex = active ? 0 : -1;
        const panel = document.getElementById(tab.getAttribute('aria-controls'));
        if (panel) panel.hidden = !active;
      });
    };
    select(tabs.find(tab => tab.getAttribute('aria-selected') === 'true') || tabs[0]);
    tabs.forEach((tab, index) => {
      tab.addEventListener('focus', () => select(tab));
      tab.addEventListener('click', () => { select(tab); tab.focus(); });
      tab.addEventListener('keydown', event => {
        let next;
        switch (event.key) {
          case 'ArrowLeft': next = (index + tabs.length - 1) % tabs.length; break;
          case 'ArrowRight': next = (index + 1) % tabs.length; break;
          case 'Home': next = 0; break;
          case 'End': next = tabs.length - 1; break;
          default: return;
        }
        event.preventDefault();
        tabs[next].focus();
      });
    });
  });
})();
</script>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='output', required=True)
    for name in ('css', 'logo', 'tabs-js'):
        commands.add_parser(name)
    report_commands = {}
    for name, help_text in (('header', 'Print the branded report masthead'),
                            ('shell', 'Print a complete branded report document')):
        command = commands.add_parser(name, help=help_text)
        report_commands[name] = command
        command.add_argument('--report-name', required=True)
        command.add_argument('--org', action='append', required=True, metavar='NAME[:sandbox]')
        command.add_argument('--space', required=True)
        command.add_argument('--run-date', type=date.fromisoformat, metavar='YYYY-MM-DD')
        command.add_argument('--plugin-version')
        command.add_argument('--plugin-manifest', type=Path, metavar='PATH',
                             help='Read the version from an existing manifest; omit it if absent')
        command.add_argument('--data-as-of', metavar='YYYY-MM-DD[:YYYY-MM-DD]')
    report_commands['shell'].add_argument('--tab', action='append', required=True,
                                         metavar='ID:LABEL')
    args = parser.parse_args()
    command = commands.choices[args.output]
    if args.output in report_commands:
        orgs = [{'name': value[:-8] if value.endswith(':sandbox') else value,
                 'sandbox': value.endswith(':sandbox')} for value in args.org]
        data_as_of = None
        if args.data_as_of is not None:
            parts = args.data_as_of.split(':')
            if len(parts) not in (1, 2):
                command.error('--data-as-of expects YYYY-MM-DD[:YYYY-MM-DD]')
            try:
                dates = tuple(date.fromisoformat(part) for part in parts)
            except ValueError:
                command.error('--data-as-of expects YYYY-MM-DD[:YYYY-MM-DD]')
            data_as_of = dates[0] if len(dates) == 1 else dates
        version = args.plugin_version
        if version is None and args.plugin_manifest is not None:
            try:
                if not S_ISREG(args.plugin_manifest.stat().st_mode):
                    raise ValueError('expected a regular file')
                manifest = json.loads(args.plugin_manifest.read_text(encoding='utf-8'))
                version = manifest.get('version') if isinstance(manifest, dict) else None
                if not isinstance(version, str) or not version.strip():
                    raise ValueError('expected a nonempty version string')
            except FileNotFoundError:
                pass
            except (OSError, ValueError) as error:
                command.error('--plugin-manifest {}: {}'.format(args.plugin_manifest, error))
        kwargs = dict(run_date=args.run_date, plugin_version=version, data_as_of=data_as_of)
    try:
        if args.output == 'shell':
            tabs = [tuple(value.split(':', 1)) for value in args.tab]
            if any(len(tab) != 2 for tab in tabs):
                raise _TabError('each tab needs an ID and label separated by a colon')
            output = shell_html(args.report_name, orgs, args.space, tabs, **kwargs)
        elif args.output == 'header':
            output = header_html(args.report_name, orgs, args.space, **kwargs)
        else:
            output = {'css': css, 'logo': logo_html, 'tabs-js': tabs_js}[args.output]()
    except _TabError as error:
        command.error('--tab expects ID:LABEL: {}'.format(error))
    except ValueError as error:
        command.error(str(error))
    print(output)


if __name__ == '__main__':
    main()
