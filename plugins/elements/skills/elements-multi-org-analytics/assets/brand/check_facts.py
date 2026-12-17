#!/usr/bin/env python3
"""Check report markup, branding and figures against saved tool replies.

Usage: python3 check_facts.py PAGE.html [--tab ID ...] [--tab-if ID=DIR ...]
                                       [--markup-only].
Use --markup-only for briefs that check their figures without data-fact markup.

The checker identifies panels by class brand-panel, role tabpanel, or an
aria-controls reference from a tab button. Panels require visible content.
Replace each shell content marker with panel content.

Brand checks cover Cascading Style Sheets (CSS) and colour-bearing inline
Scalable Vector Graphics (SVG) attributes. The first data-brand="css" style
element is exempt from colour and font checks if its contents match css()
from the local kit. The generated raster logo uses ordinary image handling.
The checker skips CSS comments, checks named colours in colour-bearing
properties, and checks hex and colour functions in all CSS properties.
In color-mix(), percentage expressions and nested mixes are allowed when the
leaf colours use var(). The font shorthand family uses var(--font-heading)
or var(--font-body), or the shorthand uses inherit, initial or unset.

References use file#path, with dot-separated keys, [0] array indices and
[field=value] selectors. Multiple refs for sum/pct are separated by whitespace.
After splitting refs and path syntax, each key segment and selector value is
URL-decoded once using UTF-8 percent escapes: byType.Apex%20Trigger,
[sfType=Workflow%20Rule], and %25 for a literal percent sign. Malformed percent
escapes fail validation. Selector values cannot contain [ or ] in raw syntax;
encode these as %5B and %5D when they belong to a value.
An empty path (file.json#) means the document root. Use it for a root-array
count, a filtered count, or distinct; file.json#[0].x reads x in its first item.

Use data-fact-where with data-fact-op="count" or "distinct" and a data-fact
containing one file#path ref that resolves to an array. It filters elements
matching all field=value conditions joined by & (write &amp; in HTML attributes).
Split each condition at the first =; trim whitespace around field and value.
Fields are dot-separated key paths inside each element and cannot contain
[ or ]. Missing fields do not match. Strings compare as-is, booleans as
true/false, null as null, and integers and decimals as JavaScript Object
Notation (JSON) text as written in the saved file. Decimal arithmetic
preserves numeric precision. Path selectors use the same comparison.
For count, the displayed number
must equal the matching count; zero matches is a valid count of 0.
Conditions without = or with empty fields are failures.

Use data-fact-op="distinct" with one array ref and data-fact-field="type.name"
(a nonempty dot-separated key path inside each element, without [ or ]).
The displayed number is the number of distinct field values after optional
data-fact-where filtering; missing fields are ignored, while null is a value.
For example, names Apex, Flow, Apex give a distinct count of 2.

"""
import argparse
from decimal import Decimal, InvalidOperation, localcontext
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.parse import unquote

from brand_css import css


