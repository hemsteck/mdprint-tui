"""Mode-preset lookup helpers extracted from spec.py; spec re-exports them."""
from __future__ import annotations

from .spec import MODE_PRESETS, PRESET_KIND, Job


def preset_names() -> list[str]:
    return sorted(MODE_PRESETS)


def preset(name: str) -> Job:
    if name not in MODE_PRESETS:
        raise KeyError(f"unknown preset {name!r}: {', '.join(preset_names())}")
    job = Job.from_dict(MODE_PRESETS[name].to_dict())
    job.__dict__["_preset_kind"] = PRESET_KIND[name]
    return job
