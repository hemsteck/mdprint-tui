"""Structured findings and fix actions for the style doctor (Qt-free)."""
from __future__ import annotations

from dataclasses import dataclass, field

SEVERITIES = ("error", "warning", "info")


@dataclass(frozen=True)
class Finding:
    """One style-doctor finding with a stable code and optional safe fix."""

    code: str
    severity: str
    layer: str
    message: str
    line: int = 1
    column: int = 1
    group: str = ""
    variable: str = ""
    fix: dict | None = None

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "severity": self.severity,
            "layer": self.layer,
            "line": int(self.line),
            "column": int(self.column),
            "group": self.group,
            "variable": self.variable,
            "message": self.message,
            "fix": dict(self.fix) if self.fix else None,
        }


@dataclass(frozen=True)
class Report:
    findings: tuple[Finding, ...] = field(default_factory=tuple)
    html_checked: bool = False

    def count(self, severity: str | None = None) -> int:
        if severity is None:
            return len(self.findings)
        return sum(1 for item in self.findings if item.severity == severity)

    @property
    def ok(self) -> bool:
        return self.count("error") == 0

    def summary(self) -> dict:
        by_code: dict[str, int] = {}
        by_severity: dict[str, int] = {name: 0 for name in SEVERITIES}
        for item in self.findings:
            by_code[item.code] = by_code.get(item.code, 0) + 1
            by_severity[item.severity] = by_severity.get(item.severity, 0) + 1
        return {
            "findings": len(self.findings),
            "by_severity": by_severity,
            "by_code": by_code,
            "html_checked": self.html_checked,
        }

    def to_dict(self) -> dict:
        return {
            "version": 1,
            "findings": [item.to_dict() for item in self.findings],
            "summary": self.summary(),
        }


def make_finding(code: str, severity: str, layer: str, message: str, *,
                 line: int = 1, column: int = 1, group: str = "",
                 variable: str = "", fix: dict | None = None) -> Finding:
    if severity not in SEVERITIES:
        raise ValueError(f"unknown severity {severity!r}")
    return Finding(code=code, severity=severity, layer=layer, message=message,
                   line=max(1, int(line)), column=max(1, int(column)), group=group,
                   variable=variable, fix=fix)
