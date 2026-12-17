#!/usr/bin/env python3
"""Fill a local HyperText Markup Language (HTML) report and its replay digest.

Usage: python3 fill_report.py templates/report.html values.json output_directory
Values use JavaScript Object Notation (JSON); DIGEST holds the complete Markdown replay text.
Exit 0: open the populated report. Exit 2: fix named inputs and rerun until it passes.
Every emitted table has a div.brand-table-scroll parent; existing wrappers are preserved.
The generatedAt header uses the system clock in Coordinated Universal Time (UTC).
"""
import argparse
import importlib.util
from datetime import date, datetime, timezone
from html.parser import HTMLParser
from html import escape
import math
from pathlib import Path
import json
import re
import sys

PLACEHOLDER = re.compile(r"\{\{([A-Z][A-Z0-9_]*)\}\}")  # Template keys use uppercase names.


class ActionParser(argparse.ArgumentParser):
    def error(self, message):
        super().error(f"{message}; run {self.prog} --help, fix arguments and rerun")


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
    parser = ActionParser(description=__doc__)
    parser.add_argument("template", type=Path)
    parser.add_argument("values", type=Path)
    parser.add_argument("output_directory", type=Path)
    args = parser.parse_args()
    template = re.sub(r"(<!doctype html>\s*)<!--.*?-->\s*", r"\1",
                      args.template.read_text(), count=1, flags=re.S | re.I)
    values = json.loads(args.values.read_text())
    if not isinstance(values, dict):
        raise ValueError("values.json must contain an object")
    brand_values = {}
    if "{{BRAND_HEADER_HTML}}" in template:
        context = values.get("REPORT_CONTEXT", {})
        if not isinstance(context, dict):
            raise ValueError("REPORT_CONTEXT must contain an object from saved replies")
        orgs = context.get("orgs")
        if (not isinstance(context.get("space"), str) or not context["space"].strip()
                or not isinstance(orgs, list) or not orgs
                or any(not isinstance(org, dict) or not isinstance(org.get("name"), str)
                       or not org["name"].strip() or not isinstance(org.get("sandbox"), bool)
                       for org in orgs)):
            raise ValueError("REPORT_CONTEXT needs space and orgs with name and boolean sandbox from saved replies")
        skill_dir = Path(__file__).resolve().parents[1]
        spec = importlib.util.spec_from_file_location("report_brand", skill_dir / "assets/brand/brand_css.py")
        brand = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(brand)
        manifest = skill_dir.parents[1] / ".claude-plugin/plugin.json"
        version = json.loads(manifest.read_text()).get("version") if manifest.exists() else None
        sync_dates = context.get("data_as_of", [])
        if not isinstance(sync_dates, list) or any(not isinstance(value, str) for value in sync_dates):
            raise ValueError("REPORT_CONTEXT data_as_of must be a list of returned date strings")
        try:
            dates = [date.fromisoformat(value.split("T", 1)[0]) for value in sync_dates]
        except ValueError:
            raise ValueError("REPORT_CONTEXT data_as_of needs returned ISO dates or timestamps")
        data_as_of = (min(dates), max(dates)) if dates else None
        brand_values = {
            "BRAND_CSS_HTML": brand.css(),
            "BRAND_TITLE_HTML": brand.title_text("Agent Opportunities"),
            "BRAND_HEADER_HTML": brand.header_html("Agent Opportunities", orgs, context["space"],
                                                  plugin_version=version, data_as_of=data_as_of),
            "BRAND_TABS_HTML": brand.tabs_js(),
        }
    keys = set(PLACEHOLDER.findall(template)) - brand_values.keys()
    errors = [f"Missing {key}" for key in sorted((keys | {"DIGEST"}) - values.keys())]
    errors += [f"Unknown {key}" for key in sorted(values.keys() - keys - ({"DIGEST", "REPORT_CONTEXT"} if brand_values else {"DIGEST"}))]
    for key, value in values.items():
        if key == "REPORT_CONTEXT" and brand_values:
            continue
        optional_name = re.fullmatch(r"F[123]_NAME", key)
        if (isinstance(value, bool) or not isinstance(value, (str, int, float))
                or isinstance(value, float) and not math.isfinite(value)
                or not str(value).strip() and not optional_name):
            errors.append(f"Invalid or empty {key}: supply text or a number")
    render_values = dict(values, **brand_values)
    rendered = PLACEHOLDER.sub(lambda match: (str(render_values.get(match[1], match[0]))
                              if match[1].endswith("_HTML") else
                              escape(str(render_values.get(match[1], match[0])))), template)
    errors += [f"Leftover {token}" for token in sorted(set(re.findall(r"\{\{.*?\}\}",
               rendered + str(values.get("DIGEST", "")), flags=re.S)))]
    if errors:
        raise ValueError("; ".join(errors))
    rendered = re.sub(r'<button\b[^>]*data-tab="f[123]"[^>]*>',
                      lambda match: (re.sub(r"\s+disabled\b", "", match[0])
                                     if values.get(re.search(r'data-tab="(f[123])"',
                                                   match[0])[1].upper() + "_NAME") else match[0]), rendered)
    # Disabled finalist slots stay outside the shared tab controller's keyboard sequence.
    rendered = re.sub(r'<button\b[^>]*\sdisabled\b[^>]*>',
                      lambda match: match[0].replace('class="brand-tab"', '')
                      .replace('role="tab"', '')[:-1] + ' hidden>', rendered)
    rendered = wrap_tables(rendered)
    args.output_directory.mkdir(parents=True, exist_ok=True)
    (args.output_directory / "agent-opportunities.html").write_text(rendered, encoding="utf-8")
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    (args.output_directory / "agent-opportunities.md").write_text(
        f"generatedAt: {stamp}\n\n{values['DIGEST']}\n", encoding="utf-8")
    print(f"PASS: Open {args.output_directory / 'agent-opportunities.html'} and present the digest.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"FAIL: {exc}; fix the inputs and rerun fill_report.py until it passes.", file=sys.stderr)
        sys.exit(2)
