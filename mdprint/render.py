"""Headless browser rendering: HTML → PDF via Microsoft Edge / Chrome / Chromium.

Two paths: a **warm** browser (``mdprint.warmbrowser``) that stays alive for the process
and prints over CDP (~0.7 s per document once it is up, instead of ~1.9 s of browser
start-up each time), and the one-shot ``--print-to-pdf`` invocation as the fallback.

Set ``MDPRINT_WARM_BROWSER=0`` to force the one-shot path (tests, debugging).
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

WINDOWS_HINTS = (
    r"Microsoft\Edge\Application\msedge.exe",
    r"Google\Chrome\Application\chrome.exe",
    r"Chromium\Application\chrome.exe",
)
LINUX_HINTS = ("google-chrome", "chromium", "chromium-browser", "microsoft-edge",
               "msedge")


_FOUND_BROWSER: Path | None = None


def find_browser(explicit: str | Path | None = None) -> Path | None:
    """Locate a Chromium-based browser (explicit path, PATH, then common roots).

    The no-argument result is constant per machine yet is probed on the GUI's
    start path (12 ``shutil.which`` calls plus path stat probes, measured ~0.2 s
    there) — memoise it so a startup budget is not eaten by a probe that can
    never change within the process.  An explicit path stays uncached: it is
    normally a one-off CLI override and may legitimately differ per call.
    """
    global _FOUND_BROWSER
    if explicit:
        p = Path(explicit).expanduser()
        return p if p.is_file() else None
    env = os.environ.get("MDPRINT_BROWSER")
    if env:
        p = Path(env).expanduser()
        return p if p.is_file() else None
    if _FOUND_BROWSER is not None:
        return _FOUND_BROWSER
    loc = _find_browser_uncached()
    _FOUND_BROWSER = loc
    return loc


def _bundled_browser() -> Path | None:
    """A Chromium shipped with the portable app, used before any system browser."""
    from . import paths

    exe_dir = Path(sys.executable).resolve().parent if paths.is_frozen() else None
    roots = [paths.data_root()]
    if exe_dir is not None:
        roots.append(exe_dir)
    roots.append(Path(__file__).resolve().parents[1])
    names = ("chrome.exe",) if os.name == "nt" else (
        "Google Chrome for Testing", "chrome", "chromium") if sys.platform == "darwin" else (
        "chrome", "chromium")
    subdirs = (("vivliostyle", "browser"), ("browser",), ("runtime", "chromium"),
               ("runtime", "browser"), ("chromium",))
    for root in roots:
        for subdir in subdirs:
            for name in names:
                candidate = root.joinpath(*subdir, name)
                if candidate.is_file():
                    return candidate
    return None


def is_bundled_browser(browser: str | Path | None) -> bool:
    """True when *browser* is the Chromium shipped inside the portable app."""
    if not browser:
        return False
    bundled = _bundled_browser()
    try:
        return bundled is not None and Path(browser).resolve() == bundled.resolve()
    except OSError:
        return False


def _find_browser_uncached(explicit: str | Path | None = None) -> Path | None:
    bundled = _bundled_browser()
    if bundled is not None:
        return bundled
    for name in ("msedge", "msedge.exe", "chrome", "chrome.exe", "chromium",
                 "chromium-browser", "google-chrome", *LINUX_HINTS):
        loc = shutil.which(name)
        if loc:
            return Path(loc)
    if os.name == "nt":
        roots = [os.environ.get("PROGRAMFILES(X86)", ""), os.environ.get("PROGRAMFILES", ""),
                 os.environ.get("LOCALAPPDATA", "")]
        for root in roots:
            if not root:
                continue
            for hint in WINDOWS_HINTS:
                candidate = Path(root) / hint
                if candidate.is_file():
                    return candidate
    else:
        for hint in ("/usr/bin/google-chrome", "/usr/bin/chromium",
                     "/usr/bin/chromium-browser", "/snap/bin/chromium",
                     "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"):
            if Path(hint).is_file():
                return Path(hint)
    return None


def browser_flags(browser: Path) -> list[str]:
    flags = ["--headless", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
             "--disable-extensions", "--disable-sync", "--no-pdf-header-footer",
             "--print-to-pdf-no-header", "--allow-file-access-from-files",
             "--font-render-hinting=none", "--force-color-profile=srgb",
             "--run-all-compositor-stages-before-draw"]
    if os.name != "nt":
        flags.insert(1, "--no-sandbox")
    else:
        # A Chromium extracted inside the portable app can be blocked by the Windows
        # sandbox ("Sandbox cannot access executable ... Access is denied"), leaving the
        # warm browser with a crashing network service.  The bundled copy is our own
        # trusted binary printing local files; run it without the sandbox.
        if is_bundled_browser(browser):
            flags.insert(1, "--no-sandbox")
    return flags


def render_pdf(html_path: str | Path, out_pdf: str | Path, *,
               browser: str | Path | None = None, timeout: int = 420,
               user_data_dir: str | Path | None = None) -> dict:
    """Print an HTML file to PDF. Returns {'engine', 'path', 'bytes', 'stderr'}."""
    html_path = Path(html_path).resolve()
    out_pdf = Path(out_pdf).resolve()
    exe = find_browser(browser)
    if exe is None:
        raise RuntimeError("No Chromium-based browser found (Edge/Chrome). "
                           "Install Microsoft Edge or pass --browser <path>.")
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    tmp_cache = None
    if user_data_dir is None:
        # Edge can still hold files in its profile when we clean up on Windows;
        # ignore_cleanup_errors keeps a stray LOCK file from raising at exit.
        tmp_cache = tempfile.TemporaryDirectory(prefix="mdprint_ud_",
                                                ignore_cleanup_errors=True)
        user_data_dir = tmp_cache.name
    cmd = [str(exe), *browser_flags(exe), f"--user-data-dir={user_data_dir}",
           f"--print-to-pdf={out_pdf}", html_path.as_uri()]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, errors="replace",
                              timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"Browser timed out after {timeout}s while printing "
                           f"{html_path.name}") from exc
    finally:
        if tmp_cache is not None:
            tmp_cache.cleanup()
    if not out_pdf.exists() or out_pdf.stat().st_size < 600:
        raise RuntimeError(
            f"{exe.name} produced no usable PDF (exit {proc.returncode}).\n"
            f"stderr: {(proc.stderr or '')[-1800:]}")
    return {"engine": f"{exe.name} (exit {proc.returncode})", "path": out_pdf,
            "bytes": out_pdf.stat().st_size, "stderr": (proc.stderr or "")[-400:]}


def _prepare_weasyprint() -> None:
    """Make bundled Pango/GTK DLLs and Fontconfig visible before importing WeasyPrint."""
    from . import paths

    candidates = [paths.data_root(), paths.data_root() / "gtk" / "bin"]
    gtk_env = os.environ.get("MDPRINT_GTK_RUNTIME")
    if gtk_env and not paths.is_frozen():
        candidates.append(Path(gtk_env).expanduser() / "bin")
    for directory in candidates:
        if not directory.is_dir():
            continue
        if hasattr(os, "add_dll_directory"):
            try:
                os.add_dll_directory(str(directory))
            except OSError:
                pass
        current = os.environ.get("PATH", "")
        if str(directory) not in current.split(os.pathsep):
            os.environ["PATH"] = str(directory) + os.pathsep + current
    fonts = paths.data_root() / "etc" / "fonts" / "fonts.conf"
    if fonts.is_file() and not os.environ.get("FONTCONFIG_FILE"):
        os.environ["FONTCONFIG_FILE"] = str(fonts)


def render_weasyprint(html_path: str | Path, out_pdf: str | Path) -> dict:
    """Optional fallback (needs WeasyPrint + GTK; bundled in the portable app)."""
    _prepare_weasyprint()
    try:
        from weasyprint import HTML
    except Exception as exc:  # pragma: no cover - optional dependency
        raise RuntimeError("WeasyPrint is not available; install it or use Edge/Chrome") from exc
    HTML(filename=str(html_path)).write_pdf(str(out_pdf))
    return {"engine": "weasyprint", "path": Path(out_pdf),
            "bytes": Path(out_pdf).stat().st_size, "stderr": ""}


def render_html_to_pdf(html_path: str | Path, out_pdf: str | Path, *,
                       renderer: str = "auto", browser: str | Path | None = None,
                       timeout: int = 420, warm: bool | None = None, cancelled=None) -> dict:
    """Pick a renderer: auto → Chromium on Windows, else WeasyPrint if present.

    ``warm`` (default: on, unless ``MDPRINT_WARM_BROWSER=0``) prints through the shared
    long-lived browser; any failure there silently falls back to the one-shot path, so a
    warm-browser problem can never cost a build.
    """
    if renderer == "vivliostyle":
        from . import vivliostyle

        return vivliostyle.render_pdf(Path(html_path), Path(out_pdf), browser=browser,
                                      timeout=timeout, cancelled=cancelled)
    if renderer == "weasyprint":
        return render_weasyprint(html_path, out_pdf)
    if renderer in ("auto", "chromium"):
        exe = find_browser(browser)
        if exe is not None:
            use_warm = (warm if warm is not None else True)
            if use_warm and is_bundled_browser(exe):
                # The bundled Chromium is a Chrome-for-Testing build whose CDP session can
                # be dropped during warm startup; the one-shot print path is fast enough
                # and reliable for the portable app.
                use_warm = False
            if use_warm:
                from . import warmbrowser
                if not warmbrowser.disabled():
                    try:
                        return warmbrowser.get_warm(exe).print_pdf(html_path, out_pdf,
                                                                   timeout=timeout)
                    except warmbrowser.DocumentLoadError:
                        if renderer == "auto":
                            return render_weasyprint(html_path, out_pdf)
                        raise
                    except Exception as exc:      # noqa: BLE001 - fall back, never fail
                        print(f"mdprint: warm renderer unavailable ({exc}); "
                              f"using one-shot browser", file=sys.stderr)
            return render_pdf(html_path, out_pdf, browser=browser, timeout=timeout)
        if renderer == "chromium":
            raise RuntimeError("Chromium/Edge not found")
    if renderer == "auto":
        return render_weasyprint(html_path, out_pdf)
    raise ValueError(f"unknown renderer {renderer!r}")


def stop_warm() -> None:
    """Shut the shared browser down (app exit); safe to call when it never started."""
    try:
        from . import warmbrowser
    except Exception:
        return
    warmbrowser.stop_warm()


def open_with_default_app(path: str | Path) -> None:
    p = str(Path(path))
    if os.name == "nt":
        os.startfile(p)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", p], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        subprocess.Popen(["xdg-open", p], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
