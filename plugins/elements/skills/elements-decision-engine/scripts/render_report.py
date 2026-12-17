#!/usr/bin/env python3
"""Inject shared branding into a filled report, using Python 3.8+ standard library.

Usage: render_report.py CONTENT.html --context HEADER.json --output REPORT.html
HEADER.json contains space (string), orgs (nonempty list of name and sandbox
boolean), and optional data_as_of (ISO date string or two-date list). Keep the
filled content file for stage updates and render to a separate output file.
Every emitted table has a div.brand-table-scroll parent; existing wrappers are preserved.
"""
import argparse
from datetime import date
import importlib.util
import json
import re
from html.parser import HTMLParser
from html import escape
from pathlib import Path
import sys

from check_report import ReportParser, panel_text


def stage_tabs(page):
    """Enable populated stages and apply the shared script's selection contract."""
    parsed = ReportParser()
    parsed.feed(page)
    populated = {node['attrs'].get('data-tab') for node in parsed.elements
                 if 'brand-panel' in (node['attrs'].get('class') or '').split()
                 and panel_text(node).strip()}
    tabs = [node['attrs'] for node in parsed.elements if node['attrs'].get('role') == 'tab']
    available = [tab for tab in tabs if 'disabled' not in tab or tab.get('data-tab') in populated]
    selected = next((tab['data-tab'] for tab in available if tab.get('aria-selected') == 'true'),
                    available[0]['data-tab'] if available else None)

    def button(match):
        opening, label = match.groups()
        node = ReportParser()
        node.feed(opening + '</button>')
        attrs = node.elements[0]['attrs']
        if attrs.get('role') != 'tab':
            return match.group()
        name = attrs['data-tab']
        if 'disabled' in attrs and name not in populated:
            # Retain the panel's accessible label without adding a keyboard target.
            return '<span id="{}" hidden>{}</span>'.format(escape(attrs['id'], quote=True), label)
        opening = re.sub(r'\sdisabled(?:="[^"]*")?', '', opening)
        opening = re.sub(r'aria-selected="[^"]*"',
                         'aria-selected="{}"'.format(str(name == selected).lower()), opening)
        opening = re.sub(r'tabindex="[^"]*"',
                         'tabindex="{}"'.format('0' if name == selected else '-1'), opening)
        return opening + label + '</button>'

    page = re.sub(r'(<button\b[^>]*>)(.*?)</button>', button, page, flags=re.DOTALL)

    def panel(match):
        opening = match.group()
        node = ReportParser()
        node.feed(opening + '</section>')
        attrs = node.elements[0]['attrs']
        if 'brand-panel' not in (attrs.get('class') or '').split():
            return opening
        opening = re.sub(r'\shidden(?:="[^"]*")?', '', opening)
        return opening[:-1] + (' hidden>' if attrs.get('data-tab') != selected else '>')

    return re.sub(r'<section\b[^>]*>', panel, page)


def wrap_tables(page):
    """Add scroll parents without rewriting content or duplicating existing wrappers."""
    class Tables(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=False)
            self.parents = []
            self.tables = []
            self.insertions = []
            self.lines = [0]
            for line in page.splitlines(keepends=True):
                self.lines.append(self.lines[-1] + len(line))

        def source_offset(self):
            line, column = self.getpos()
            return self.lines[line - 1] + column

        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            if tag == 'table':
                wrapped = bool(self.parents and self.parents[-1][0] == 'div'
                               and 'brand-table-scroll' in self.parents[-1][1].get('class', '').split())
                self.tables.append(not wrapped)
                if not wrapped:
                    self.insertions.append((self.source_offset(), '<div class="brand-table-scroll">'))
            if tag not in ('area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input',
                           'link', 'meta', 'param', 'source', 'track', 'wbr'):
                self.parents.append((tag, attrs))

        def handle_endtag(self, tag):
            if tag == 'table' and self.tables and self.tables.pop():
                end = page.index('>', self.source_offset()) + 1
                self.insertions.append((end, '</div>'))
            for index in range(len(self.parents) - 1, -1, -1):
                if self.parents[index][0] == tag:
                    del self.parents[index:]
                    break

    parsed = Tables()
    parsed.feed(page)
    for offset, markup in reversed(parsed.insertions):
        page = page[:offset] + markup + page[offset:]
    return page


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('content', type=Path)
    parser.add_argument('--context', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.content.resolve() == args.output.resolve():
            raise ValueError('content and output paths must differ; retain the source for updates')
        skill = Path(__file__).resolve().parents[1]
        spec = importlib.util.spec_from_file_location('report_brand', skill / 'assets/brand/brand_css.py')
        brand = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(brand)
        context = json.loads(args.context.read_text(encoding='utf-8'))
        if not isinstance(context['space'], str) or not context['space'].strip():
            raise ValueError('space must be a nonempty string')
        orgs = context['orgs']
        if not isinstance(orgs, list) or not orgs or any(
                not isinstance(org, dict) or not isinstance(org.get('name'), str)
                or not org['name'].strip() or not isinstance(org.get('sandbox'), bool) for org in orgs):
            raise ValueError('orgs must contain names and sandbox booleans')
        data_as_of = context.get('data_as_of')
        if isinstance(data_as_of, list):
            if len(data_as_of) != 2:
                raise ValueError('data_as_of range requires two dates')
            data_as_of = tuple(sorted(date.fromisoformat(value) for value in data_as_of))
        elif data_as_of is not None:
            data_as_of = date.fromisoformat(data_as_of)
        manifest = skill.parents[1] / '.claude-plugin/plugin.json'
        version = json.loads(manifest.read_text(encoding='utf-8'))['version'] if manifest.exists() else None
        page = stage_tabs(args.content.read_text(encoding='utf-8'))
        pieces = {
            'TITLE': '<title>' + brand.title_text('Decision Engine Report') + '</title>',
            'CSS': '<style>\n' + brand.css() + '\n</style>',
            'HEADER': brand.header_html('Decision Engine Report', orgs, context['space'],
                                        plugin_version=version, data_as_of=data_as_of),
            'TABS_JS': brand.tabs_js(),
        }
        for name, value in pieces.items():
            marker = '<!-- BRAND_{} -->'.format(name)
            if page.count(marker) != 1:
                raise ValueError('retain exactly one ' + marker + ' in the content file')
            page = page.replace(marker, value)
        page = wrap_tables(page)
        args.output.write_text(page, encoding='utf-8')
    except (OSError, ValueError, KeyError, TypeError) as error:
        print('INPUT: {}; correct the content or context and retry.'.format(error), file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
