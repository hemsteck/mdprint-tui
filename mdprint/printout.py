"""Send a finished (already imposed) PDF to a printer at 100 % on the chosen paper.

mdprint's print PDF is *already* imposed and *already* sized for the selected paper, so
the printer must not scale it and must not apply its own booklet/N-up mode.  The bare OS
"print" verb exposes neither setting, so this module prefers a tool that can express them
— SumatraPDF, which is the standard command-line PDF printer on Windows — and falls back
to the shell print verb, always reporting which guarantees it could and could not keep.

Nothing here builds anything: it prints an existing file.  `mdprint print FILE.md` builds
first and then calls this.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

__all__ = ["available", "print_pdf", "print_command", "print_job_results", "BACKENDS"]

#: paper keys mdprint knows -> the name a print tool expects
PAPER_NAMES = {"A4": "A4", "A3": "A3", "A5": "A5", "A6": "A6", "A7": "A7",
               "B5": "B5", "LETTER": "letter", "LEGAL": "legal", "TABLOID": "tabloid",
               "A4L": "A4", "A2": "A2"}

_SUMATRA_HINTS = (
    r"SumatraPDF\SumatraPDF.exe",
    r"SumatraPDF\SumatraPDF-portable.exe",
    r"Sumatra PDF\SumatraPDF.exe",
    r"Programs\SumatraPDF\SumatraPDF.exe",
)


def find_sumatra(explicit: str | Path | None = None) -> Path | None:
    """Locate SumatraPDF (explicit path, PATH, then the usual install roots)."""
    if explicit:
        p = Path(explicit).expanduser()
        return p if p.is_file() else None
    for name in ("SumatraPDF", "SumatraPDF.exe"):
        loc = shutil.which(name)
        if loc:
            return Path(loc)
    if os.name == "nt":
        roots = [os.environ.get("PROGRAMFILES", ""), os.environ.get("PROGRAMFILES(X86)", ""),
                 os.environ.get("LOCALAPPDATA", ""), os.environ.get("USERPROFILE", "")]
        for root in roots:
            if not root:
                continue
            for hint in _SUMATRA_HINTS:
                candidate = Path(root) / hint
                if candidate.is_file():
                    return candidate
    return None


def _lp_available() -> bool:
    return shutil.which("lp") is not None


BACKENDS = ("sumatrapdf", "shell", "lp")

#: What each backend can actually control.  A `False` means the job request is not
#: representable there and must be refused (or reported as an honest hand-off), never claimed.
CAPABILITIES = {
    "sumatrapdf": {"printer": True, "copies": True, "paper": True, "scale": True},
    "lp": {"printer": True, "copies": True, "paper": True, "scale": True},
    "shell": {"printer": False, "copies": False, "paper": False, "scale": False},
}


def stock_mismatch(pdf: str | Path, paper: str = "A4") -> str | None:
    """A message when the PDF's page is larger than the named stock, else None.

    A bleed or a trim mark grows the page beyond the paper (e.g. 216x303 mm on 210x297 mm
    stock).  A printer driver asked for A4 would scale it to fit; the job wants 100 %, so
    the honest answer is a refusal that names the size, not a silent shrink.
    """
    from .paper import PT_PER_MM
    from .paper import paper as paper_lookup

    try:
        stock = paper_lookup(paper)
    except ValueError:
        return None
    try:
        import pymupdf as fitz

        doc = fitz.open(str(pdf))
        try:
            if doc.page_count == 0:
                return None
            rect = doc[0].rect
        finally:
            doc.close()
    except Exception:
        return None
    w_mm, h_mm = rect.width / PT_PER_MM, rect.height / PT_PER_MM
    stock_w, stock_h = sorted((stock.w_mm, stock.h_mm), reverse=True)
    page_w, page_h = sorted((w_mm, h_mm), reverse=True)
    if page_w <= stock_w + 0.5 and page_h <= stock_h + 0.5:
        return None
    return (f"the PDF page is {w_mm:.0f}x{h_mm:.0f} mm (bled, or grown for trim marks) but "
            f"{stock.name} stock is {stock.w_mm:.0f}x{stock.h_mm:.0f} mm — it cannot fit and "
            "mdprint will not scale it; print on larger stock at 100 % or export the PDF "
            "without bleed/marks")


def capabilities(tool: str) -> dict:
    """The guarantees a backend can keep (a copy: callers must not mutate the table)."""
    return dict(CAPABILITIES.get(str(tool), {"printer": False, "copies": False,
                                              "paper": False, "scale": False}))


def _shell_refusal(printer: str | None, copies: int) -> str | None:
    """Why the Windows shell verb cannot honour this request, or None when it can."""
    wanted = []
    if printer:
        wanted.append(f"printer {printer!r}")
    if int(copies or 1) > 1:
        wanted.append(f"{int(copies)} copies")
    if not wanted:
        return None
    return ("the Windows shell print verb cannot choose a printer or a copy count (asked "
            f"for {' and '.join(wanted)}) — install SumatraPDF (recommended: it prints at "
            "100 % on a fixed paper) or print the PDF manually with that printer, the copy "
            "count and actual size")


def available() -> dict:
    """Which print backends exist here (for enabling/disabling a UI action)."""
    sumatra = find_sumatra()
    return {"sumatrapdf": str(sumatra) if sumatra else None,
            "shell": os.name == "nt",
            "lp": _lp_available()}


def _paper_code(paper: str) -> str:
    return PAPER_NAMES.get(str(paper).strip().upper(), "A4")


def print_command(pdf: str | Path, *, paper: str = "A4", copies: int = 1,
                  printer: str | None = None) -> list[str] | None:
    """The SumatraPDF command line for a 100 % / fixed-paper job, or None.

    ``-print-settings "100%,paper=A4,1x"`` is what fixes the scale and the paper; without
    it SumatraPDF uses the document's own size (which is already correct) but a printer
    default scale could still shrink it.
    """
    exe = find_sumatra()
    if exe is None:
        return None
    settings = f"{max(1, int(copies))}x,100%,paper={_paper_code(paper)}"
    target = ["-print-to", printer] if printer else ["-print-to-default"]
    return [str(exe), *target, "-silent", "-print-settings", settings, str(Path(pdf))]


def print_pdf(pdf: str | Path, *, paper: str = "A4", copies: int = 1,
              printer: str | None = None, dry_run: bool = False,
              timeout: int = 120) -> dict:
    """Send ``pdf`` to a printer.  Returns ``{tool, scaled, paper, command, printer}``.

    Raises ``RuntimeError`` with an actionable message when no backend can print.
    ``dry_run`` returns the command without printing (used by ``--show``).
    """
    pdf = Path(pdf).expanduser()
    if not pdf.is_file():
        raise FileNotFoundError(f"no PDF to print: {pdf}")

    command = print_command(pdf, paper=paper, copies=copies, printer=printer)
    if command is not None:
        caps = capabilities("sumatrapdf")
        if dry_run:
            return {"tool": "sumatrapdf", "scaled": False, "paper": _paper_code(paper),
                    "command": command, "printer": printer, "dry_run": True,
                    "capabilities": caps}
        proc = subprocess.run(command, capture_output=True, text=True, errors="replace",
                              timeout=timeout)
        if proc.returncode != 0:
            raise RuntimeError(f"SumatraPDF failed (exit {proc.returncode}): "
                               f"{(proc.stderr or proc.stdout or '')[-400:]}")
        return {"tool": "sumatrapdf", "scaled": False, "paper": _paper_code(paper),
                "command": command, "printer": printer, "dry_run": False,
                "capabilities": caps}

    if os.name == "nt":
        refusal = _shell_refusal(printer, copies)
        if refusal is not None:
            # the same decision for a dry run and a real one — nothing reaches the OS verb
            raise RuntimeError(refusal)
        caps = capabilities("shell")
        if dry_run:
            return {"tool": "shell", "scaled": None, "paper": "printer default",
                    "command": ["<shell> print", str(pdf)], "printer": None,
                    "dry_run": True, "capabilities": caps}
        os.startfile(str(pdf), "print")  # type: ignore[attr-defined]  # default printer, app defaults
        return {"tool": "shell", "scaled": None, "paper": "printer default",
                "command": ["<shell> print", str(pdf)], "printer": None, "dry_run": False,
                "capabilities": caps}

    if _lp_available():
        args = ["lp", "-o", "fit-to-page=false", "-n", str(max(1, int(copies))),
                "-o", f"media={_paper_code(paper)}", str(pdf)]
        if printer:
            args[1:1] = ["-d", printer]
        caps = capabilities("lp")
        if dry_run:
            return {"tool": "lp", "scaled": False, "paper": _paper_code(paper),
                    "command": args, "printer": printer, "dry_run": True,
                    "capabilities": caps}
        proc = subprocess.run(args, capture_output=True, text=True, errors="replace",
                              timeout=timeout)
        if proc.returncode != 0:
            raise RuntimeError(f"lp failed (exit {proc.returncode}): "
                               f"{(proc.stderr or '')[-400:]}")
        return {"tool": "lp", "scaled": False, "paper": _paper_code(paper),
                "command": args, "printer": printer, "dry_run": False,
                "capabilities": caps}

    raise RuntimeError(
        "no print backend found — install SumatraPDF (recommended, it can print at "
        "100 % on a fixed paper) or print the PDF manually at 100 % / actual size")


def _print_report(name: str, info: dict, printer: str | None, paper: str) -> dict:
    """One printed (or dry-run) PDF, as data a caller can print or turn into a status."""
    tool = str(info.get("tool", ""))
    command = " ".join(str(x) for x in (info.get("command") or []))
    if info.get("dry_run"):
        status = "dry run (not sent to a printer)"
        message = f"would print ({tool}): {command}"
    else:
        if "exit" in info:
            status = f"exit {info['exit']}"
        elif tool in ("sumatrapdf", "lp"):
            status = "exit 0"                      # those backends raise on a non-zero exit
        elif tool == "shell":
            status = "handed to the system print verb"
        else:
            status = "sent"
        if tool == "shell":
            # honest: the shell verb cannot keep paper, scale, copies or a chosen printer
            message = (f"handed to the system print verb (default printer, the printer's own "
                       f"scale — set actual size / no booklet mode): {name}")
        else:
            message = (f"sent to the printer ({tool}, paper {info.get('paper', paper)}, 100 %): "
                       f"{name}")
    return {"ok": True, "pdf": name, "tool": tool,
            "printer": info.get("printer") or (printer or ""),
            "paper": info.get("paper", paper), "command": command,
            "capabilities": dict(info.get("capabilities") or {}),
            "dry_run": bool(info.get("dry_run")), "status": status, "message": message}


def print_job_results(job, results, *, printer: str | None = None, copies: int = 1,
                      dry_run: bool = False) -> list[dict]:
    """Send each built PDF to a printer — the ONE print path.

    `mdprint print` and `serve`'s ``GET /print`` both come here, so the backend choice, the
    paper and the 100 % scale all live in `printout` and neither front end re-implements them.
    One report per PDF (`{ok, pdf, tool, printer, paper, status, dry_run, command, message}`);
    a failure is a report with ``ok=False`` rather than an exception, so a caller can turn it
    into an exit code or an honest HTTP status and never a traceback.
    """
    reports: list[dict] = []
    for r in results or []:
        if not getattr(r, "print_pdf", ""):
            continue
        name = Path(r.print_pdf).name
        mismatch = stock_mismatch(r.print_pdf, job.sheet.paper)
        if mismatch is not None:
            # decided here, before the backend — a dry run and a real print agree
            reports.append({"ok": False, "pdf": name, "tool": "", "printer": printer or "",
                            "paper": job.sheet.paper, "command": "",
                            "capabilities": {}, "dry_run": bool(dry_run),
                            "status": "refused: media does not fit the stock",
                            "message": f"print refused for {name}: {mismatch}"})
            continue
        try:
            info = print_pdf(r.print_pdf, paper=job.sheet.paper,
                                      copies=max(1, int(copies or 1)),
                                      printer=printer, dry_run=dry_run)
        except Exception as exc:                # noqa: BLE001 — the failure *is* the report
            reports.append({"ok": False, "pdf": name, "tool": "", "printer": printer or "",
                            "paper": job.sheet.paper, "command": "", "dry_run": bool(dry_run),
                            "status": f"failed: {exc}",
                            "message": f"print failed for {name}: {exc}"})
            continue
        report = _print_report(name, info, printer, job.sheet.paper)
        reports.append(report)
        if report["ok"] and not report["dry_run"]:
            # one record per actual print.  The log must never break a print: a write failure is
            # a warning, and the print has already happened.
            from . import printlog
            try:
                printlog.record_print(report, job)
            except OSError as exc:
                print(f"mdprint: warning: print-run log not written ({exc})", file=sys.stderr)
    return reports
