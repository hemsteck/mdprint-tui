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
from collections.abc import Sequence
from dataclasses import dataclass, field
from math import hypot
from pathlib import Path

import pymupdf as fitz

from .fonts import GENERIC_FAMILIES
from .units import PT_PER_MM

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
def face_name(raw: str) -> str:
    """A font's base name without its per-document subset tag (`ABCDEF+Cambria` → `Cambria`)."""
    text = (raw or "").strip().strip("/")
    return _SUBSET.sub("", text).strip()


def _flat(name: str) -> str:
    """A face name reduced to lowercase letters and digits, for loose matching."""
    return _ALNUM.sub("", (name or "").lower())


def stack_faces(css: str) -> list[str]:
    """The named faces of a CSS font stack (the generic families are not faces)."""
    parts = [part.strip().strip("\"'") for part in (css or "").split(",")]
    return [p for p in parts if p and p.lower() not in GENERIC_FAMILIES]


@dataclass(frozen=True)
class Stack:
    """One font stack that was in play, and where it came from (`style role`)."""

    label: str          # "05-journal-serif body text"
    css: str            # '"Linux Libertine","Cambria",serif'

    def names(self, face: str) -> bool:
        """Does this stack ask for `face`?  Font names in a PDF are PostScript-ish
        (`Cambria-Bold`, `ArialMT`, `SegoeUI-Semibold`), so the comparison is by the
        flattened name and allows either side to be a prefix of the other — `Cambria`
        names `Cambria-Bold`, and no other face starts with it."""
        target = _flat(face)
        if len(target) < 3:
            return False
        for candidate in stack_faces(self.css):
            flat = _flat(candidate)
            if len(flat) < 3:
                continue
            if target == flat or target.startswith(flat) or flat.startswith(target):
                return True
        return False


def stacks_from_vars(table: dict, style_id: str) -> list[Stack]:
    """The three font stacks of a style, as the *job* resolved them (`cssbuild.effective_vars`).

    Reading the effective table rather than the style file is what makes an override
    (`--font`, `--mono-font`, a preset) visible to the attribution: the stack that asked for
    the face is the one the renderer was given, not the one the catalogue ships.
    """
    out: list[Stack] = []
    for variable, role in ROLES:
        css = str(table.get(variable, "") or "").strip()
        if css:
            out.append(Stack(f"{style_id} {role}", css))
    return out


def catalogue_stacks() -> list[Stack]:
    """Every stack of every catalogue style — the fallback when no job is at hand.

    `mdprint preflight FILE.pdf` sees only the PDF, so the best it can do is ask the
    catalogue which style would have asked for that face.  When two styles share a face both
    are named, because from the PDF alone that is the honest answer.
    """
    from .styles import load_styles

    out: list[Stack] = []
    for style in load_styles():
        out.extend(stacks_from_vars(style.variables, style.id))
    return out


def attribute(face: str, stacks: Sequence[Stack]) -> str:
    """The stacks that name *face*, as "a, b, c" — capped, because a common face such as a
    Consolas fallback is named by half the catalogue and the line has to stay readable."""
    labels: list[str] = []
    for item in stacks:
        if item.names(face) and item.label not in labels:
            labels.append(item.label)
    if not labels:
        return ""
    if len(labels) > 3:
        return ", ".join(labels[:3]) + f" and {len(labels) - 3} more"
    return ", ".join(labels)


# --------------------------------------------------------------------------- measuring
def dpi(pixels: int, points: float) -> float:
    """Effective resolution of `pixels` image pixels drawn across `points` PDF points.

    Points, not millimetres: the PDF's own unit, so the number is the one the RIP computes.
    72 pt = 1 inch by definition, so a 300 px image across 72 pt is 300 dpi.
    """
    if pixels <= 0 or points <= 0:
        return 0.0
    return pixels * 72.0 / points


def is_embedded(doc: fitz.Document, xref: int, kind: str = "") -> bool:
    """Is the font program of this font inside the PDF?

    `extract_font` returns the embedded program; an empty buffer means there is none — which
    is exactly the case a print shop rejects.  A Type3 font has no font *file* at all: its
    glyph procedures are the content stream of the font itself, so it is always self-contained
    and MuPDF would report an empty buffer for it too.
    """
    if kind == "Type3":
        return True
    if not xref:
        return False                       # a reference to a face the reader must supply
    try:
        content = doc.extract_font(xref)[3]
    except READ_ERRORS:
        return False                       # MuPDF cannot fetch it: assume it is not there
    return bool(content)


