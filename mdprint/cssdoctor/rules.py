"""Rule engine for the style doctor: stable finding codes over job CSS surfaces.

Checked rules (first slice):

* ``var.unknown`` — a ``var(--x)`` reference that no layer defines.
* ``var.unused`` — an authored custom property that is never referenced.
* ``declaration.shadowed`` — the same property declared twice in one rule.
* ``duplicate.variable`` — a custom property defined by more than one layer.
* ``contrast.low`` — ink/muted/accent text below WCAG AA on the paper colour.
* ``unit.missing`` — a geometry length written as a bare non-zero number.
* ``selector.empty`` — a user CSS selector matching no element in the draft HTML.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from xml.etree import ElementTree as ET

import cssselect2
import tinycss2 as css

from .. import colour, cssbuild
from ..cssbuild.assembly import effective_vars
from ..cssbuild.overrides import custom_property_name
from ..measure import DocumentParser, Element
from ..style_registry import group_for_variable
from .fixes import checked_fix
from .report import Finding, Report, make_finding

RULE_GROUPS = {"media", "supports", "layer", "container", "scope", "starting-style"}
_VAR_RE = re.compile(r"var\(\s*(--[A-Za-z0-9_-]+)")
_COMMENT_RE = re.compile(r"/\*.*?\*/", re.S)
LENGTH_PROPERTIES = frozenset({
    "width", "height", "min-width", "max-width", "min-height", "max-height",
    "font-size", "margin", "margin-top", "margin-right", "margin-bottom",
    "margin-left", "padding", "padding-top", "padding-right", "padding-bottom",
    "padding-left", "gap", "row-gap", "column-gap", "letter-spacing", "text-indent",
    "border-width", "border-radius", "outline-width", "word-spacing",
})
CONTRAST_PAIRS = (
    ("--mdp-ink", "Body text", 4.5, "css.var.mdp-ink", "content.ink_color"),
    ("--mdp-ink-2", "Secondary text", 4.5, "css.var.mdp-ink-2", "content.muted_color"),
    ("--mdp-accent", "Accent", 4.5, "css.var.mdp-accent", "content.accent_color"),
)


@dataclass(frozen=True)
class Surface:
    layer: str
    text: str


def _surfaces(job) -> list[Surface]:
    surfaces: list[Surface] = []
    if job.css.extra_css_file:
        from pathlib import Path

        path = Path(job.css.extra_css_file).expanduser()
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            text = ""
        if text.strip():
            surfaces.append(Surface("CSS file", text))
    for scope, text in (job.css.module_css or {}).items():
        if str(text or "").strip():
            surfaces.append(Surface(f"Module · {scope}", str(text)))
    if str(job.css.extra_css or "").strip():
        surfaces.append(Surface("Inline CSS", str(job.css.extra_css)))
    return surfaces


def _iter_rules(nodes):
    for node in nodes:
        if node.type == "qualified-rule":
            yield node
        elif (node.type == "at-rule" and node.content is not None
              and node.lower_at_keyword in RULE_GROUPS):
            yield from _iter_rules(css.parse_rule_list(
                node.content, skip_comments=True, skip_whitespace=True))


def _declarations(rule):
    return css.parse_declaration_list(rule.content, skip_comments=True, skip_whitespace=True)


def _selector(rule) -> str:
    return css.serialize(rule.prelude).strip()


def _line_col(text: str, offset: int) -> tuple[int, int]:
    before = text[:offset]
    line = before.count("\n") + 1
    last = before.rfind("\n")
    return line, offset - last


def _line_col_for(value, line: int = 1) -> tuple[int, int]:
    return max(1, int(getattr(value, "source_line", line) or line)), max(
        1, int(getattr(value, "source_column", 1) or 1))


def _var_definitions(job, surfaces: list[Surface]):
    """Yield (variable, layer, line, fix_or_none) for authored custom properties."""
    for key, value in (job.content.variables or {}).items():
        name = custom_property_name(str(key))
        yield name, "Content variables", 1, {
            "action": "remove", "key": name, "layer": "content.variables"}
    for key, value in (job.css.variables or {}).items():
        name = custom_property_name(str(key))
        yield name, "CSS overrides", 1, {
            "action": "remove", "key": f"css.var.{name.lstrip('-')}", "layer": "css.variables"}
    for surface in surfaces:
        try:
            parsed = css.parse_stylesheet(surface.text, skip_comments=True, skip_whitespace=True)
        except Exception:
            continue
        for rule in _iter_rules(parsed):
            for decl in _declarations(rule):
                if decl.type == "declaration" and decl.name.startswith("--"):
                    line, _column = _line_col_for(decl)
                    yield decl.name, surface.layer, line, None


def _known_and_referenced(job, style, geom, surfaces: list[Surface]):
    known = set(effective_vars(job, style, geom))
    for keys in ((job.content.variables or {}), (job.css.variables or {})):
        known.update(custom_property_name(str(key)) for key in keys)
    for name, _layer, _line, _fix in _var_definitions(job, surfaces):
        known.add(name)
    texts = [surface.text for surface in surfaces]
    try:
        foundation, engine = cssbuild.stylesheet_parts(job, style, geom)
        texts.extend(text for _label, text in foundation + engine)
    except (OSError, ValueError):
        pass
    referenced = set()
    for text in texts:
        referenced.update(_VAR_RE.findall(_COMMENT_RE.sub("", text)))
    return known, referenced


def _unknown_var_findings(surfaces: list[Surface], known: set[str]) -> list[Finding]:
    findings: list[Finding] = []
    seen = set()
    for surface in surfaces:
        text = _COMMENT_RE.sub(lambda match: "\n" * match.group(0).count("\n"), surface.text)
        for match in _VAR_RE.finditer(text):
            name = match.group(1)
            if name in known:
                continue
            line, column = _line_col(text, match.start())
            marker = (surface.layer, line, column, name)
            if marker in seen:
                continue
            seen.add(marker)
            findings.append(make_finding(
                "var.unknown", "warning", surface.layer,
                f"Unknown CSS variable {name}; no base, style, job or module layer defines it.",
                line=line, column=column, group=group_for_variable(name), variable=name))
    return findings


def _unused_var_findings(job, surfaces: list[Surface], referenced: set[str]) -> list[Finding]:
    findings: list[Finding] = []
    seen = set()
    for name, layer, line, fix in _var_definitions(job, surfaces):
        if name in referenced or (name, layer) in seen:
            continue
        seen.add((name, layer))
        findings.append(make_finding(
            "var.unused", "warning", layer,
            f"{name} is set but never referenced by var() in any stylesheet layer.",
            line=line, group=group_for_variable(name), variable=name, fix=fix))
    return findings


def _shadowed_findings(surfaces: list[Surface]) -> list[Finding]:
    findings: list[Finding] = []
    for surface in surfaces:
        try:
            parsed = css.parse_stylesheet(surface.text, skip_comments=True, skip_whitespace=True)
        except Exception:
            continue
        for rule in _iter_rules(parsed):
            selector = _selector(rule)
            seen: dict[str, object] = {}
            for decl in _declarations(rule):
                if decl.type != "declaration":
                    continue
                name = decl.lower_name
                if name in seen:
                    line, column = _line_col_for(seen[name])
                    findings.append(make_finding(
                        "declaration.shadowed", "warning", surface.layer,
                        f"{selector or 'rule'} sets {decl.name} more than once; the later declaration wins.",
                        line=line, column=column, variable=decl.name if decl.name.startswith("--") else "",
                        group=group_for_variable(decl.name)))
                seen[name] = decl
    return findings


def _duplicate_var_findings(job, surfaces: list[Surface]) -> list[Finding]:
    grouped: dict[str, list[tuple[str, int, dict | None]]] = {}
    for name, layer, line, fix in _var_definitions(job, surfaces):
        grouped.setdefault(name, []).append((layer, line, fix))
    findings: list[Finding] = []
    for name, definitions in grouped.items():
        layers = {layer for layer, _line, _fix in definitions}
        if len(layers) < 2:
            continue
        last_layer, last_line, last_fix = definitions[-1]
        labels = ", ".join(dict.fromkeys(layer for layer, _line, _fix in definitions))
        findings.append(make_finding(
            "duplicate.variable", "warning", last_layer,
            f"{name} is defined in several layers ({labels}); the later layer wins.",
            line=last_line, group=group_for_variable(name), variable=name, fix=last_fix))
    return findings


def _passing_colour(foreground: str, background: str, threshold: float) -> str:
    dark = colour.contrast_ratio("#000000", background)
    light = colour.contrast_ratio("#ffffff", background)
    candidates = ["#000000", "#ffffff"] if dark >= light else ["#ffffff", "#000000"]
    for candidate in candidates:
        if colour.contrast_ratio(candidate, background) + 1e-9 >= threshold:
            return candidate
    return candidates[0]


def _contrast_findings(job, style, geom) -> list[Finding]:
    variables = effective_vars(job, style, geom)
    paper = variables.get("--mdp-paper") or "#ffffff"
    if colour.parse_colour(paper) is None:
        paper = "#ffffff"
    findings: list[Finding] = []
    for name, label, threshold, css_key, field_key in CONTRAST_PAIRS:
        value = variables.get(name)
        if not value or colour.parse_colour(value) is None:
            continue
        ratio = colour.contrast_ratio(value, paper)
        if ratio + 1e-9 >= threshold:
            continue
        replacement = _passing_colour(value, paper, threshold)
        fix = {"action": "set", "key": css_key, "value": replacement,
               "label": f"Set {name} to {replacement}"}
        # Keep the field key available to callers that prefer writing the setting.
        fix["field_key"] = field_key
        findings.append(make_finding(
            "contrast.low", "warning", "Ink & paper",
            f"{label} ({value}) on paper ({paper}) has contrast {ratio:.1f}:1, "
            f"below {threshold:g}:1.",
            group="ink", variable=name, fix=fix))
    return findings


def _unit_findings(surfaces: list[Surface]) -> list[Finding]:
    findings: list[Finding] = []
    for surface in surfaces:
        try:
            parsed = css.parse_stylesheet(surface.text, skip_comments=True, skip_whitespace=True)
        except Exception:
            continue
        for rule in _iter_rules(parsed):
            for decl in _declarations(rule):
                if decl.type != "declaration" or decl.lower_name not in LENGTH_PROPERTIES:
                    continue
                for token in decl.value:
                    if token.type != "number":
                        continue
                    try:
                        number = float(token.value)
                    except ValueError:
                        continue
                    if number == 0:
                        continue
                    line, column = _line_col_for(token or decl)
                    if not getattr(token, "source_line", 0):
                        line, column = _line_col_for(decl)
                    findings.append(make_finding(
                        "unit.missing", "warning", surface.layer,
                        f"{decl.name}: {token.value} has no length unit; add mm, pt, px or % "
                        "(only 0 may be unitless).",
                        line=line, column=column))
                    break
    return findings


def _wrapper_for(html: str):
    parser = DocumentParser()
    parser.feed(html)
    parser.close()
    root_node = next((child for child in parser.root.children
                      if isinstance(child, Element) and child.tag == "html"), None)
    if root_node is None:
        return None

    def element(node):
        attrs = {str(key): str(value) for key, value in node.attrs.items()
                 if isinstance(key, str)}
        result = ET.Element(node.tag, attrs)
        result.extend(element(child) for child in node.children if isinstance(child, Element))
        return result

    return cssselect2.ElementWrapper.from_html_root(element(root_node))


def _selector_findings(surfaces: list[Surface], html: str | None) -> list[Finding]:
    if not html:
        return []
    try:
        wrapper = _wrapper_for(html)
    except Exception:
        return []
    if wrapper is None:
        return []
    findings: list[Finding] = []
    for surface in surfaces:
        try:
            parsed = css.parse_stylesheet(surface.text, skip_comments=True, skip_whitespace=True)
        except Exception:
            continue
        for rule in _iter_rules(parsed):
            selector = _selector(rule)
            if not selector or selector.lower() == ":root":
                continue
            try:
                matches = list(wrapper.query_all(selector))
            except (cssselect2.SelectorError, TypeError, ValueError):
                continue
            if matches:
                continue
            line, column = _line_col_for(rule)
            findings.append(make_finding(
                "selector.empty", "warning", surface.layer,
                f"Selector {selector} matches no element in the current draft.",
                line=line, column=column))
    return findings


def doctor_report(job, style, geom, *, html: str | None = None) -> Report:
    """Run every style-doctor rule against *job* and return a :class:`Report`."""
    surfaces = _surfaces(job)
    known, referenced = _known_and_referenced(job, style, geom, surfaces)
    findings: list[Finding] = []
    findings.extend(_unknown_var_findings(surfaces, known))
    findings.extend(_unused_var_findings(job, surfaces, referenced))
    findings.extend(_shadowed_findings(surfaces))
    findings.extend(_duplicate_var_findings(job, surfaces))
    findings.extend(_contrast_findings(job, style, geom))
    findings.extend(_unit_findings(surfaces))
    findings.extend(_selector_findings(surfaces, html))
    checked = []
    for item in findings:
        if item.fix:
            item = checked_fix(job, item, style=style, geom=geom)
        checked.append(item)
    checked.sort(key=lambda item: (item.code, item.layer, item.line, item.column, item.message))
    return Report(findings=tuple(checked), html_checked=bool(html))

__all__ = [
    "CONTRAST_PAIRS", "LENGTH_PROPERTIES", "Surface", "doctor_report",
]