CSS_COLOUR_NAMES = frozenset("""
    aliceblue antiquewhite aqua aquamarine azure beige bisque black blanchedalmond
    blue blueviolet brown burlywood cadetblue chartreuse chocolate coral cornflowerblue
    cornsilk crimson cyan darkblue darkcyan darkgoldenrod darkgray darkgreen darkgrey
    darkkhaki darkmagenta darkolivegreen darkorange darkorchid darkred darksalmon
    darkseagreen darkslateblue darkslategray darkslategrey darkturquoise darkviolet
    deeppink deepskyblue dimgray dimgrey dodgerblue firebrick floralwhite forestgreen
    fuchsia gainsboro ghostwhite gold goldenrod gray green greenyellow grey honeydew
    hotpink indianred indigo ivory khaki lavender lavenderblush lawngreen lemonchiffon
    lightblue lightcoral lightcyan lightgoldenrodyellow lightgray lightgreen lightgrey
    lightpink lightsalmon lightseagreen lightskyblue lightslategray lightslategrey
    lightsteelblue lightyellow lime limegreen linen magenta maroon mediumaquamarine
    mediumblue mediumorchid mediumpurple mediumseagreen mediumslateblue mediumspringgreen
    mediumturquoise mediumvioletred midnightblue mintcream mistyrose moccasin
    navajowhite navy oldlace olive olivedrab orange orangered orchid palegoldenrod
    palegreen paleturquoise palevioletred papayawhip peachpuff peru pink plum powderblue
    purple rebeccapurple red rosybrown royalblue saddlebrown salmon sandybrown seagreen
    seashell sienna silver skyblue slateblue slategray slategrey snow springgreen
    steelblue tan teal thistle tomato turquoise violet wheat white whitesmoke yellow
    yellowgreen accentcolor accentcolortext activetext buttonborder buttonface
    buttontext canvas canvastext field fieldtext graytext highlight highlighttext
    linktext mark marktext selecteditem selecteditemtext visitedtext
""".split())
CSS_COLOUR_FUNCTIONS = set("rgb rgba hsl hsla hwb lab lch oklab oklch color device-cmyk".split())
COLOUR_PROPERTIES = {
    "color", "background", "background-color", "outline", "outline-color",
    "fill", "stroke", "stop-color", "flood-color", "lighting-color", "solid-color",
    "viewport-fill", "box-shadow", "text-shadow", "text-decoration",
    "text-decoration-color", "caret-color", "accent-color", "column-rule",
    "column-rule-color", "filter",
} | {
    "border" + side + suffix
    for side in ("", "-top", "-right", "-bottom", "-left", "-block", "-inline",
                 "-block-start", "-block-end", "-inline-start", "-inline-end")
    for suffix in ("", "-color")
}
SVG_STYLE_ATTRS = COLOUR_PROPERTIES | {"font", "font-family"}
CSS_ESCAPE = r"\\(?:[0-9a-fA-F]{1,6}[\t\r\n\f ]?|[^\r\n\f])"
CSS_IDENT = r"(?:[\w-]|" + CSS_ESCAPE + r")+"
CSS_STRING = r'"(?:\\[\s\S]|[^"\\])*"' r"|'(?:\\[\s\S]|[^'\\])*'"
CSS_NON_CODE = re.compile(
    r"/\*.*?(?:\*/|\Z)|url\(\s*(?:" + CSS_STRING + r"|[^)]*)\s*\)|" + CSS_STRING,
    re.I | re.S)
CSS_DECLARATION = re.compile(
    r"(?:^|[{};])\s*(" + CSS_IDENT + r")\s*:\s*([^{};]*)(?=[};]|\Z)")
CSS_VALUE_TOKEN = re.compile(r"#" + CSS_IDENT + "|" + CSS_IDENT + r"\(?")
CSS_VAR = re.compile(
    r"(?<![\w-])var\(\s*--[\w-]+\s*"
    r"(?:,\s*(?:\x00|currentcolor|transparent|inherit|initial|unset|none)\s*)?\)", re.I)
CSS_FONT_VAR = re.compile(r"(?<![\w-])(?i:var)\(\s*--font-(?:heading|body)\s*(?:,\s*\x00\s*)?\)")
CSS_MIX = re.compile(r"(?<![\w-])color-mix\(", re.I)
CSS_IDENTIFIER_COLOUR_PROPERTIES = (
    "grid-area", "grid-template-areas", "grid-row", "grid-column", "animation",
    "transition", "counter-", "font",
)
CSS_IDENTIFIER_COLOUR_EXACT = {
    "content", "quotes", "list-style-type", "will-change", "container-name",
    "view-transition-name", "anchor-name", "position-anchor",
}
CSS_MIX_SPACE = re.compile(r"in [\w-]+(?: (?:shorter|longer|increasing|decreasing) hue)?", re.I)
CSS_NUMBER = r"[+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:e[+-]?\d+)?"
CSS_FUNCTION = r"[\w-]+\(.*\)"
CSS_PERCENT = re.compile(CSS_NUMBER + r"%|\x00|" + CSS_FUNCTION, re.I | re.S)
CSS_FONT_METRIC = re.compile(CSS_NUMBER + r"(?:[a-z]+|%)?|\x00|" + CSS_FUNCTION, re.I | re.S)
CSS_FONT_SIZE_KEYWORDS = frozenset("""
    xx-small x-small small medium large x-large xx-large xxx-large smaller larger math
""".split())
CSS_FONT_MODIFIERS = frozenset("""
    normal italic oblique small-caps bold bolder lighter ultra-condensed extra-condensed
    condensed semi-condensed semi-expanded expanded extra-expanded ultra-expanded
""".split())


