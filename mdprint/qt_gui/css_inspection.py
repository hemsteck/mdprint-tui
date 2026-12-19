"""CSS variable and stylesheet diagnostics for the desktop workspace."""
from functools import lru_cache
from unicodedata import normalize
from xml.etree import ElementTree as ET

import cssselect2
import tinycss2 as css

from .. import cssbuild

CONTENT = "Content overrides"
OVERRIDES = "CSS overrides"
PAGE_GEOMETRY = {"size", "page-orientation", "bleed", "marks"}
RULE_GROUPS = {"media", "supports", "layer", "container", "scope", "starting-style"}


@lru_cache(maxsize=64)
def rules(text):
    """Parse a stylesheet once per text (the workspace refreshes on each edit)."""
    return css.parse_stylesheet(text, skip_comments=True, skip_whitespace=True)


def declarations(tokens):
    return css.parse_declaration_list(tokens, skip_comments=True, skip_whitespace=True)


def read_variables(rows):
    result, names = {}, set()
    for row, (key, value) in enumerate(rows, start=1):
        key = key.strip()
        if not key and not value.strip():
            continue
        name = cssbuild.custom_property_name(key)
        name_tokens = css.parse_component_value_list(name)
        if not key or len(name_tokens) != 1 or name_tokens[0].type != "ident" or name == "--":
            raise ValueError(f"Row {row} needs a CSS custom property name.")
        canonical = name_tokens[0].value
        if canonical in names:
            raise ValueError(f"Row {row} repeats {canonical}.")
        # A following declaration detects values that consume the rest of the block.
        rule = rules(f":root {{{name}: {value}; --mdprint-validation-end: 1;}}")
        parsed = declarations(rule[0].content) if len(rule) == 1 and rule[0].type == "qualified-rule" else []
        if (len(parsed) != 2 or any(decl.type != "declaration" for decl in parsed)
                or parsed[0].name != canonical or parsed[1].name != "--mdprint-validation-end"
                or any(token.type == "error" for token in parsed[0].value)):
            raise ValueError(f"Row {row} needs one valid CSS value.")
        names.add(canonical)
        result[key] = value
    return result


def root_values(parts, job):
    raw_sources = {cssbuild.custom_property_name(key): layer
                   for layer, values in ((CONTENT, job.content.variables), (OVERRIDES, job.css.variables))
                   for key in values}
    winners = {}
    for layer, text in parts:
        for rule in rules(text):
            if rule.type != "qualified-rule":
                continue
            selector = css.serialize([token for token in rule.prelude if token.type != "comment"])
            if selector.strip().lower() != ":root":
                continue
            for decl in declarations(rule.content):
                if decl.type != "declaration" or not decl.name.startswith("--"):
                    continue
                prior = winners.get(decl.name)
                if prior and prior[2] and not decl.important:
                    continue
                source = raw_sources.get(decl.name, layer) if layer == "Job settings" else layer
                value = css.serialize(decl.value).strip()
                if decl.important:
                    value += " !important"
                winners[decl.name] = value, source, decl.important
    return winners


def inline_diagnostics(nodes, *, errors_only=False):
    for node in nodes:
        if node.type == "error":
            yield f"Line {node.source_line}, column {node.source_column} — {node.message}"
        if node.type == "qualified-rule":
            yield from inline_diagnostics(css.parse_blocks_contents(node.content, skip_comments=True,
                                                                  skip_whitespace=True), errors_only=errors_only)
        if node.type != "at-rule" or node.content is None:
            continue
        if node.lower_at_keyword in RULE_GROUPS:
            yield from inline_diagnostics(css.parse_blocks_contents(node.content, skip_comments=True,
                                                                  skip_whitespace=True), errors_only=errors_only)
        if node.lower_at_keyword == "page":
            contents = declarations(node.content)
            yield from inline_diagnostics(contents, errors_only=errors_only)
            if not errors_only and any(decl.type == "declaration"
                   and (decl.lower_name in PAGE_GEOMETRY or decl.lower_name.startswith("margin"))
                   for decl in contents):
                yield f"Line {node.source_line} — @page overrides the planned print geometry."


