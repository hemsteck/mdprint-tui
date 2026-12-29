"""Print preflight on a finished PDF: is every font embedded, is every image sharp enough?

A PDF can look right in the viewer and still be wrong at the print shop, for the two reasons
the viewer hides.

*A font that is not embedded.*  The RIP substitutes a face it happens to have, and the page
is then set in a typeface nobody designed it with — which is why most print shops reject the
file outright (PDF/X requires every font to be embedded).

*An image placed far larger than it has pixels for.*  A 50 px picture drawn 120 mm wide is
~11 dpi; the press prints the pixels it has, not the ones the layout asked for, and the
softness is visible on the sheet.

Both are properties of the **finished PDF** — after the imposition has scaled every page into
its cell — so this module reads that file, never the Markdown.  `mdprint preflight FILE.pdf`
prints the report; `pipeline` runs the same two checks at the end of every build and appends
the findings to the build's warnings, because that is the moment a print problem is cheapest
to see.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf as fitz

__all__ = [
    "IMAGE_DPI_FAIL",
    "IMAGE_DPI_WARN",
    "BUILD_WARNING_MAX",
    "PROFILES",
    "Profile",
    "ProfileFinding",
    "ProfileResult",
    "profile",
    "evaluate",
    "profile_text",
    "STANDARD_14",
    "READ_ERRORS",
    "Stack",
    "Face",
    "Placement",
    "Report",
    "face_name",
    "dpi",
    "is_embedded",
    "stacks_from_vars",
    "catalogue_stacks",
    "attribute",
    "read",
    "report_text",
    "build_warnings",
]

#: Effective resolution below which an image is reported.  A picture prepared for print is
#: normally 2400 px across an A4 width, i.e. ~300 dpi, and down to 300 dpi the print shows
#: every detail the file has.  Between 300 and 200 dpi the loss is invisible in a proof and at
#: reading distance; below 200 dpi the softness is visible on the sheet, so that is the line
#: where a build speaks up.
IMAGE_DPI_WARN = 200.0
#: Below this an image is a defect rather than a note: the pixels are simply not there, and no
#: printing process hides it (a 50 px logo across a 120 mm column prints at ~11 dpi).
IMAGE_DPI_FAIL = 100.0
#: How many findings one build may print.  A photo book can have a hundred soft images; a
#: build that lists them all buries the rest of its output, and `mdprint preflight` is the
#: place to read the full list.
BUILD_WARNING_MAX = 8

#: The fourteen faces every PDF reader must provide itself.  MuPDF writes them by name and
#: never embeds them, so they are "not embedded" in the strict sense — a PDF/X workflow
#: rejects them — but every RIP already has the glyphs, which makes them a warning, not the
#: hard defect a genuinely missing font program is.
STANDARD_14 = frozenset({
    "Helvetica", "Helvetica-Bold", "Helvetica-Oblique", "Helvetica-BoldOblique",
    "Times-Roman", "Times-Bold", "Times-Italic", "Times-BoldItalic",
    "Courier", "Courier-Bold", "Courier-Oblique", "Courier-BoldOblique",
    "Symbol", "ZapfDingbats",
})

#: The only exceptions preflight is allowed to swallow: PyMuPDF's own failures on a PDF it
#: cannot read (its whole error family derives from RuntimeError, plus the ValueError/OSError
#: the wrappers raise for a bad path or a truncated file).  Anything else is a bug in this
#: module and must stay visible instead of turning into a reassuring "no findings".
READ_ERRORS = (fitz.FileDataError, fitz.EmptyFileError, RuntimeError, ValueError, OSError)

_SUBSET = re.compile(r"^[A-Z]{6}\+")          # the tag a subset font program carries
_ALNUM = re.compile(r"[^0-9a-z]+")


# --------------------------------------------------------------------------- profiles
@dataclass(frozen=True)
class Profile:
    """A named print-preflight policy: which findings block and which only warn."""

    name: str
    label: str
    description: str
    font_policy: str = "block"            # non-embedded, non-standard font
    standard_font_policy: str = "warn"    # PDF base-14 faces (never embedded)
    image_warn_policy: str = "warn"       # image below warn_dpi
    image_floor_policy: str = "block"     # image below fail_dpi
    warn_dpi: float = IMAGE_DPI_WARN
    fail_dpi: float = IMAGE_DPI_FAIL
    stock_policy: str = "allow"            # inconsistent or missing page sizes
    marks_policy: str = "allow"            # known missing printer marks
    bleed_policy: str = "allow"            # measured bleed below required_bleed_mm
    content_policy: str = "allow"          # caller-supplied content issues
    required_bleed_mm: float = 0.0


PROFILES: dict[str, Profile] = {
    "office": Profile(
        "office", "Office / in-house",
        "Default print preflight: non-embedded fonts and images below 100 dpi block; "
        "PDF base-14 faces and images below 200 dpi warn; page-size and content issues warn.",
        stock_policy="warn", content_policy="warn"),
    "proof": Profile(
        "proof", "Proof only",
        "Review copy: every finding is a warning; nothing blocks except an unreadable PDF.",
        font_policy="warn", standard_font_policy="allow",
        image_warn_policy="warn", image_floor_policy="warn",
        stock_policy="warn", marks_policy="warn", bleed_policy="warn",
        content_policy="warn"),
    "print-shop": Profile(
        "print-shop", "Print shop",
        "Press handoff: every non-embedded font (including base-14) blocks; images "
        "below 200 dpi block and below 300 dpi warn; stock, marks, bleed and content "
        "issues warn.",
        font_policy="block", standard_font_policy="block",
        image_warn_policy="warn", image_floor_policy="block",
        warn_dpi=300.0, fail_dpi=200.0,
        stock_policy="warn", marks_policy="warn", bleed_policy="warn",
        content_policy="warn", required_bleed_mm=3.0),
    "large-format": Profile(
        "large-format", "Large format / banner",
        "Wide-format output: fonts block when missing; images below 72 dpi block and "
        "below 150 dpi warn; page-size and content issues warn.",
        standard_font_policy="warn", warn_dpi=150.0, fail_dpi=72.0,
        stock_policy="warn", content_policy="warn"),
}


def profile(name: str | None = "office") -> Profile:
    """Resolve a profile name (aliases: default/standard, press/shop, banner)."""
    key = (name or "office").strip().lower()
    aliases = {"default": "office", "standard": "office", "press": "print-shop",
               "shop": "print-shop", "banner": "large-format", "":"office"}
    key = aliases.get(key, key)
    if key not in PROFILES:
        raise KeyError(f"Unknown preflight profile {name!r}: {', '.join(sorted(PROFILES))}")
    return PROFILES[key]


@dataclass(frozen=True)
class ProfileFinding:
    """One finding after a profile policy has been applied."""

    code: str
    severity: str               # "block" or "warn"
    message: str
    face: str = ""
    page: int | None = None
    key: str = ""
    hint: str = ""

    def as_dict(self) -> dict:
        return {"code": self.code, "severity": self.severity,
                "message": self.message, "face": self.face,
                "page": self.page, "key": self.key, "hint": self.hint}


@dataclass
class ProfileResult:
    """The outcome of evaluating a preflight report against a named profile."""

    profile: Profile
    path: str
    pages: int = 0
    findings: list[ProfileFinding] = field(default_factory=list)
    error: str = ""

    @property
    def blocked(self) -> list[ProfileFinding]:
        return [f for f in self.findings if f.severity == "block"]

    @property
    def warnings(self) -> list[ProfileFinding]:
        return [f for f in self.findings if f.severity == "warn"]

    @property
    def ok(self) -> bool:
        return not self.error and not self.blocked

    def as_dict(self) -> dict:
        return {
            "profile": self.profile.name, "label": self.profile.label,
            "description": self.profile.description,
            "path": self.path, "pages": self.pages, "error": self.error,
            "ok": self.ok,
            "blocked": len(self.blocked), "warnings": len(self.warnings),
            "findings": [finding.as_dict() for finding in self.findings],
            "policy": {
                "font": self.profile.font_policy,
                "standard_14": self.profile.standard_font_policy,
                "image_below_warn": self.profile.image_warn_policy,
                "image_below_floor": self.profile.image_floor_policy,
                "warn_dpi": self.profile.warn_dpi,
                "fail_dpi": self.profile.fail_dpi,
                "stock": self.profile.stock_policy,
                "marks": self.profile.marks_policy,
                "bleed": self.profile.bleed_policy,
                "content": self.profile.content_policy,
                "required_bleed_mm": self.profile.required_bleed_mm,
            },
            "rules": {
                "font.not-embedded": self.profile.font_policy,
                "font.standard-14": self.profile.standard_font_policy,
                "image.low-dpi": self.profile.image_warn_policy,
                "image.below-floor": self.profile.image_floor_policy,
                "stock.page-size": self.profile.stock_policy,
                "marks.missing": self.profile.marks_policy,
                "bleed.minimum": self.profile.bleed_policy,
                "content.issue": self.profile.content_policy,
            },
        }


def _finding(code: str, policy: str, message: str, **extra) -> ProfileFinding | None:
    if policy == "allow":
        return None
    severity = "block" if policy == "block" else "warn"
    return ProfileFinding(code=code, severity=severity, message=message, **extra)


def evaluate(report: "Report", profile_name: str | None = "office") -> ProfileResult:
    """Apply a named policy to a finished-PDF report (stable rule codes)."""
    chosen = profile_name if isinstance(profile_name, Profile) else profile(profile_name)
    result = ProfileResult(profile=chosen, path=report.path, pages=report.pages,
                           error=report.error)
    if report.error:
        result.findings.append(ProfileFinding(
            "pdf.unreadable", "block", f"cannot be checked: {report.error}",
            hint="Check that the file is a readable PDF before printing."))
        return result
    for face in report.faces:
        if face.embedded:
            continue
        if face.standard:
            found = _finding(
                "font.standard-14", chosen.standard_font_policy, font_line(face),
                face=face.name, page=(face.pages[0] if face.pages else None),
                key="content.body_font",
                hint="PDF base-14 faces are not embedded; some print shops reject them.")
        else:
            found = _finding(
                "font.not-embedded", chosen.font_policy, font_line(face),
                face=face.name, page=(face.pages[0] if face.pages else None),
                key="content.body_font",
                hint="Embed the font or choose an installed family before printing.")
        if found is not None:
            result.findings.append(found)
    for placement in report.placements:
        if placement.dpi >= chosen.warn_dpi:
            continue
        if placement.dpi < chosen.fail_dpi:
            code, policy = "image.below-floor", chosen.image_floor_policy
        else:
            code, policy = "image.low-dpi", chosen.image_warn_policy
        found = _finding(
            code, policy,
            image_line(placement, warn=chosen.warn_dpi, fail=chosen.fail_dpi),
            page=placement.page, key="content.image_scale",
            hint=f"Use a larger image or scale it down to at least {chosen.warn_dpi:.0f} dpi.")
        if found is not None:
            result.findings.append(found)
    if report.media_mm:
        rounded = {(round(w, 1), round(h, 1)) for w, h in report.media_mm}
        if not any(w > 0 and h > 0 for w, h in rounded):
            found = _finding("stock.page-size", chosen.stock_policy,
                             "PDF page size is empty or invalid.",
                             key="sheet.paper",
                             hint="Render with a valid paper size/stock before printing.")
        elif len(rounded) > 1:
            sizes = ", ".join(f"{w:.1f}x{h:.1f} mm" for w, h in sorted(rounded))
            found = _finding("stock.page-size", chosen.stock_policy,
                             f"PDF pages use inconsistent page sizes: {sizes}.",
                             key="sheet.paper",
                             hint="Use one stock size or split the job before printing.")
        else:
            found = None
        if found is not None:
            result.findings.append(found)
    if chosen.bleed_policy != "allow" and report.bleed_mm is not None:
        if report.bleed_mm < chosen.required_bleed_mm:
            found = _finding(
                "bleed.minimum", chosen.bleed_policy,
                f"bleed is {report.bleed_mm:.1f} mm; profile requires at least "
                f"{chosen.required_bleed_mm:.1f} mm.",
                key="sheet.bleed_mm",
                hint="Add bleed or choose a profile/stock that does not require it.")
            if found is not None:
                result.findings.append(found)
    if chosen.marks_policy != "allow" and report.marks is False:
        found = _finding("marks.missing", chosen.marks_policy,
                         "printer marks are missing from the finished PDF.",
                         key="sheet.marks",
                         hint="Enable crop/fold marks if the printer requires them.")
        if found is not None:
            result.findings.append(found)
    for issue in report.content_issues:
        found = _finding("content.issue", chosen.content_policy, str(issue),
                         key="content", hint="Review the content finding before printing.")
        if found is not None:
            result.findings.append(found)
    return result


def profile_text(result: ProfileResult) -> str:
    """Human-readable profile report for the CLI."""
    name = Path(result.path).name
    lines = [f"mdprint preflight — {name} · profile: {result.profile.label} ({result.profile.name})"]
    if result.error:
        lines.append(f"cannot be checked: {result.error}")
        return "\n".join(lines) + "\n"
    lines.append(f"  {_count(result.pages, 'page')} · {len(result.blocked)} blocking · "
                 f"{len(result.warnings)} warning(s)")
    if result.findings:
        lines.append("")
        for finding in result.findings:
            lines.append(f"  {finding.severity:<5} {finding.code:<18} {finding.message}")
    else:
        lines.append("no findings for this profile")
    lines.append(f"Result: {'BLOCKED' if result.blocked else 'OK'}")
    return "\n".join(lines) + "\n"

#: CSS variable → the name a person uses for that stack
ROLES = (("--mdp-body-font", "body text"),
         ("--mdp-heading-font", "headings"),
         ("--mdp-mono-font", "code"))


# --------------------------------------------------------------------------- names

from .preflight_pdf import (
    Face as Face,
)
from .preflight_pdf import (
    Placement as Placement,
)
from .preflight_pdf import (
    Report as Report,
)
from .preflight_pdf import (
    Stack as Stack,
)
from .preflight_pdf import (
    _collect as _collect,
)
from .preflight_pdf import (
    _count as _count,
)
from .preflight_pdf import (
    _flat as _flat,
)
from .preflight_pdf import (
    _font_row as _font_row,
)
from .preflight_pdf import (
    _number as _number,
)
from .preflight_pdf import (
    _placement as _placement,
)
from .preflight_pdf import (
    attribute as attribute,
)
from .preflight_pdf import (
    build_warnings as build_warnings,
)
from .preflight_pdf import (
    catalogue_stacks as catalogue_stacks,
)
from .preflight_pdf import (
    dpi as dpi,
)
from .preflight_pdf import (
    face_name as face_name,
)
from .preflight_pdf import (
    font_line as font_line,
)
from .preflight_pdf import (
    image_line as image_line,
)
from .preflight_pdf import (
    is_embedded as is_embedded,
)
from .preflight_pdf import (
    page_range as page_range,
)
from .preflight_pdf import (
    read as read,
)
from .preflight_pdf import (
    report_text as report_text,
)
from .preflight_pdf import (
    stack_faces as stack_faces,
)
from .preflight_pdf import (
    stacks_from_vars as stacks_from_vars,
)