@dataclass(frozen=True)
class Face:
    """One font as the finished PDF names it, with the pages it is used on."""

    name: str
    kind: str                       # PDF font type: Type1, TrueType, Type0, Type3 …
    embedded: bool
    pages: tuple[int, ...] = ()
    asked_by: str = ""              # "05-journal-serif body text", "" when no stack names it

    @property
    def standard(self) -> bool:
        """A PDF standard face: never embedded, but every RIP has it."""
        return self.name in STANDARD_14

    @property
    def severity(self) -> str:
        if self.embedded:
            return "ok"
        return "warn" if self.standard else "defect"

    def as_dict(self) -> dict:
        return {"face": self.name, "type": self.kind, "embedded": self.embedded,
                "standard": self.standard, "pages": list(self.pages),
                "severity": self.severity, "asked_by": self.asked_by}


@dataclass(frozen=True)
class Placement:
    """One image as it is drawn on one page — the size a RIP will use, not the file's."""

    page: int
    xref: int
    width_px: int
    height_px: int
    w_mm: float
    h_mm: float
    dpi: float
    region: tuple[float, float, float, float] | None = None  # Fractions of the visible face

    @property
    def severity(self) -> str:
        if self.dpi < IMAGE_DPI_FAIL:
            return "defect"
        if self.dpi < IMAGE_DPI_WARN:
            return "warn"
        return "ok"

    def as_dict(self) -> dict:
        return {"page": self.page, "xref": self.xref,
                "width_px": self.width_px, "height_px": self.height_px,
                "drawn_mm": [round(self.w_mm, 1), round(self.h_mm, 1)],
                "dpi": self.dpi, "severity": self.severity}


@dataclass
class Report:
    """Everything the finished PDF says about fonts and image resolution."""

    path: str
    pages: int = 0
    faces: list[Face] = field(default_factory=list)
    placements: list[Placement] = field(default_factory=list)
    error: str = ""                 # PyMuPDF could not read the file: nothing is known
    media_mm: list[tuple[float, float]] = field(default_factory=list)
    bleed_mm: float | None = None
    marks: bool | None = None
    content_issues: list[str] = field(default_factory=list)

    # ---- findings ---------------------------------------------------------
    @property
    def missing(self) -> list[Face]:
        """Fonts with no embedded program, worst first (defects before warnings)."""
        rows = [f for f in self.faces if not f.embedded]
        return sorted(rows, key=lambda f: (f.severity != "defect", f.name.lower()))

    @property
    def soft(self) -> list[Placement]:
        """Image placements below the warning line, softest first."""
        return [p for p in self.placements if p.dpi < IMAGE_DPI_WARN]

    @property
    def defects(self) -> list[Face | Placement]:
        return ([f for f in self.missing if f.severity == "defect"]
                + [p for p in self.soft if p.severity == "defect"])

    @property
    def warnings(self) -> list[Face | Placement]:
        return ([f for f in self.missing if f.severity == "warn"]
                + [p for p in self.soft if p.severity == "warn"])

    @property
    def ok(self) -> bool:
        """True when the file can go to a print shop: readable, no hard defect."""
        return not self.error and not self.defects

    def as_dict(self) -> dict:
        embedded = sum(1 for f in self.faces if f.embedded)
        return {
            "path": self.path,
            "pages": self.pages,
            "ok": self.ok,
            "error": self.error,
            "summary": {
                "fonts": len(self.faces), "embedded": embedded,
                "not_embedded": len(self.faces) - embedded,
                "images": len(self.placements),
                "images_below_warning": len(self.soft),
                "images_below_defect": sum(1 for p in self.soft
                                           if p.severity == "defect"),
                "defects": len(self.defects), "warnings": len(self.warnings),
            },
            "fonts": [f.as_dict() for f in self.faces],
            "image_findings": [p.as_dict() for p in self.soft],
        }


# --------------------------------------------------------------------------- reading
def _font_row(doc: fitz.Document, rows: dict, entry, page_no: int) -> None:
    """Fold one `page.get_fonts(full=True)` entry into the per-face table."""
    try:
        xref = int(entry[0] or 0)
        kind = str(entry[2] or "")
        name = face_name(str(entry[3] or ""))
    except (IndexError, TypeError, ValueError):
        return                              # a malformed font entry is not worth an exception
    if not name:
        name = "Type3 (unnamed)" if kind == "Type3" else f"unnamed {kind or 'font'}"
    key = f"{kind}|{name.lower()}"
    row = rows.get(key)
    if row is None:
        row = {"name": name, "kind": kind, "embedded": None, "pages": set()}
        rows[key] = row
    row["pages"].add(page_no)
    if row["embedded"] is None:
        row["embedded"] = is_embedded(doc, xref, kind)