def matched_declarations(html, selector, stylesheet):
    """Match selectors against the draft HTML and identify conditional rule contexts."""
    from ..measure import DocumentParser, Element

    def element(node):
        result = ET.Element(node.tag, node.attrs)
        result.extend(element(child) for child in node.children if isinstance(child, Element))
        return result

    def collect(nodes, matcher, context=()):
        for node in nodes:
            if node.type == "qualified-rule":
                pattern = css.serialize(node.prelude).strip()
                try:
                    compiled = cssselect2.compile_selector_list(node.prelude)
                except cssselect2.SelectorError:
                    continue
                payload = (node.source_line, pattern, context, css.serialize(node.content).strip())
                for item in compiled:
                    matcher.add_selector(item, payload)
            elif node.type == "at-rule" and node.content is not None and node.lower_at_keyword in RULE_GROUPS:
                group = f"@{node.lower_at_keyword} {css.serialize(node.prelude).strip()}"
                collect(css.parse_rule_list(node.content, skip_comments=True, skip_whitespace=True),
                        matcher, (*context, group))

    parser = DocumentParser()
    parser.feed(html)
    parser.close()
    root = next(child for child in parser.root.children if isinstance(child, Element) and child.tag == "html")
    wrapped = cssselect2.ElementWrapper.from_html_root(element(root))
    target = wrapped.query(selector)
    if target is None:
        return None
    matcher = cssselect2.Matcher()
    collect(rules(stylesheet), matcher)
    return list(dict.fromkeys(payload for _, _, _, payload in matcher.match(target)))


def proof_selector(document, html, element, *, block_only=False):
    """Use a mapped cell or a unique text occurrence, never guess between duplicates."""
    from ..measure import DocumentParser, Element

    parser = DocumentParser()
    parser.feed(html)
    parser.close()
    marker = None
    if element.table_cell:
        if document.table_cells.count(element.table_cell) != 1:
            return ""
        marker = document.table_prefix + str(document.table_cells.index(element.table_cell) + 1)
    image = element.description.startswith("PDF image ·")

    def normalized(text):
        # PDF extraction includes transformed capitals and typographic ligatures.
        return " ".join(normalize("NFKC", text).replace("\u00ad", "").casefold().split())

    text = normalized(element.description.split("\n", 1)[-1])
    matches = []

    def walk(parent, path, key=""):
        key = parent.attrs.get("data-mdp-block", key)
        counts = {}
        for node in parent.children:
            if not isinstance(node, Element):
                continue
            counts[node.tag] = counts.get(node.tag, 0) + 1
            selector = f"{path} > {node.tag}:nth-of-type({counts[node.tag]})" if path else node.tag
            block_key = node.attrs.get("data-mdp-block", key)
            if "data-mdp-block" in node.attrs:
                selector = f'{node.tag}[data-mdp-block="{block_key}"]'
                if "data-mdp-panel" in node.attrs:
                    selector += f'[data-mdp-panel="{node.attrs["data-mdp-panel"]}"]'
            if marker:
                if node.tag == "a" and node.attrs.get("href") == marker:
                    matches.append((path, block_key))
            elif image and node.tag == "img":
                matches.append((selector, block_key))
            elif text and node.tag in {"p", "li", "td", "th", "pre", "figcaption", "caption",
                                       "h1", "h2", "h3", "h4", "h5", "h6"}:
                if text in normalized(node.text()):
                    matches.append((selector, block_key))
            walk(node, selector, block_key)

    walk(parser.root, "")
    if block_only:
        keys = {key for _, key in matches}
        return keys.pop() if len(keys) == 1 else ""
    matches = [path for path, _ in matches]
    if marker and len(matches) > 1:
        # A repeated identifying cell has one CSS target in every horizontal panel.
        return ", ".join(matches)
    # A paragraph inside a list item can match both nodes. Keep the most specific one.
    if len(matches) > 1 and all(matches[-1].startswith(path + " > ") for path in matches[:-1]):
        return matches[-1]
    return matches[0] if len(matches) == 1 else ""


def balanced_stylesheet(text):
    """A sentinel must survive as a top-level rule, including during incomplete edits."""
    marker = "mdprint-validation-end"
    parsed = rules(text + "\n" + marker + " {}")
    return bool(parsed and parsed[-1].type == "qualified-rule"
                and css.serialize(parsed[-1].prelude).strip() == marker)