def css_unescape(value):
    def replace(match):
        escape = match.group()[1:]
        if re.fullmatch(r"[0-9a-fA-F]{1,6}\s?", escape):
            code = int(escape.strip(), 16)
            return chr(code) if 0 < code <= 0x10ffff else "\ufffd"
        return escape
    return re.sub(CSS_ESCAPE, replace, value)


def css_code(text):
    # Preserve quoted font names as a placeholder and ignore URL contents.
    return CSS_NON_CODE.sub(lambda m: " " if m[0].startswith("/*") else '""', text)


def strip_css_comments(text):
    return CSS_NON_CODE.sub(lambda match: " " if match[0].startswith("/*") else match[0], text)


def css_value_arguments(value, in_function=False):
    """Split arguments into components, keeping nested functions together."""
    arguments = [[]]
    depth = start = 0
    for match in re.finditer(r"[(),/]|\s+", value):
        token = match[0]
        if token == "(":
            depth += 1
        elif token == ")" and depth:
            depth -= 1
        elif not depth:
            if start < match.start():
                arguments[-1].append(value[start:match.start()])
            if token == ")":
                return arguments if in_function else None
            if token == ",":
                arguments.append([])
            if token == "/":
                arguments[-1].append(token)
            start = match.end()
    if in_function or depth:
        return None
    if start < len(value):
        arguments[-1].append(value[start:])
    return arguments


def mix_operand_uses_variables(parts):
    def is_colour(part):
        return part == "\x00" or CSS_MIX.match(part)

    def is_percentage(part):
        return CSS_PERCENT.fullmatch(part) and not CSS_MIX.match(part)

    if len(parts) == 1:
        return is_colour(parts[0])
    if len(parts) == 2:
        first, second = parts
        return ((is_colour(first) and is_percentage(second)) or
                (is_percentage(first) and is_colour(second)))
    return False


def font_shorthand_uses_brand_family(value):
    value = re.sub(r"\s*!\s*important\s*$", "", value, flags=re.I)
    if value.lower() in {"inherit", "initial", "unset"}:
        return True
    while CSS_FONT_VAR.search(value):
        value = CSS_FONT_VAR.sub("\x00", value)
    arguments = css_value_arguments(value)
    if not arguments or not arguments[0] or arguments[0][-1] != "\x00":
        return False
    if any(family != ["\x00"] for family in arguments[1:]):
        return False

    sizing = arguments[0][:-1]
    if not sizing:
        return True
    if len(sizing) >= 3 and sizing[-2] == "/":
        line_height = sizing[-1].lower()
        if line_height != "normal" and not CSS_FONT_METRIC.fullmatch(line_height):
            return False
        sizing = sizing[:-2]
    size = sizing[-1].lower()
    return ((size in CSS_FONT_SIZE_KEYWORDS or CSS_FONT_METRIC.fullmatch(size)) and
            all(part.lower() in CSS_FONT_MODIFIERS or CSS_FONT_METRIC.fullmatch(part)
                for part in sizing[:-1]))