def _placement(table: dict, info: dict, page: fitz.Page) -> None:
    """Fold one `page.get_image_info()` entry into the per-(page, image) table.

    The same image can be drawn several times on a page; the sharpness that matters is the
    worst placement, so the lowest dpi wins.  Images with no pixel size (a mask, a broken
    entry) are skipped: there is no resolution to compute for a thing with no pixels.
    """
    width_px = int(info.get("width") or 0)
    height_px = int(info.get("height") or 0)
    bbox = tuple(info.get("bbox") or ())
    if width_px <= 0 or height_px <= 0 or len(bbox) < 4:
        return
    transform = info.get("transform")
    if transform:
        a, b, c, d, _, _ = transform
        w_pt, h_pt = hypot(a, b), hypot(c, d)
    else:
        w_pt, h_pt = abs(bbox[2] - bbox[0]), abs(bbox[3] - bbox[1])
    if w_pt <= 0 or h_pt <= 0:
        return
    value = round(min(dpi(width_px, w_pt), dpi(height_px, h_pt)), 1)
    visible = page.rect
    bounds = (fitz.Rect(bbox) * page.rotation_matrix) & visible
    region = None if bounds.is_empty else (
        (bounds.x0 - visible.x0) / visible.width, (bounds.y0 - visible.y0) / visible.height,
        bounds.width / visible.width, bounds.height / visible.height,
    )
    item = Placement(page=page.number + 1, xref=int(info.get("xref") or 0),
                     width_px=width_px, height_px=height_px,
                     w_mm=w_pt / PT_PER_MM, h_mm=h_pt / PT_PER_MM, dpi=value,
                     region=region)
    key = (item.page, item.xref or bbox)
    current = table.get(key)
    if current is None or item.dpi < current.dpi:
        table[key] = item


def _collect(doc: fitz.Document, report: Report, stacks: Sequence[Stack]) -> None:
    report.pages = doc.page_count
    rows: dict = {}
    placements: dict = {}
    for index in range(report.pages):
        page = doc[index]
        media = page.mediabox_size
        report.media_mm.append((media.x / PT_PER_MM, media.y / PT_PER_MM))
        try:
            trim = page.trimbox
            raw = page.mediabox
            bleed = max(0.0, (
                min(raw.x1 - raw.x0 - (trim.x1 - trim.x0),
                    raw.y1 - raw.y0 - (trim.y1 - trim.y0)) / 2 / PT_PER_MM))
            report.bleed_mm = bleed if report.bleed_mm is None else min(report.bleed_mm, bleed)
        except Exception:
            pass
        for entry in page.get_fonts(full=True):
            _font_row(doc, rows, entry, index + 1)
        for info in page.get_image_info(xrefs=True):
            _placement(placements, info, page)
    report.faces = [
        Face(name=str(row["name"]), kind=str(row["kind"]),
             embedded=bool(row["embedded"]), pages=tuple(sorted(row["pages"])),
             asked_by=attribute(str(row["name"]), stacks))
        for row in sorted(rows.values(), key=lambda r: str(r["name"]).lower())
    ]
    report.placements = sorted(placements.values(), key=lambda p: (p.page, p.dpi))


def read(path: str | Path, *, stacks: Sequence[Stack] | None = None) -> Report:
    """Read a finished PDF into a :class:`Report`.  Never raises for an unreadable file.

    An unreadable PDF comes back with ``error`` set and no findings; the CLI turns that into
    exit code 2 and a build turns it into a warning.  With ``stacks`` left out, the whole style
    catalogue is asked which of the document's faces a style would have requested.
    """
    target = Path(path).expanduser()
    report = Report(path=str(target))
    if not target.is_file():
        report.error = "file not found"
        return report
    try:
        doc = fitz.open(str(target))
    except READ_ERRORS as exc:
        report.error = f"PyMuPDF cannot open it ({exc})"
        return report
    try:
        _collect(doc, report, catalogue_stacks() if stacks is None else stacks)
    except READ_ERRORS as exc:
        # A page MuPDF cannot interpret says nothing about the rest of the file, so the
        # partial findings are dropped rather than reported as if they were the whole answer.
        report.faces, report.placements, report.media_mm = [], [], []
        report.bleed_mm = None
        report.error = f"PyMuPDF cannot read it ({exc})"
    finally:
        doc.close()
    return report


