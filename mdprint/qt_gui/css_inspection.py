"""CSS variable and stylesheet diagnostics for the desktop workspace."""
from functools import lru_cache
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


def inline_diagnostics(nodes):
    for node in nodes:
        if node.type == "error":
            yield f"Line {node.source_line}, column {node.source_column} — {node.message}"
        if node.type == "qualified-rule":
            yield from inline_diagnostics(css.parse_blocks_contents(node.content, skip_comments=True,
                                                                  skip_whitespace=True))
        if node.type != "at-rule" or node.content is None:
            continue
        if node.lower_at_keyword in RULE_GROUPS:
            yield from inline_diagnostics(css.parse_blocks_contents(node.content, skip_comments=True,
                                                                  skip_whitespace=True))
        if node.lower_at_keyword == "page":
            contents = declarations(node.content)
            yield from inline_diagnostics(contents)
            if any(decl.type == "declaration"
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