def style_violations(property_name, value):
    property_name = css_unescape(property_name).lower()
    identifiers_only = (property_name in CSS_IDENTIFIER_COLOUR_EXACT or
                        property_name.startswith(CSS_IDENTIFIER_COLOUR_PROPERTIES))
    normalized = css_unescape(value).strip()
    if property_name == "font" and not font_shorthand_uses_brand_family(normalized):
        yield "font shorthand must use brand variables for the font family"
    while CSS_VAR.search(normalized):
        normalized = CSS_VAR.sub("\x00", normalized)
    if property_name == "font-family":
        if not re.fullmatch(r"(?:\x00(?:\s*,\s*\x00)*|inherit|initial|unset)\s*(?:!\s*important)?",
                            normalized, re.I):
            yield "font-family must use brand variables"
    for mix in CSS_MIX.finditer(normalized):
        arguments = css_value_arguments(normalized[mix.end():], in_function=True)
        if (arguments is None or len(arguments) != 3 or
                not CSS_MIX_SPACE.fullmatch(" ".join(arguments[0])) or
                not all(mix_operand_uses_variables(parts) for parts in arguments[1:])):
            yield "color-mix must use brand variables for both colours"
    for match in CSS_VALUE_TOKEN.finditer(value):
        token = css_unescape(match[0])
        lowered = token.lower()
        if (((not identifiers_only) and lowered in CSS_COLOUR_NAMES) or
                (lowered.endswith("(") and lowered[:-1] in CSS_COLOUR_FUNCTIONS) or
                re.fullmatch(r"#(?:[0-9a-f]{3}|[0-9a-f]{4}|[0-9a-f]{6}|[0-9a-f]{8})", lowered)):
            yield "colour literal " + token


def distinct_key(value):
    if value is None:
        return ("null",)
    if isinstance(value, bool):
        return ("boolean", value)
    if isinstance(value, (int, Decimal)):
        return ("number", Decimal(value))
    if isinstance(value, str):
        return ("string", value)
    if isinstance(value, (dict, list)):
        def canonical(item):
            if item is None:
                return "null"
            if isinstance(item, bool):
                return "true" if item else "false"
            if isinstance(item, (int, Decimal)):
                return str(Decimal(item))
            if isinstance(item, str):
                return json.dumps(item, ensure_ascii=False)
            if isinstance(item, list):
                return "[{}]".format(",".join(canonical(part) for part in item))
            if isinstance(item, dict):
                pairs = sorted(item.items())
                return "{{{}}}".format(",".join(
                    "{}:{}".format(json.dumps(key, ensure_ascii=False), canonical(part))
                    for key, part in pairs))
            raise TypeError("unsupported JSON value")
        return ("container", canonical(value))
    raise TypeError("unsupported JSON value")