# --------------------------------------------------------------------------- reporting
def _count(number: int, noun: str) -> str:
    return f"{number} {noun}{'' if number == 1 else 's'}"


def page_range(pages: tuple[int, ...]) -> str:
    """`1–3, 7` for the pages a font appears on."""
    if not pages:
        return "no page"
    runs: list[str] = []
    start = previous = pages[0]
    for page in pages[1:]:
        if page == previous + 1:
            previous = page
            continue
        runs.append(f"{start}" if start == previous else f"{start}\u2013{previous}")
        start = previous = page
    runs.append(f"{start}" if start == previous else f"{start}\u2013{previous}")
    return "page " + ", ".join(runs)


def font_line(face: Face) -> str:
    """One line about a font that is not embedded."""
    if face.standard:
        why = "a PDF standard face: every RIP has it, a PDF/X workflow does not accept it"
    else:
        why = "no font program in the file: the RIP substitutes and the page changes"
    asked = f"asked for by {face.asked_by}" if face.asked_by else "no style stack asks for it"
    return f"{face.name} ({face.kind or 'font'}), {page_range(face.pages)} — not embedded, " \
           f"{why}; {asked}"


def _number(value: float) -> str:
    """`13.1`, `10.6`, `150` — one decimal where it matters, none where it does not."""
    return f"{value:.1f}".rstrip("0").rstrip(".")


def image_line(placement: Placement, *, warn: float = IMAGE_DPI_WARN,
               fail: float = IMAGE_DPI_FAIL) -> str:
    """One line about an image placed below the resolution line."""
    line = f"page {placement.page} — {placement.width_px}\u00d7{placement.height_px} px drawn " \
           f"at {placement.w_mm:.1f}\u00d7{placement.h_mm:.1f} mm = {_number(placement.dpi)} dpi"
    if placement.dpi < fail:
        return line + f" (below {fail:.0f} dpi)"
    return line + f" (below {warn:.0f} dpi)"


def report_text(report: Report) -> str:
    """The readable report: counts first, then one line per finding."""
    name = Path(report.path).name
    if report.error:
        return f"mdprint preflight — {name}\ncannot be checked: {report.error}\n"
    embedded = sum(1 for f in report.faces if f.embedded)
    lines = [
        f"mdprint preflight — {name}",
        f"  {_count(report.pages, 'page')} · {_count(len(report.faces), 'font')} "
        f"({embedded} embedded, {len(report.faces) - embedded} not embedded) · "
        f"{_count(len(report.placements), 'image')} "
        f"({len(report.soft)} below {IMAGE_DPI_WARN:.0f} dpi)",
        "",
    ]
    if report.missing:
        lines.append("Fonts not embedded:")
        lines += [f"  {f.severity:<6}  {font_line(f)}" for f in report.missing]
        lines.append("")
    if report.soft:
        lines.append(f"Images below {IMAGE_DPI_WARN:.0f} dpi:")
        lines += [f"  {p.severity:<6}  {image_line(p)}" for p in report.soft]
        lines.append("")
    if not report.missing and not report.soft:
        lines.append("no findings — every font is embedded and every image is at least "
                     f"{IMAGE_DPI_WARN:.0f} dpi")
        return "\n".join(lines) + "\n"
    lines.append(f"Result: {_count(len(report.defects), 'defect')}, "
                 f"{_count(len(report.warnings), 'warning')}")
    return "\n".join(lines) + "\n"


def build_warnings(report: Report, *, limit: int = BUILD_WARNING_MAX,
                   profile_name: str | None = "office") -> list[str]:
    """The findings as build warnings — [] for a clean PDF, so a clean build is unchanged.

    Defects come first, so the cap drops notes rather than the reason a print shop would
    reject the file.
    """
    if report.error:
        return [f"preflight: the finished PDF could not be checked ({report.error}) — "
                f"font embedding and image resolution are unverified"]
    if profile_name and profile(profile_name).name != "office":
        result = evaluate(report, profile_name)
        lines = [f"preflight [{result.profile.name}]: {item.message}"
                 for item in list(result.blocked) + list(result.warnings)][:limit]
        return lines
    findings: list[Face | Placement] = list(report.defects) + list(report.warnings)
    if not findings:
        return []
    lines = ["preflight: " + (font_line(item) if isinstance(item, Face) else image_line(item))
             for item in findings[:limit]]
    rest = len(findings) - limit
    if rest > 0:
        lines.append(f"preflight: {rest} more finding(s) — `mdprint preflight` lists them all")
    return lines
