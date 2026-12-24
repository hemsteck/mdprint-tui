"""Import/export job settings as TOML, YAML or INI (in addition to job JSON).

The exported document is the sparse difference from a fresh ``Job()`` so it stays
readable like a preset; importing applies those values onto a base job (default:
a fresh ``Job()``).  TOML uses the standard library ``tomllib`` for reading and a
small writer; YAML is a built-in flat/nested subset writer/reader (no PyYAML
dependency); INI stores JSON-encoded values under one ``[settings]`` section.
"""
from __future__ import annotations

import configparser
import json
import re
from pathlib import Path

import tomllib

from . import fields
from .job_ops import Change, _join, _segments, apply_job_patch
from .spec import Job

_FORMATS = {"toml", "yaml", "yml", "ini"}
_TOML_BARE = re.compile(r"^[A-Za-z0-9_-]+$")


def _detect_format(path: str | Path, fmt: str | None = None) -> str:
    name = (fmt or Path(path).suffix.lstrip(".")).lower()
    if name == "yml":
        name = "yaml"
    if name not in _FORMATS:
        raise ValueError(f"Unsupported settings format {name!r}; use toml, yaml or ini")
    return name


def _flatten(data: dict, prefix: str = "") -> dict:
    flat: dict = {}
    for key, value in (data or {}).items():
        path = _join(prefix, str(key))
        if isinstance(value, dict):
            flat.update(_flatten(value, path))
        else:
            flat[path] = value
    return flat


def _unflatten(flat: dict) -> dict:
    root: dict = {}
    for path, value in flat.items():
        segments = _segments(path)
        current = root
        for segment in segments[:-1]:
            child = current.get(segment)
            if not isinstance(child, dict):
                child = {}
                current[segment] = child
            current = child
        current[segments[-1]] = value
    return root


def _toml_key(key: str) -> str:
    return key if _TOML_BARE.match(key) else json.dumps(key, ensure_ascii=False)


def _toml_scalar(value) -> str:
    if value is None:
        return '""'
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(_toml_scalar(item) for item in value) + "]"
    if isinstance(value, dict):
        return "{" + ", ".join(f"{_toml_key(str(k))} = {_toml_scalar(v)}" for k, v in value.items()) + "}"
    return json.dumps(str(value), ensure_ascii=False)


def _toml_dump(nested: dict) -> str:
    lines: list[str] = []

    def emit(mapping: dict, prefix: list[str]) -> None:
        scalars = [(k, v) for k, v in mapping.items() if not isinstance(v, dict)]
        tables = [(k, v) for k, v in mapping.items() if isinstance(v, dict)]
        if prefix:
            lines.append("[" + ".".join(_toml_key(part) for part in prefix) + "]")
        for key, value in scalars:
            lines.append(f"{_toml_key(str(key))} = {_toml_scalar(value)}")
        if prefix and (scalars or not tables):
            lines.append("")
        for key, value in tables:
            emit(value, [*prefix, str(key)])

    emit(nested, [])
    return "\n".join(lines).rstrip() + "\n"


def _yaml_key(key: str) -> str:
    return key if _TOML_BARE.match(key) else json.dumps(key, ensure_ascii=False)


def _yaml_scalar(value) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(_yaml_scalar(item) for item in value) + "]"
    if isinstance(value, dict):
        return "{" + ", ".join(f"{_yaml_key(str(k))}: {_yaml_scalar(v)}" for k, v in value.items()) + "}"
    return json.dumps(str(value), ensure_ascii=False)


def _yaml_dump(nested: dict, indent: int = 0) -> str:
    lines: list[str] = []
    pad = " " * indent
    for key, value in nested.items():
        if isinstance(value, dict) and value:
            lines.append(f"{pad}{_yaml_key(str(key))}:")
            lines.extend(_yaml_dump(value, indent + 2).splitlines())
        elif isinstance(value, dict):
            lines.append(f"{pad}{_yaml_key(str(key))}: {{}}")
        else:
            lines.append(f"{pad}{_yaml_key(str(key))}: {_yaml_scalar(value)}")
    return "\n".join(lines)


def _yaml_parse_scalar(text: str):
    raw = text.strip()
    if not raw or raw in ("null", "~", "Null", "NULL"):
        return None
    if raw.lower() in ("true", "false"):
        return raw.lower() == "true"
    if raw.startswith(('"', "'", "[", "{")):
        if raw.startswith("{") and not raw.startswith('{"'):
            # simple inline map {a: 1} (keys may be bare)
            inner = raw[1:-1].strip()
            if not inner:
                return {}
            result = {}
            for part in inner.split(","):
                key, _, val = part.partition(":")
                result[key.strip().strip("\"'")] = _yaml_parse_scalar(val)
            return result
        if raw.startswith("[") and not raw.startswith('["'):
            inner = raw[1:-1].strip()
            if not inner:
                return []
            # split respecting quoted strings
            items, current, quoted = [], [], None
            for char in inner:
                if quoted:
                    current.append(char)
                    if char == quoted:
                        quoted = None
                elif char in "\"'":
                    quoted = char
                    current.append(char)
                elif char == ",":
                    items.append("".join(current).strip())
                    current = []
                else:
                    current.append(char)
            if "".join(current).strip():
                items.append("".join(current).strip())
            return [_yaml_parse_scalar(item) for item in items]
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "\"'":
                return raw[1:-1]
            return raw
    try:
        if re.fullmatch(r"[-+]?\d+", raw):
            return int(raw)
        if re.fullmatch(r"[-+]?\d*\.\d+(?:[eE][-+]?\d+)?", raw):
            return float(raw)
    except ValueError:
        pass
    return raw