class ReportParser(HTMLParser):
    """Collect full descendant text and source lines for fact elements."""

    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link",
            "meta", "param", "source", "track", "wbr"}

    BLOCK = {"body", "div", "p", "li", "ul", "ol", "table", "tr", "td", "th",
             "tbody", "thead", "tfoot", "section", "header", "footer", "br",
             "h1", "h2", "h3", "h4", "h5", "h6"}
    PANEL_MEDIA = {"svg", "img", "table"}
    NON_RENDERED = {"script", "style", "title", "template"}

    def __init__(self, markup_only=False):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.elements = []
        self.failures = []
        self.visible = ""
        self.markup_only = markup_only
        self.seen_kit_style_marker = False

    def handle_starttag(self, tag, attrs):
        if tag in ("td", "th"):
            self.close_implicit({"td", "th"}, {"tr", "table"})
        elif tag == "tr":
            self.close_implicit({"tr"}, {"table", "tbody", "thead", "tfoot"})
        elif tag == "li":
            self.close_implicit({"li"}, {"ul", "ol"})
        if tag in self.BLOCK - {"br"}:
            self.close_implicit({"p"}, {"td", "th", "table"})
        if tag in self.BLOCK:
            self.visible += "\n"
        element = {"start": len(self.visible), "tag": tag, "attrs": dict(attrs), "line": self.getpos()[0], "text": ""}
        parent = self.stack[-1] if self.stack else None
        in_svg = tag == "svg" or bool(parent and parent["in_svg"])
        attributes = element["attrs"]
        in_logo = bool(parent and parent.get("in_logo")) or (
            tag != "img" and ("brand-logo" in (attributes.get("class") or "").split()
                               or attributes.get("data-brand") == "logo"))
        element["in_logo"] = in_logo
        if in_logo and (tag in {"picture", "source"} or "srcset" in attributes):
            self.failures.append(
                "line {}: logo wrapper must not use picture, source or srcset".format(
                    element["line"]))
        if tag == "img" and parent and parent.get("in_logo"):
            src = attributes.get("src", "")
            if not re.match(r"^data:image/(?:png|jpeg);base64,", src, re.I):
                self.failures.append(
                    "line {}: logo image must use an embedded PNG or JPEG src and no srcset".format(
                        element["line"]))
        if tag == "style" and attributes.get("data-brand") == "css":
            element["kit_style_candidate"] = not self.seen_kit_style_marker
            self.seen_kit_style_marker = True
        panel = attributes.get("role") == "tabpanel" or "brand-panel" in (
            attributes.get("class") or "").split()
        if tag in self.PANEL_MEDIA and "hidden" not in attributes:
            self.mark_panel_content()
        element.update(in_svg=in_svg, panel=panel, panel_content=False)
        self.elements.append(element)
        for key, value in attrs:
            if value and key in ("src", "href", "xlink:href") and re.match(r"(?:https?:|//)", value.strip(), re.I):
                self.failures.append("line {}: {} displayed {!r}: external resource".format(
                    element["line"], key, value))
        if element["attrs"].get("style"):
            self.check_style(element["attrs"]["style"], element["line"])
        if in_svg:
            for key, value in attrs:
                if value and key in SVG_STYLE_ATTRS:
                    self.check_style_value(key, css_code(value), element["line"])
        if tag not in self.VOID:
            self.stack.append(element)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if self.stack and self.stack[-1]["tag"] == tag:
            self.close_from(len(self.stack) - 1)

    def close_implicit(self, tags, boundaries):
        for index in range(len(self.stack) - 1, -1, -1):
            tag = self.stack[index]["tag"]
            if tag in tags:
                self.close_from(index)
                break
            if tag in boundaries:
                break

    def close_from(self, index):
        for element in self.stack[index:]:
            element["end"] = len(self.visible)
        del self.stack[index:]

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index]["tag"] == tag:
                self.close_from(index)
                break
        if tag in self.BLOCK:
            self.visible += "\n"

    def check_style(self, text, line, kit=False):
        code = strip_css_comments(text)
        if re.search(r"@import|url\(\s*['\"]?\s*(?:http|//)", code, re.I):
            self.failures.append("line {}: style displayed {!r}: external resource".format(line, text))
        if not kit:
            for declaration in CSS_DECLARATION.finditer(css_code(code)):
                self.check_style_value(*declaration.groups(), line)

    def check_style_value(self, property_name, value, line):
        for violation in style_violations(property_name, value):
            self.failures.append("line {}: {}: {}".format(line, property_name, violation))

    def mark_panel_content(self):
        for element in reversed(self.stack):
            if element["panel"] or element["attrs"].get("id"):
                # An inactive tab's panel is hidden until its tab is selected.
                element["panel_content"] = True
            if "hidden" in element["attrs"] or element["tag"] in self.NON_RENDERED:
                break

    def handle_comment(self, data):
        if re.fullmatch(r"\s*content:\s*[\w-]+\s*", data):
            for element in self.stack:
                if element["panel"] or element["attrs"].get("id"):
                    element.setdefault("placeholder_lines", []).append(self.getpos()[0])

    def handle_data(self, data):
        if self.stack and self.stack[-1]["tag"] == "style":
            style = self.stack[-1]
            self.check_style(data, self.getpos()[0],
                             style.get("kit_style_candidate") and data == css())
        if any(e["tag"] in ("script", "style", "title") for e in self.stack):
            return
        if data.strip():
            self.mark_panel_content()
        sensitive = any(e["tag"] == "body" for e in self.stack)
        marked = any(any(key in e["attrs"] for key in
                         ("data-fact", "data-fact-unknown", "data-nofact")) for e in self.stack)
        if not self.markup_only and sensitive and not marked and re.search(r"\d", data):
            self.failures.append("line {}: coverage displayed {!r}: unmarked digit".format(
                self.getpos()[0] + data[:re.search(r"\d", data).start()].count("\n"), data.strip()))
        self.visible += data
        for element in self.stack:
            element["text"] += data


