"""Named job templates with inheritable variants, merge and three-way diff.

Storage is a versioned JSON file (``MDPRINT_TEMPLATES`` overrides the path, else
``<config>/templates.json``).  A template is a base ``Job`` plus named variants;
each variant stores a ``JobDiff`` relative to its parent variant (or the template
base), so variants can inherit and be merged without duplicating whole jobs.
"""
from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .job_ops import JobDiff, MergeConflict
from .spec import Job

TEMPLATE_STORE_VERSION = 1


def templates_path() -> Path:
    override = os.environ.get("MDPRINT_TEMPLATES")
    if override:
        return Path(override).expanduser()
    from . import paths
    return paths.config_dir() / "templates.json"


@dataclass
class JobTemplate:
    name: str
    job: Job
    variants: dict[str, dict] = field(default_factory=dict)

    def variant_names(self) -> list[str]:
        return sorted(self.variants)

    def _parent_diff(self, name: str) -> tuple[str, JobDiff]:
        data = self.variants[name]
        return str(data.get("based_on", "")), JobDiff.from_dict(data.get("changes", {}))

    def resolve(self, variant: str = "") -> Job:
        """Resolve the base job or a variant (following ``based_on`` inheritance)."""
        if not variant:
            return self.job.clone()
        seen: list[str] = []
        name = variant
        chain: list[tuple[str, JobDiff]] = []
        while name:
            if name in seen:
                raise ValueError(f"Variant inheritance cycle: {' → '.join(seen + [name])}")
            if name not in self.variants:
                raise KeyError(f"Unknown variant {name!r} on template {self.name!r}")
            seen.append(name)
            parent, diff = self._parent_diff(name)
            chain.append((name, diff))
            name = parent
        job = self.job.clone()
        for _name, diff in reversed(chain):
            job = job.apply_patch(diff)
        return job

    def set_variant(self, name: str, job: Job, *, based_on: str = "") -> "JobTemplate":
        """Store *job* as a variant; its diff is relative to *based_on* (or the base)."""
        parent_job = self.resolve(based_on) if based_on else self.job
        self.variants[name] = {
            "based_on": based_on,
            "changes": parent_job.diff(job).to_dict(),
        }
        return self

    def remove_variant(self, name: str) -> "JobTemplate":
        if name not in self.variants:
            raise KeyError(f"Unknown variant {name!r}")
        dependents = [key for key, data in self.variants.items()
                      if str(data.get("based_on", "")) == name]
        if dependents:
            raise ValueError(f"Variant {name!r} is inherited by: {', '.join(sorted(dependents))}")
        self.variants.pop(name)
        return self

    def merge_variants(self, base_variant: str, left_variant: str, right_variant: str, *,
                       name: str, prefer: str = "other") -> Job:
        """Three-way merge of two variants over *base_variant*, stored as *name*."""
        base = self.resolve(base_variant)
        left = self.resolve(left_variant)
        right = self.resolve(right_variant)
        merged = left.merge(right, base=base, prefer=prefer)
        self.set_variant(name, merged, based_on=base_variant)
        return merged

    def three_way_diff(self, left_variant: str, right_variant: str, *,
                       base_variant: str = "") -> dict:
        """Summarise changes and conflicts between two variants over a base."""
        base = self.resolve(base_variant)
        left = self.resolve(left_variant)
        right = self.resolve(right_variant)
        left_diff = base.diff(left)
        right_diff = base.diff(right)
        left_by_path = {change.path: change for change in left_diff}
        right_by_path = {change.path: change for change in right_diff}
        conflicts = sorted(
            path for path in set(left_by_path) & set(right_by_path)
            if left_by_path[path].new != right_by_path[path].new
        )
        return {
            "base": base_variant,
            "left": left_variant,
            "right": right_variant,
            "left_changes": left_diff.paths(),
            "right_changes": right_diff.paths(),
            "conflicts": conflicts,
            "diff": left_diff.to_dict(),
        }

    def to_dict(self) -> dict:
        return {
            "job": self.job.to_dict(),
            "variants": {name: {"based_on": data.get("based_on", ""),
                                "changes": data.get("changes", {"changes": []})}
                         for name, data in sorted(self.variants.items())},
        }

    @classmethod
    def from_dict(cls, name: str, data: dict) -> "JobTemplate":
        job = Job.from_dict(data.get("job") or {})
        variants = {}
        for variant_name, variant in (data.get("variants") or {}).items():
            variants[str(variant_name)] = {
                "based_on": str(variant.get("based_on", "")),
                "changes": JobDiff.from_dict(variant.get("changes", {})).to_dict(),
            }
        return cls(name=name, job=job, variants=variants)


def load_store() -> dict:
    path = templates_path()
    if not path.is_file():
        return {"version": TEMPLATE_STORE_VERSION, "templates": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not read templates from {path}: {exc}") from exc
    return {"version": int(data.get("version", TEMPLATE_STORE_VERSION)),
            "templates": dict(data.get("templates") or {})}


def save_store(data: dict) -> Path:
    path = templates_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps({"version": TEMPLATE_STORE_VERSION, "templates": data.get("templates", {})},
                         indent=2, ensure_ascii=False)
    fd, temp_name = tempfile.mkstemp(prefix="templates-", suffix=".json", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
        os.replace(temp_name, path)
    except OSError:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise
    return path


def list_templates() -> list[str]:
    return sorted(load_store()["templates"])


def get_template(name: str) -> JobTemplate:
    store = load_store()
    if name not in store["templates"]:
        raise KeyError(f"Unknown template {name!r}: {', '.join(list_templates())}")
    return JobTemplate.from_dict(name, store["templates"][name])


def save_template(template: JobTemplate) -> Path:
    store = load_store()
    store["templates"][template.name] = template.to_dict()
    return save_store(store)


def delete_template(name: str) -> None:
    store = load_store()
    if name not in store["templates"]:
        raise KeyError(f"Unknown template {name!r}")
    store["templates"].pop(name)
    save_store(store)


def apply_template(name: str, variant: str = "", job: Job | None = None) -> Job:
    """Return the resolved template/variant, optionally applied over *job*."""
    resolved = get_template(name).resolve(variant)
    if job is None:
        return resolved
    return job.merge(resolved)


__all__ = [
    "JobTemplate", "MergeConflict", "TEMPLATE_STORE_VERSION", "apply_template",
    "delete_template", "get_template", "list_templates", "load_store", "save_store",
    "save_template", "templates_path",
]