def _split_yaml_mapping(content: str) -> tuple[str, str]:
    """Split ``key: value`` at the first colon outside quotes."""
    quoted = None
    escaped = False
    for index, char in enumerate(content):
        if escaped:
            escaped = False
            continue
        if quoted:
            if char == "\\" and quoted == '"':
                escaped = True
            elif char == quoted:
                quoted = None
            continue
        if char in "\"'":
            quoted = char
        elif char == ":":
            return content[:index], content[index + 1:]
    raise ValueError(f"Expected 'key: value' near: {content!r}")


def _yaml_parse(text: str) -> dict:
    lines = []
    for raw_line in text.splitlines():
        if not raw_line.strip() or raw_line.lstrip().startswith("#"):
            continue
        indent = len(raw_line) - len(raw_line.lstrip(" "))
        lines.append((indent, raw_line.strip()))

    def parse_block(index: int, indent: int):
        mapping: dict = {}
        while index < len(lines):
            current_indent, content = lines[index]
            if current_indent < indent:
                break
            if current_indent > indent:
                raise ValueError(f"Unexpected YAML indentation near: {content!r}")
            raw_key, raw_value = _split_yaml_mapping(content)
            key_text = raw_key.strip()
            if key_text.startswith(('"', "'")):
                try:
                    key = json.loads(key_text)
                except json.JSONDecodeError:
                    key = key_text.strip("\"'")
            else:
                key = key_text
            value_text = raw_value.strip()
            index += 1
            if value_text == "":
                if index < len(lines) and lines[index][0] > indent:
                    value, index = parse_block(index, lines[index][0])
                else:
                    value = {}
            else:
                value = _yaml_parse_scalar(value_text)
            mapping[key] = value
        return mapping, index

    result, _ = parse_block(0, lines[0][0] if lines else 0)
    return result


def _coerce_value(path: str, value):
    token = fields.FIELDS_BY_KEY.get(path)
    if value == "" and token is not None and token.kind in ("int", "float", "slider"):
        return None
    if value == "" and path == "content.margins_mm":
        return None
    return value


def export_settings(job: Job, fmt: str = "toml") -> str:
    """Serialize the sparse job settings diff in the requested format."""
    fmt = "yaml" if fmt == "yml" else fmt
    if fmt not in ("toml", "yaml", "ini"):
        raise ValueError(f"Unsupported settings format {fmt!r}; use toml, yaml or ini")
    diff = Job().diff(job)
    flat = {change.path: change.new for change in diff.changes if change.new_present}
    if fmt == "ini":
        parser = configparser.ConfigParser(delimiters=("=",), interpolation=None, strict=False)
        parser.optionxform = str
        parser["settings"] = {path: json.dumps(value, ensure_ascii=False) for path, value in flat.items()}
        from io import StringIO
        buffer = StringIO()
        parser.write(buffer)
        return buffer.getvalue()
    nested = _unflatten(flat)
    return _toml_dump(nested) if fmt == "toml" else _yaml_dump(nested) + "\n"


def import_settings(text: str, fmt: str = "toml", base: Job | None = None) -> Job:
    """Apply settings from TOML/YAML/INI text onto a base job (default a fresh Job)."""
    fmt = "yaml" if fmt == "yml" else fmt
    if fmt == "toml":
        flat = _flatten(tomllib.loads(text))
    elif fmt == "yaml":
        flat = _flatten(_yaml_parse(text))
    elif fmt == "ini":
        parser = configparser.ConfigParser(delimiters=("=",), interpolation=None, strict=False)
        parser.optionxform = str
        parser.read_string(text)
        if "settings" not in parser:
            raise ValueError("INI settings file must contain a [settings] section.")
        flat = {key: json.loads(value) for key, value in parser["settings"].items()}
    else:
        raise ValueError(f"Unsupported settings format {fmt!r}; use toml, yaml or ini")
    changes = tuple(Change(path, None, _coerce_value(path, value), False, True)
                    for path, value in flat.items())
    return apply_job_patch(base if base is not None else Job(), changes)


def export_settings_file(job: Job, path: str | Path, fmt: str | None = None) -> Path:
    target = Path(path)
    chosen = _detect_format(target, fmt)
    target.write_text(export_settings(job, chosen), encoding="utf-8")
    return target


def import_settings_file(path: str | Path, base: Job | None = None, fmt: str | None = None) -> Job:
    source = Path(path)
    chosen = _detect_format(source, fmt)
    return import_settings(source.read_text(encoding="utf-8"), chosen, base=base)