def stylesheet_findings(text, base, renderer, *, errors_only=False):
    from pathlib import Path
    from urllib.parse import unquote, urlsplit

    def scan(nodes):
        for node in nodes:
            kind = node.type
            line = f"Line {node.source_line}"
            if kind == "qualified-rule":
                try:
                    cssselect2.compile_selector_list(node.prelude)
                except (cssselect2.SelectorError, TypeError):
                    if not errors_only:
                        yield f"{line} · selector needs verification in {renderer}"
                yield from scan(declarations(node.content))
            elif kind == "at-rule":
                if node.lower_at_keyword in RULE_GROUPS and node.content is not None:
                    yield from scan(css.parse_rule_list(node.content, skip_whitespace=True, skip_comments=True))
                elif node.lower_at_keyword == "import":
                    yield from resources(node.prelude, line, True)
                elif node.lower_at_keyword in ("font-face", "page") and node.content is not None:
                    yield from scan(declarations(node.content))
            elif kind == "declaration":
                yield from resources(node.value, line)
                if node.lower_name in {"width", "height", "font-size", "margin", "padding", "gap",
                                       "min-width", "max-width", "letter-spacing", "line-height"}:
                    for token in node.value:
                        if ((token.type == "number" and token.value and node.lower_name != "line-height")
                                or (token.type == "dimension" and token.lower_unit not in LENGTH_UNITS)):
                            yield f"{line} · invalid length unit for {node.name}"
                if any(token.type == "error" for token in node.value):
                    yield f"{line} · malformed value for {node.name}"
                if not css.serialize(node.value).strip() and not node.name.startswith("--"):
                    yield f"{line} · empty value for {node.name}"

    def resources(tokens, line, importing=False):
        if errors_only:
            return
        for token in tokens:
            if token.type == "url" or importing and token.type == "string":
                raw = token.value
            elif token.type == "function" and token.lower_name == "url":
                raw = css.serialize(token.arguments).strip().strip("\"'")
            else:
                continue
            try:
                url = urlsplit(raw)
                if url.scheme not in ("", "file") or url.netloc:
                    if url.scheme != "data":
                        yield f"{line} · external resource unverified · {raw}"
                elif url.path and not (Path(base) / unquote(url.path)).is_file():
                    yield f"{line} · missing {'import' if importing else 'resource'} · {raw}"
            except (OSError, ValueError):
                yield f"{line} · invalid resource · {raw}"

    if not balanced_stylesheet(text):
        yield f"Line {text.count(chr(10)) + 1} · unfinished CSS block, string, or comment"
    yield from scan(rules(text))


LENGTH_UNITS = set(("px pt pc in mm cm q em rem ex rex cap rcap ch rch ic ric lh rlh "
                    "cqw cqh cqi cqb cqmin cqmax").split())
LENGTH_UNITS.update(prefix + unit for prefix in ("", "s", "l", "d")
                    for unit in ("vw", "vh", "vi", "vb", "vmin", "vmax"))


def variable_trace(name, job, style, geom):
    """Expand the job's flattened overrides and show each authored source."""
    foundation, engine = cssbuild.stylesheet_parts(job, style, geom)
    lines = []
    for layer, text in foundation + engine:
        if layer == "Job settings":
            for label, mapping in (
                    ("Generated setting", cssbuild.override_vars(job, style, geom, include_raw=False)),
                    (CONTENT, job.content.variables), (OVERRIDES, job.css.variables)):
                for key, value in mapping.items():
                    if cssbuild.custom_property_name(key) == name:
                        lines.append(f"{label} · {value}")
            continue
        for rule in rules(text):
            if rule.type != "qualified-rule":
                continue
            for decl in declarations(rule.content):
                if decl.type == "declaration" and decl.name == name:
                    selector = css.serialize(rule.prelude).strip()
                    importance = " !important" if decl.important else ""
                    lines.append(f"{layer} · line {decl.source_line} · {selector} · "
                                 f"{css.serialize(decl.value).strip()}{importance}")
    winner = root_values(foundation + engine, job).get(name)
    if winner:
        lines.append(f"Root value · {winner[0]} · {winner[1]}")
    return lines
