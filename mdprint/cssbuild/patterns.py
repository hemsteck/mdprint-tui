"""Data-driven block-pattern library resolved into a stylesheet fragment."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import tinycss2

PATTERNS_DIR = Path(__file__).resolve().parent.parent / "styles" / "patterns"
FORBIDDEN_PROPERTIES = {"width", "height", "min-width", "max-width", "min-height", "max-height",
                        "position", "margin", "margin-left", "margin-right", "margin-top",
                        "margin-bottom"}
TINTS = {"amber": ("#f7ead2", "#b26a1b"), "blue": ("#e2ecf5", "#2f5d86"),
         "green": ("#e3f0e3", "#3a6b3f")}
RULE_WEIGHTS = {"hairline": "0.4pt", "bold": "1.2pt"}


@dataclass(frozen=True)
class PatternOption:
    key: str
    label: str
    kind: str = "choice"
    choices: tuple = ()
    default: str = ""


@dataclass(frozen=True)
class Pattern:
    id: str
    name: str
    summary: str = ""
    sample: str = ""
    options: tuple = field(default_factory=tuple)
    css: str = ""
    order: int = 0


def _validate_css(pattern_id: str, text: str) -> None:
    scope = f"main.mdp-pattern-{pattern_id}"
    rules = tinycss2.parse_stylesheet(text, skip_comments=True, skip_whitespace=True)
    for rule in rules:
        if rule.type == "error":
            raise ValueError(f"Pattern {pattern_id}: invalid CSS: {rule.message}")
        if rule.type == "at-rule":
            raise ValueError(f"Pattern {pattern_id}: forbidden at-rule @{rule.lower_at_keyword}")
        if rule.type != "qualified-rule":
            continue
        selectors = tinycss2.serialize(rule.prelude).strip()
        for selector in selectors.split(","):
            selector = selector.strip()
            if not selector.startswith(scope):
                raise ValueError(f"Pattern {pattern_id}: selector must start with {scope}: {selector}")
            if ":root" in selector or "html" in selector:
                raise ValueError(f"Pattern {pattern_id}: bad selector {selector}")
        declarations = tinycss2.parse_declaration_list(rule.content, skip_comments=True,
                                                       skip_whitespace=True)
        for decl in declarations:
            if decl.type == "error":
                raise ValueError(f"Pattern {pattern_id}: invalid declaration: {decl.message}")
            if decl.lower_name in FORBIDDEN_PROPERTIES:
                raise ValueError(f"Pattern {pattern_id}: geometry property {decl.lower_name} is not allowed")
            value = tinycss2.serialize(decl.value).lower()
            if "px" in value or "url(http" in value or "@import" in value:
                raise ValueError(f"Pattern {pattern_id}: forbidden unit or remote value in {decl.lower_name}")


@lru_cache(maxsize=8)
def _load_patterns_cached(directory: str) -> dict[str, Pattern]:
    root = Path(directory)
    manifest_path = root / "patterns.json"
    if not manifest_path.is_file():
        raise ValueError(f"Pattern manifest not found: {manifest_path}")
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    patterns: dict[str, Pattern] = {}
    for order, item in enumerate(data.get("patterns", [])):
        pattern_id = str(item.get("id", "")).strip()
        if not pattern_id or pattern_id in patterns:
            raise ValueError(f"Pattern id is missing or duplicated: {pattern_id!r}")
        filename = str(item.get("css", "")).strip()
        if not filename or "/" in filename or "\\" in filename:
            raise ValueError(f"Pattern {pattern_id}: invalid CSS filename")
        css_path = root / filename
        if not css_path.is_file():
            raise ValueError(f"Pattern {pattern_id}: CSS file missing: {filename}")
        css = css_path.read_text(encoding="utf-8").strip()
        if not css:
            raise ValueError(f"Pattern {pattern_id}: empty CSS file")
        _validate_css(pattern_id, css)
        options = tuple(
            PatternOption(str(opt.get("key", "")), str(opt.get("label", opt.get("key", ""))),
                          str(opt.get("kind", "choice")), tuple(opt.get("choices", ())),
                          str(opt.get("default", "")))
            for opt in item.get("options", []))
        patterns[pattern_id] = Pattern(pattern_id, str(item.get("name", pattern_id)),
                                       str(item.get("summary", "")), str(item.get("sample", "")),
                                       options, css, order)
    return patterns


def load_patterns(directory=None) -> dict[str, Pattern]:
    root = Path(directory) if directory is not None else PATTERNS_DIR
    return dict(_load_patterns_cached(str(root)))


def pattern_by_id(pattern_id: str, directory=None) -> Pattern:
    patterns = load_patterns(directory)
    if pattern_id not in patterns:
        raise ValueError(f"Unknown pattern: {pattern_id}")
    return patterns[pattern_id]


def resolve_options(pattern: Pattern, raw=None) -> dict[str, str]:
    supplied = dict(raw or {}) if isinstance(raw, dict) else {}
    known = {option.key for option in pattern.options}
    extras = sorted(set(supplied) - known)
    if extras:
        raise ValueError(f"Pattern {pattern.id}: unknown option(s) {', '.join(extras)}")
    resolved = {}
    for option in pattern.options:
        value = str(supplied.get(option.key, option.default))
        if option.choices and value not in option.choices:
            raise ValueError(f"Pattern {pattern.id}: {option.key} must be one of {', '.join(option.choices)}")
        resolved[option.key] = value
    return resolved


def enabled_patterns(job) -> dict[str, dict]:
    return dict(getattr(job.content, "patterns", {}) or {})


def validate_patterns(job, directory=None) -> dict[str, dict]:
    patterns = load_patterns(directory)
    resolved = {}
    for pattern_id, raw in enabled_patterns(job).items():
        if pattern_id not in patterns:
            raise ValueError(f"Unknown pattern: {pattern_id}")
        resolved[pattern_id] = resolve_options(patterns[pattern_id], raw)
    return resolved


def pattern_variables(pattern: Pattern, options: dict[str, str]) -> dict[str, str]:
    if pattern.id == "tinted-callout" and options.get("tint"):
        background, rail = TINTS[options["tint"]]
        return {"--mdp-pat-tinted-callout-tint": background,
                "--mdp-pat-tinted-callout-rail": rail}
    if pattern.id == "ruled-pull-quote" and options.get("rule"):
        return {"--mdp-pat-ruled-pull-quote-rule": RULE_WEIGHTS[options["rule"]]}
    if pattern.id == "stat-strip" and options.get("accent"):
        return {"--mdp-pat-stat-strip-accent": "#222222"}
    return {}


def pattern_classes(job) -> list[str]:
    return [f"mdp-pattern-{pattern_id}" for pattern_id in validate_patterns(job)]


def pattern_fragment(job, directory=None) -> tuple[str, str]:
    """Return (label, CSS text) with ordered pattern rules and option variables."""
    patterns = load_patterns(directory)
    chosen = enabled_patterns(job)
    if not chosen:
        return "", ""
    variables: dict[str, str] = {}
    blocks: list[str] = []
    for pattern_id in chosen:
        if pattern_id not in patterns:
            raise ValueError(f"Unknown pattern: {pattern_id}")
        pattern = patterns[pattern_id]
        options = resolve_options(pattern, chosen[pattern_id])
        variables.update(pattern_variables(pattern, options))
        blocks.append(f"/* pattern: {pattern.name} ({pattern.id}) */\n{pattern.css}")
    root_block = ""
    if variables:
        lines = ["/* --- pattern options --- */", ":root {"]
        lines.extend(f"  {name}: {value};" for name, value in variables.items())
        lines.append("}")
        root_block = "\n".join(lines)
    return "Patterns", "\n".join(part for part in (root_block, "\n".join(blocks)) if part)


__all__ = ["PATTERNS_DIR", "Pattern", "PatternOption", "enabled_patterns", "load_patterns",
           "pattern_by_id", "pattern_classes", "pattern_fragment", "pattern_variables",
           "resolve_options", "validate_patterns"]
