"""Inspect a print-media HTML draft in an isolated Chromium target."""
import re
from collections import defaultdict
from contextlib import suppress
from time import monotonic

from ..warmbrowser import CdpError, get_warm


def inspect_print(html, selector, sources=None):
    browser = get_warm()
    with browser._lock:
        if not browser.alive():
            browser.start()
        ws = browser._ws
        if ws is None:
            raise CdpError("Chromium inspection is unavailable.")
        deadline = monotonic() + 15
        target = ws.call("Target.createTarget", {"url": "about:blank"}, deadline=deadline)["targetId"]
        session = None
        try:
            session = ws.call("Target.attachToTarget", {"targetId": target, "flatten": True},
                              deadline=deadline)["sessionId"]

            def call(method, **params):
                return ws.call(method, params, session=session, deadline=deadline)

            call("Emulation.setScriptExecutionDisabled", value=True)
            call("Emulation.setEmulatedMedia", media="print")
            call("Network.enable")
            call("Network.setBlockedURLs", urls=["*"])
            call("DOM.enable")
            call("CSS.enable")
            frame = call("Page.getFrameTree")["frameTree"]["frame"]["id"]
            call("Page.setDocumentContent", frameId=frame, html=html)
            root = call("DOM.getDocument")["root"]["nodeId"]
            node = call("DOM.querySelector", nodeId=root, selector=selector)["nodeId"]
            if not node:
                raise ValueError("No matching element in this draft.")
            matched = call("CSS.getMatchedStylesForNode", nodeId=node)
            computed = call("CSS.getComputedStyleForNode", nodeId=node)["computedStyle"]
            layers = {}

            def visit(layer, prefix=""):
                name = ".".join(filter(None, (prefix, layer.get("name"))))
                if name:
                    layers[name] = layer["order"]
                for child in layer.get("subLayers", []):
                    visit(child, name)

            with suppress(CdpError):
                for child in call("CSS.getLayersForNode", nodeId=node)["rootLayer"].get("subLayers", []):
                    visit(child)
            return describe(matched, computed, layers, sources)
        finally:
            with suppress(CdpError, OSError):
                ws.call("Target.closeTarget", {"targetId": target}, deadline=monotonic() + 2)
            if session:
                ws.forget_session(session)


def reason(winner, other):
    if winner[0] != other[0]:
        return "!important beats a normal declaration"
    if winner[1] != other[1]:
        return "the style attribute takes priority at equal importance"
    if winner[2] != other[2]:
        return ("!important reverses layer order" if winner[0] else
                "later layers win and unlayered rules come last")
    if winner[3] != other[3]:
        return f"higher specificity {winner[3]} over {other[3]}"
    return "later in source order"


def describe(matched, computed, layers, sources=None):
    """Explain author declarations separately from Chromium's final computed values."""
    values = {item["name"]: item["value"] for item in computed}
    groups = defaultdict(list)
    plain = max(layers.values(), default=-1) + 1
    sources = sources or {}

    def add(style, depth, selector="", layer="", specificity=(0, 0, 0), order=0):
        for prop in style.get("cssProperties", []):
            if "range" not in prop or prop.get("disabled") or not prop.get("parsedOk", True):
                continue
            important = prop.get("important", False)
            rank = layers.get(layer, plain)
            line = prop["range"]["startLine"] + 1
            score = (important, not selector, -rank if important else rank, specificity, order,
                     line, prop["range"]["startColumn"])
            source = "style attribute"
            if selector:
                source = f"{selector} · line {line} · specificity {specificity}"
                if line in sources:
                    source += f" · {sources[line]}"
            for part in prop.get("longhandProperties") or [prop]:
                name = part["name"]
                origin = source if name == prop["name"] else source + f" · from {prop['name']}"
                groups[depth, name].append((score, origin, layer, part["value"]))

    for depth, entry in enumerate([matched, *matched.get("inherited", [])]):
        for order, match in enumerate(entry.get("matchedCSSRules", [])):
            rule = match["rule"]
            if rule["origin"] == "user-agent":
                continue
            selectors = rule["selectorList"]["selectors"]
            specs = [selectors[i].get("specificity", {}) for i in match["matchingSelectors"]]
            specificity = max((tuple(spec.get(k, 0) for k in "abc") for spec in specs), default=(0, 0, 0))
            layer = ".".join(item["text"] for item in reversed(rule.get("layers", [])))
            add(rule["style"], depth, rule["selectorList"]["text"], layer, specificity, order)
        add(entry.get("inlineStyle", {}), depth)
    output = ["Print media · Chromium draft · external resources disabled",
              "Layer order · " + (", ".join(sorted(layers, key=layers.get)) or "unlayered"),
              "Ranks compare author declarations on each element. Computed values include inheritance, "
              "browser defaults and variable resolution. Check paginated results in the PDF."]
    nearest = {}
    for (depth, name), entries in sorted(groups.items()):
        entries.sort(key=lambda row: row[0], reverse=True)
        winner = entries[0][0]
        output.append(f"\n{name} · computed on selection = {values.get(name, 'unavailable')}")
        explanation = reason(winner, entries[1][0]) if len(entries) > 1 else "only matching author declaration"
        if depth:
            if name in nearest:
                explanation += " · a closer element sets this property"
            elif name.startswith("--") or name.startswith("font-") or name in {
                    "color", "direction", "hyphens", "letter-spacing", "line-height", "text-align",
                    "text-indent", "visibility", "white-space", "word-break", "word-spacing"}:
                explanation += " · nearest ancestor setting this inherited property"
            else:
                explanation += " · applies to ancestor, check inheritance"
        nearest.setdefault(name, depth)
        output.append(f"Why · {explanation}")
        for i, (score, source, layer, value) in enumerate(entries):
            state = "overridden" if i else "highest priority"
            where = f"ancestor {depth}" if depth else "selection"
            output.append(f"{where} · {state} · {source} · {layer or 'unlayered'} · {value}"
                          + (" !important" if score[0] and "!important" not in value else "")
                          + (" · " + reason(winner, score) if i else ""))
            if not i:
                for variable in dict.fromkeys(re.findall(r"var\(\s*(--[\w-]+)", value)):
                    output.append(f"  {variable} on selection = {values.get(variable, 'unset or fallback')}")
    output.append("\nAll computed values")
    output.extend(f"{key} = {value}" for key, value in sorted(values.items()))
    return "\n".join(output)
