"""Item 116: multilingual edition studio — source/translations, glossary, TM and bundles."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

_SEPARATOR = re.compile(r"\n\s*\n")


def _hash(text):
    return hashlib.sha256(str(text).strip().encode("utf-8")).hexdigest()[:16]


def extract_segments(markdown):
    """Split Markdown into stable blocks (heading/paragraph/code/table) with ids/hashes."""
    text = str(markdown or "").replace("\r\n", "\n").strip()
    if not text:
        return []
    blocks = _SEPARATOR.split(text)
    segments = []
    counts = {}
    for block in blocks:
        block = block.strip("\n")
        if not block.strip():
            continue
        stripped = block.strip()
        if stripped.startswith("```"):
            kind = "code"
            label = "code"
        elif stripped.startswith("#"):
            kind = "heading"
            label = stripped.lstrip("#").strip()
        elif "\n|" in stripped or stripped.startswith("|"):
            kind = "table"
            label = stripped.splitlines()[0][:60]
        else:
            kind = "paragraph"
            label = stripped[:60]
        slug = kind
        count = counts.get(slug, 0)
        counts[slug] = count + 1
        segment_id = f"{slug}#{count}"
        segments.append(
            {"id": segment_id, "kind": kind, "label": label, "text": block, "hash": _hash(block)}
        )
    return segments


def _state_path(root):
    return Path(root) / ".mdprint-edition.json"


def read_state(root):
    path = _state_path(root)
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except (OSError, json.JSONDecodeError) as error:
            data = {'read_error': str(error)}
    return {"languages": {}, "translation_memory": {}}


def write_state(root, state):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    _state_path(root).write_text(
        json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return _state_path(root)


def translation_memory(markdown, language=""):
    segments = extract_segments(markdown)
    return {
        segment["hash"]: {"text": segment["text"], "language": language, "id": segment["id"]}
        for segment in segments
    }


class EditionStudio:
    """Manage a source document plus per-language translations and bundles."""

    def __init__(self, root, source, languages=None, glossary=None):
        self.root = Path(root)
        self.source = Path(source)
        self.languages = dict(languages or {})
        self.glossary = dict(glossary or {})
        self._segments_cache = None
        self.state = read_state(self.root)

    def source_segments(self):
        if (
            self._segments_cache is None
            or getattr(self, "_source_mtime", None) != self.source.stat().st_mtime
        ):
            self._segments_cache = extract_segments(self.source.read_text(encoding="utf-8"))
            self._source_mtime = self.source.stat().st_mtime
        return [dict(item) for item in self._segments_cache]

    def language_path(self, language):
        if language in self.languages:
            return Path(self.languages[language])
        return self.source.with_name(f"{self.source.stem}.{language}{self.source.suffix or '.md'}")

    def translation_segments(self, language):
        path = self.language_path(language)
        if not path.is_file():
            return []
        return extract_segments(path.read_text(encoding="utf-8"))

    def status(self, language=None):
        """Return badges (translated/stale/missing) per segment and language."""
        source_segments = self.source_segments()
        source_by_id = {segment["id"]: segment for segment in source_segments}
        states = self.state.setdefault("languages", {})
        requested = (
            [language]
            if language
            else list(self.languages)
            or sorted(k for k in states if k not in {"translation_memory"})
        )
        report = {}
        for lang in requested:
            path = self.language_path(lang)
            stored = states.get(lang, {})
            known = stored.get("segments", {}) if isinstance(stored, dict) else {}
            target_segments = self.translation_segments(lang)
            if not target_segments:
                report[lang] = {
                    "language": lang,
                    "path": str(path),
                    "exists": path.is_file(),
                    "badge": "missing",
                    "translated": 0,
                    "stale": 0,
                    "missing": len(source_segments),
                    "extra": 0,
                    "segments": [
                        {"id": s["id"], "source_hash": s["hash"], "status": "missing"}
                        for s in source_segments
                    ],
                }
                continue
            target_by_id = {segment["id"]: segment for segment in target_segments}
            rows = []
            counts = {"translated": 0, "stale": 0, "missing": 0}
            for source in source_segments:
                target = target_by_id.get(source["id"])
                if target is None:
                    status = "missing"
                elif source["id"] in known and known[source["id"]] != source["hash"]:
                    status = "stale"
                elif source["id"] in known and known[source["id"]] == source["hash"]:
                    status = "translated"
                else:
                    # No recorded baseline: segments are untracked until state is recorded.
                    status = (
                        "stale"
                        if path.stat().st_mtime < self.source.stat().st_mtime
                        else "translated"
                    )
                counts[status] += 1
                rows.append(
                    {
                        "id": source["id"],
                        "source_hash": source["hash"],
                        "target_hash": target["hash"] if target else "",
                        "status": status,
                    }
                )
            extra = len([seg for seg in target_segments if seg["id"] not in source_by_id])
            if counts["missing"] == len(source_segments):
                badge = "missing"
            elif counts["stale"] or counts["missing"]:
                badge = "needs_attention"
            else:
                badge = "up_to_date"
            report[lang] = {
                "language": lang,
                "path": str(path),
                "exists": True,
                "badge": badge,
                **counts,
                "extra": extra,
                "segments": rows,
            }
        return report

    def update_state(self, language=None, translation_text=None):
        """Record source hashes as the translation baseline and update translation memory."""
        source_segments = self.source_segments()
        langs = [language] if language else list(self.languages)
        for lang in langs:
            path = self.language_path(lang)
            target_text = (
                translation_text
                if (translation_text is not None and lang == language)
                else (path.read_text(encoding="utf-8") if path.is_file() else "")
            )
            target_segments = extract_segments(target_text) if target_text else []
            target_by_id = {segment["id"]: segment for segment in target_segments}
            segments = {
                source["id"]: source["hash"]
                for source in source_segments
                if source["id"] in target_by_id
            }
            self.state.setdefault("languages", {})[lang] = {
                "source": str(self.source),
                "source_hash": _hash(self.source.read_text(encoding="utf-8")),
                "segments": segments,
            }
            if target_text:
                self.state.setdefault("translation_memory", {}).setdefault(lang, {}).update(
                    translation_memory(target_text, lang)
                )
        write_state(self.root, self.state)
        return self.state

    def save_translation(self, language, text):
        path = self.language_path(language)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        self.languages.setdefault(language, str(path))
        self.update_state(language, translation_text=text)
        return path

    def suggest(self, source_text, language):
        """Return exact/partial translation-memory matches for an untranslated snippet."""
        memory = self.state.setdefault("translation_memory", {}).get(language, {})
        exact = memory.get(_hash(source_text))
        if exact:
            return {"match": "exact", "target": exact["text"]}
        stripped = str(source_text).strip()
        for entry in memory.values():
            if stripped and (stripped in entry["text"] or entry["text"] in stripped):
                return {"match": "partial", "target": entry["text"]}
        return {"match": "none", "target": ""}

    def glossary_warnings(self, language):
        """Check that glossary target terms appear when their source term occurs."""
        if not self.glossary:
            return []
        path = self.language_path(language)
        if not path.is_file():
            return [
                {
                    "term": term,
                    "target": self.target_term(target),
                    "reason": "translation file missing",
                }
                for term, target in self.glossary.items()
                if isinstance(target, dict) and self.source.read_text(encoding="utf-8").count(term)
            ]
        source = self.source.read_text(encoding="utf-8")
        target_text = path.read_text(encoding="utf-8")
        warnings = []
        for term, mapping in self.glossary.items():
            expected = mapping.get(language, "") if isinstance(mapping, dict) else ""
            if source.count(term) and expected and expected not in target_text:
                warnings.append(
                    {
                        "term": term,
                        "target": expected,
                        "source_count": source.count(term),
                        "reason": "glossary target term missing in translation",
                    }
                )
        return warnings

    def target_term(self, mapping, language=None):
        if isinstance(mapping, dict):
            return mapping.get(language, "")
        return str(mapping or "")

    def build_bundles(self, language=None, output_dir=None):
        """Write bilingual and per-language Markdown editions plus a manifest."""
        output = Path(output_dir) if output_dir else self.root / "editions"
        output.mkdir(parents=True, exist_ok=True)
        source_segments = self.source_segments()
        source_heading = (
            source_segments[0]["label"]
            if source_segments and source_segments[0]["kind"] == "heading"
            else self.source.stem
        )
        langs = [language] if language else list(self.languages)
        written = []
        bilingual_lines = [f"# {source_heading}", ""]
        for source in source_segments:
            bilingual_lines += [source["text"], ""]
            for lang in langs:
                target_by_id = {
                    segment["id"]: segment for segment in self.translation_segments(lang)
                }
                target = target_by_id.get(source["id"])
                bilingual_lines += [
                    f"> **[{lang}]** " + (target["text"] if target else "_[missing translation]_"),
                    "",
                ]
            bilingual_lines += ["---", ""]
        bilingual_path = output / f"{self.source.stem}-bilingual.md"
        bilingual_path.write_text("\n".join(bilingual_lines).rstrip() + "\n", encoding="utf-8")
        written.append(str(bilingual_path))
        for lang in langs:
            target_segments = self.translation_segments(lang)
            target_by_id = {segment["id"]: segment for segment in target_segments}
            lines = []
            if target_segments:
                lines.append(
                    target_segments[0]["text"]
                    if target_segments[0]["kind"] == "heading"
                    else f"# {source_heading} ({lang})"
                )
                lines.append("")
                for source in source_segments:
                    target = target_by_id.get(source["id"])
                    if target:
                        lines += [target["text"], ""]
                extras = [
                    seg
                    for seg in target_segments
                    if seg["id"].split("#")[0]
                    not in {s["id"].split("#")[0] for s in source_segments}
                ]
                for extra in extras:
                    lines += [extra["text"], ""]
            else:
                lines += [f"# {source_heading} ({lang})", "", "_Translation missing._", ""]
            path = output / f"{self.source.stem}.{lang}.md"
            path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
            written.append(str(path))
        manifest_path = output / "edition.json"
        manifest = {
            "source": str(self.source),
            "title": source_heading,
            "languages": langs,
            "files": written,
            "status": self.status(),
            "glossary_warnings": {lang: self.glossary_warnings(lang) for lang in langs},
        }
        manifest_path.write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        written.append(str(manifest_path))
        return {"files": written, "manifest": str(manifest_path), "manifest_data": manifest}


__all__ = ["EditionStudio", "extract_segments", "read_state", "translation_memory", "write_state"]