def validate_brackets(ref):
    depth = 0
    for char in ref:
        if char == "[":
            depth += 1
        elif char == "]":
            depth -= 1
        if depth not in (0, 1):
            raise ValueError("selector values cannot contain [ or ]")
    if depth:
        raise ValueError("selector values cannot contain [ or ]")


def decode_segment(text):
    if re.search(r"%(?![0-9A-Fa-f]{2})", text):
        raise ValueError("invalid percent escape")
    try:
        return unquote(text, errors="strict")
    except UnicodeError as error:
        raise ValueError("invalid percent escape: expected UTF-8") from error


class JSONNumber(Decimal):
    """Keep source spelling for matching and Decimal precision for arithmetic."""

    def __new__(cls, text):
        value = super().__new__(cls, "0" if text == "-0" else text)
        value.json_text = text
        return value


def comparison_text(value):
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "null"
    if isinstance(value, JSONNumber):
        return value.json_text
    return str(value)


def resolve(root, ref):
    filename, separator, path = ref.partition("#")
    if not filename or not separator:
        raise ValueError("expected file#path")
    try:
        source = (root / filename).read_text(encoding="utf-8")
    except FileNotFoundError as error:
        raise ValueError("file not found: {}".format(filename)) from error
    value = json.loads(source, parse_float=JSONNumber, parse_int=JSONNumber)
    if path and not re.fullmatch(r"(?:[^.\[\]]+|\[[^\[\]]*\])(?:\[[^\[\]]*\]|\.[^.\[\]]+)*", path):
        raise ValueError("invalid path")
    tokens = re.findall(r"[^.\[\]]+|\[[^\[\]]*\]", path)
    for token in tokens:
        if token.startswith("["):
            selector = token[1:-1]
            if not isinstance(value, list):
                raise ValueError("index or selector requires an array")
            if selector.isdigit():
                value = value[int(selector)]
            else:
                field, equals, wanted = selector.partition("=")
                if not field or not equals:
                    raise ValueError("invalid selector")
                field = decode_segment(field)
                wanted = decode_segment(wanted)
                matches = [row for row in value if isinstance(row, dict) and field in row
                           and comparison_text(row[field]) == wanted]
                if len(matches) != 1:
                    raise ValueError("selector has {} matches; expected one".format(len(matches)))
                value = matches[0]
        else:
            if not isinstance(value, dict):
                raise ValueError("key requires an object")
            value = value[decode_segment(token)]
    return value


def number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ValueError("expected numeric source, got {!r}".format(value))
    result = Decimal(str(value))
    if not result.is_finite():
        raise ValueError("expected finite number")
    return result


def matches_conditions(row, conditions):
    for field, wanted in conditions:
        value = row
        for key in field.split("."):
            if not isinstance(value, dict) or key not in value:
                return False
            value = value[key]
        if comparison_text(value) != wanted:
            return False
    return True


