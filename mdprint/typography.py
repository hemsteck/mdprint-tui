"""Portable typography controls and scoped style modules."""
import re

SCOPES = {
    "tables": "table, th, td, caption",
    "code": "pre, code, kbd, samp",
    "blocks": "p, ul, ol, li, blockquote, figure, figcaption",
    "type": "body, h1, h2, h3, h4, h5, h6",
    "page": "main",
}


def module_rules(scope, text):
    import tinycss2 as css

    if scope not in SCOPES or not isinstance(text, str) or any(c in text for c in "<>"):
        raise ValueError("Choose a module and enter CSS for its listed elements.")

    def check_declarations(tokens):
        nodes = css.parse_declaration_list(tokens, skip_comments=True, skip_whitespace=True)
        for node in nodes:
            if node.type != "declaration" or not css.serialize(node.value).strip() or any(
                    token.type in {"error", "{} block"} for token in node.value):
                raise ValueError(f"Invalid module declaration on line {node.source_line}.")

    # A sentinel outside the module must survive unclosed strings, comments,
    # functions and rules. Otherwise the next module could become part of this one.
    raw = "{" not in text and "}" not in text
    if raw:
        text = f"{SCOPES[scope]} {{\n{text}\n}}"
    parsed = css.parse_stylesheet(text + "\nmdprint-sentinel {}", skip_comments=True, skip_whitespace=True)
    if not parsed or parsed[-1].type != "qualified-rule" or css.serialize(parsed[-1].prelude).strip() != "mdprint-sentinel":
        raise ValueError(f"Unclosed CSS in the {scope} module.")
    allowed = set(SCOPES[scope].split(", "))
    result = []
    for rule in parsed[:-1]:
        if rule.type != "qualified-rule":
            raise ValueError(f"Use only {scope} selectors on line {rule.source_line}.")
        selectors = css.serialize(rule.prelude).strip().split(",")
        if any(selector.strip() not in allowed for selector in selectors):
            raise ValueError(f"Line {rule.source_line} · allowed selectors are {SCOPES[scope]}.")
        check_declarations(rule.content)
        # Reconstruct the selector from the allowlist. Only page and body
        # selectors may reach outside the document's main content.
        targets = [tag.strip() for tag in selectors]
        scoped = [tag if tag in {"main", "body"} else f":where(main) {tag}" for tag in targets]
        result.append(", ".join(scoped) + " {" + css.serialize(rule.content) + "}")
    return "\n".join(result)


def typography_rules(content):
    rules = []
    properties = []
    for value, options, prop in (
            (content.optical_sizing, ("auto", "none"), "font-optical-sizing"),
            (content.figure_spacing, ("tabular-nums", "proportional-nums"), "font-variant-numeric"),
            (content.discretionary_ligatures, ("discretionary-ligatures", "no-discretionary-ligatures"),
             "font-variant-ligatures")):
        if value != "style":
            if value not in options:
                raise ValueError(f"Invalid {prop} value")
            properties.append(f"{prop}: {value};")
    if content.font_axes.strip():
        axes = []
        for axis in content.font_axes.split(","):
            match = re.fullmatch(r"\s*([A-Za-z0-9]{4})\s*=\s*(-?\d+(?:\.\d+)?)\s*", axis)
            if not match:
                raise ValueError("Use four-character font axes such as wght=450, wdth=95")
            axes.append(f'"{match[1]}" {match[2]}')
        properties.append("font-variation-settings: " + ", ".join(axes) + ";")
    if properties:
        rules.append("body { " + " ".join(properties) + " }")
    for entry in content.hyphen_languages.split(","):
        if not entry.strip():
            continue
        match = re.fullmatch(r"\s*([a-zA-Z]{2,8}(?:-[a-zA-Z0-9]{1,8})*)\s*=\s*(auto|manual|none)\s*", entry)
        if not match:
            raise ValueError("Use language and hyphenation pairs such as de=auto, en=manual")
        rules.append(f"main :lang({match[1]}) {{ hyphens: {match[2]}; }}")
    heading_spacings = (content.h1_spacing, content.h2_spacing, content.h3_spacing,
                        content.h4_spacing, content.h5_spacing, content.h6_spacing)
    for level, raw_spacing in enumerate(heading_spacings, start=1):
        spacing = raw_spacing.strip()
        if spacing:
            if not re.fullmatch(r"(?:0|\d*\.?\d+(?:mm|pt|em|rem|px))(?:\s+(?:0|\d*\.?\d+(?:mm|pt|em|rem|px)))?", spacing):
                raise ValueError(f"Use H{level} spacing above and below such as 2mm 0.5mm")
            values = spacing.split()
            rules.append(f"main h{level} {{ margin-top: {values[0]}; margin-bottom: {values[-1]}; }}")
    return "\n".join(rules)