def parse_conditions(text):
    conditions = []
    for condition in (text or "").split("&"):
        field, equals, wanted = condition.partition("=")
        field = field.strip()
        if "[" in field or "]" in field:
            raise ValueError("data-fact-where fields cannot contain [ or ]")
        if not equals or not all(field.split(".")):
            raise ValueError("malformed data-fact-where condition {!r}: "
                             "expected field=value with a nonempty dot-separated key path".format(condition))
        conditions.append((field, wanted.strip()))
    return conditions


def calculate(values, operation, displayed):
    # Include every operand's full decimal span and the displayed precision.
    # This keeps small addends when large and fractional values are combined.
    with localcontext() as context:
        context.prec = (sum(len(v.as_tuple().digits) + abs(v.as_tuple().exponent)
                            for v in values) + len(displayed) + 50)
        if operation == "sum":
            return sum(values, Decimal(0))
        numerator, denominator = values
        if denominator == 0:
            raise ValueError("zero denominator")
        return 100 * numerator / denominator


def check(root, parser, tabs=()):
    failures = list(parser.failures)
    count = 0
    if not any(element["tag"] == "title" for element in parser.elements):
        failures.append("line 1: structure displayed '': missing <title>")
    ids = {element["attrs"].get("id") for element in parser.elements}
    for tab in tabs:
        if "tab-" + tab not in ids:
            failures.append("line 1: structure displayed '': missing tab-{}".format(tab))
    controlled_ids = {
        target
        for element in parser.elements if element["tag"] == "button"
        for attrs in (element["attrs"],)
        if attrs.get("role") == "tab" or "brand-tab" in (attrs.get("class") or "").split()
        for target in (attrs.get("aria-controls") or "").split()
    }
    for element in parser.elements:
        panel_id = element["attrs"].get("id")
        if not element["panel"] and panel_id not in controlled_ids:
            continue
        for line in element.get("placeholder_lines", ()):
            failures.append("line {}: panel {} contains an unfilled content placeholder".format(
                line, panel_id or "(no id)"))
        if not element["panel_content"]:
            failures.append("line {}: panel {} has no visible content".format(
                element["line"], panel_id or "(no id)"))
    if parser.markup_only:
        return count, failures
    for element in parser.elements:
        attrs = element["attrs"]
        if "data-fact-where" in attrs and (
                attrs.get("data-fact-op") not in ("count", "distinct") or "data-fact" not in attrs
                or "data-fact-unknown" in attrs):
            failures.append('line {}: data-fact-where displayed {!r}: '
                            'data-fact-where requires data-fact and data-fact-op="count" or "distinct"'.format(
                                element["line"], element["text"].strip()))
            continue
        if "data-fact" not in attrs and "data-fact-unknown" not in attrs:
            continue
        ref = attrs.get("data-fact", attrs.get("data-fact-unknown"))
        displayed = element["text"].strip()
        try:
            validate_brackets(ref)
            if "data-fact-unknown" in attrs:
                if displayed.lower() != "unknown":
                    raise ValueError("expected the word Unknown")
                try:
                    value = resolve(root, ref)
                except KeyError:
                    value = None
                if value is not None:
                    raise ValueError("Unknown claimed for real value {!r}".format(value))
                count += 1
                continue
            before = parser.visible[:element["start"]]
            after = parser.visible[element.get("end", len(parser.visible)):]
            if ((re.match(r"\d", displayed) and
                 (re.search(r"\d[ \u2009\u202f]*\Z", before) or
                  re.search(r"\d[.,]\Z", before))) or
                    (not re.match(r"[+\-\u2212]", displayed) and
                     re.search(r"(?<![\w\d])[\-\u2212]\Z", before)) or
                    (re.match(r"[.,]", displayed) and re.search(r"\d\Z", before)) or
                    (re.search(r"\d$", displayed) and re.match(r"(?:[.,](?=\d)|[ \u2009\u202f]*)(?:\d)", after)) or
                    (re.search(r"[.,]$", displayed) and re.match(r"\d", after))):
                raise ValueError("displayed value must cover a whole number token")
            refs = re.findall(r"(?:[^\s\[\]]|\[[^\[\]]*\])+", ref)
            operation = attrs.get("data-fact-op")
            if operation not in (None, "sum", "pct", "count", "distinct"):
                raise ValueError("unsupported operation {!r}".format(operation))
            if operation == "sum":
                if not refs:
                    raise ValueError("sum requires at least one ref")
                expected = calculate([number(resolve(root, item)) for item in refs], "sum", displayed)
            elif operation == "pct":
                if len(refs) != 2:
                    raise ValueError("pct requires exactly two refs")
                expected = calculate([number(resolve(root, item)) for item in refs], "pct", displayed)
            else:
                if len(refs) != 1:
                    raise ValueError("direct fact requires one ref")
                value = resolve(root, refs[0])
                if operation in ("count", "distinct"):
                    if not isinstance(value, list):
                        raise ValueError("{} requires an array".format(operation))
                    if "data-fact-where" in attrs:
                        conditions = parse_conditions(attrs["data-fact-where"])
                        value = [row for row in value if matches_conditions(row, conditions)]
                    if operation == "distinct":
                        field = attrs.get("data-fact-field") or ""
                        if not all(field.split(".")) or "[" in field or "]" in field:
                            raise ValueError("distinct requires data-fact-field with a nonempty dot-separated key path")
                        distinct = set()
                        for row in value:
                            item = row
                            for key in field.split("."):
                                if not isinstance(item, dict) or key not in item:
                                    break
                                item = item[key]
                            else:
                                distinct.add(distinct_key(item))
                        value = distinct
                    value = len(value)
                expected = number(value)
            normal = re.sub(r"(?<=\d)[,\s\u2009\u202f]+(?=\d)", "", displayed)
            if normal.endswith("%"):
                normal = normal[:-1]
            if not re.fullmatch(r"[+-]?(?:\d+(?:\.\d+)?|\.\d+)", normal):
                raise ValueError("displayed text must be a number")
            shown = Decimal(normal)
            with localcontext() as context:
                context.prec = max(50, len(normal) + len(str(expected)) + 10)
                if expected.quantize(Decimal(1).scaleb(shown.as_tuple().exponent)) != shown:
                    raise ValueError("expected {}".format(expected))
            count += 1
        except (ValueError, TypeError, KeyError, IndexError, OSError, InvalidOperation) as error:
            failures.append("line {}: {} displayed {!r}: {}".format(
                element["line"], ref, displayed, error))
    return count, failures


def main():
    arguments = argparse.ArgumentParser(description=__doc__,
                                        formatter_class=argparse.RawDescriptionHelpFormatter)
    arguments.add_argument("report", type=Path)
    arguments.add_argument("--tab", action="append", default=[], metavar="ID",
                           help="Require an element with id tab-ID (repeatable)")
    arguments.add_argument("--tab-if", action="append", default=[], metavar="ID=DIR",
                           help="Require tab-ID when DIR exists beside the page (repeatable)")
    arguments.add_argument("--markup-only", action="store_true",
                           help="Check structure, resources and branding without checking figures")
    args = arguments.parse_args()
    tabs = list(args.tab)
    for condition in args.tab_if:
        tab, equals, directory = condition.partition("=")
        if not equals or not tab or not directory:
            arguments.error("--tab-if requires ID=DIR with nonempty ID and DIR")
        if (args.report.parent / directory).is_dir():
            tabs.append(tab)
    try:
        html = args.report.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        arguments.error("cannot read report: {}".format(error))
    parser = ReportParser(markup_only=args.markup_only)
    parser.feed(html)
    parser.close()
    count, failures = check(args.report.parent, parser, tabs)
    if failures:
        print("\n".join(failures))
        return 1
    print("ok: report markup checked" if args.markup_only else "ok: {} facts checked".format(count))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
