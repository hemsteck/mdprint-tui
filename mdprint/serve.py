"""`mdprint serve` — the plan, the settings and a build, over HTTP, for a small screen.

The GUI is desktop-only and the TUI needs a terminal, so neither is reachable from a phone or a
handheld.  This is the third front end: one page of plain text (or JSON, for a script) that says
what the current job would produce, lets a setting be changed from the URL, builds on request,
and hands back the PDF.

Deliberately small and deliberately local:

* it binds `127.0.0.1` unless told otherwise, and says so loudly when it does not;
* the only file it ever serves is the PDF it built itself — the path comes from its own state,
  never from the request, so there is nothing to traverse;
* every setting goes through the field table (`cli.apply_sets`), so an unknown name or a bad
  value is a clear error rather than a silent difference between the web view and the CLI.
"""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import cli, geometry, impose, pipeline
from .session import Session
from .styles import get_style


class JobServer:
    """The state a served job has: the job, the sitting, and the last build."""

    def __init__(self, job, *, pages: int = 0, style_dir: str | None = None):
        self.job = job
        self.session = Session()
        self.style_dir = style_dir or job.css.style_dir or ""
        self.last_result: pipeline.BuildResult | None = None
        self.last_error = ""
        self.assumed_pages = bool(pages)
        self.lock = threading.Lock()
        if pages:
            self.session.note_pages(pages, "from the command line")

    # ---- what the pages are ------------------------------------------------------------
    def style(self):
        return get_style(self.job.css.style_id or None, self.style_dir or None)

    def pages_source(self, built: int, pages: int) -> str:
        """Where the page count came from — a plan built on a guess has to say so."""
        if built:
            return "from the build"
        if self.assumed_pages:
            return self.session.pages_source or "assumed from the command line"
        return f"assumed ({pages}) — GET /build to find out for real"

    def plan(self) -> dict:
        """The imposition plan, computed from geometry only — no render, so it is instant."""
        style = self.style()
        geom = geometry.resolve(self.job, style)
        built = getattr(self.last_result, "logical_pages", 0) or 0
        pages = built or self.session.preview_pages or 0
        plan = None
        if pages > 0:
            try:
                plan = impose.build_plan(pages, geom, self.job)
            except RuntimeError:                  # build_plan refuses an empty job
                plan = None
        return {
            "file": [str(Path(item).name) for item in self.job.inputs],
            "mode": self.job.mode,
            "paper": f"{self.job.sheet.paper} {geom.page_w_mm:.0f}x{geom.page_h_mm:.0f}mm",
            "columns": geom.content_columns,
            "logical_pages": pages,
            "pages_source": self.pages_source(built, pages),
            "per_sheet": plan.per_sheet if plan else 0,
            "sheets": len(plan.sheets) if plan else 0,
            "padded_pages": plan.padded if plan else 0,
            "blank_slots": max(0, plan.padded - plan.page_count) if plan else 0,
            "plan_notes": list(plan.notes) if plan else [],
            "style": f"{style.id} ({style.name})",
            "font_notes": pipeline.font_warnings(self.job, style),
            "built_pdf": Path(self.last_result.print_pdf).name if self.last_result else "",
            "error": self.last_error,
        }

    # ---- actions -----------------------------------------------------------------------
    def apply(self, pairs: list[str]) -> list[str]:
        """`content.table_rules=cols` from the query string; raises SystemExit on a bad one."""
        cli.apply_sets(self.job, pairs, self.session)
        return pairs

    def build(self) -> dict:
        """Build the job and report what came out.  Never raises: the answer is the report."""
        with self.lock:
            try:
                style = self.style()
                results = pipeline.build_job(self.job, style=style)
            except Exception as exc:                      # noqa: BLE001 — the answer is the report
                self.last_error = f"{type(exc).__name__}: {exc}"
                return {"ok": False, "error": self.last_error}
            self.last_error = ""
            self.last_result = results[0] if results else None
            if self.last_result is None:
                return {"ok": False, "error": "no result"}
            self.session.note_pages(self.last_result.logical_pages, "from the build")
            return {
                "ok": True,
                "pdf": Path(self.last_result.print_pdf).name,
                "logical_pages": self.last_result.logical_pages,
                "sheets": self.last_result.sheets,
                "seconds": round(self.last_result.seconds, 2),
                "engine": self.last_result.engine,
                "warnings": list(self.last_result.warnings),
                "stats": {key: self.last_result.stats.get(key)
                          for key in ("headings", "tables", "images", "dialect", "callouts",
                                      "caption_numbers", "references", "reference_warnings",
                                      "embed_warnings", "tasks")
                          if self.last_result.stats.get(key)},
            }

    def pdf_bytes(self) -> bytes | None:
        if self.last_result is None:
            return None
        path = Path(self.last_result.print_pdf)
        try:
            return path.read_bytes() if path.is_file() else None
        except OSError:
            return None


def _text_page(server: JobServer) -> str:
    """The plan as something a 200-pixel-wide screen can read."""
    plan = server.plan()
    lines = [f"mdprint — {plan['mode']} on {plan['paper']}",
             "-" * 32,
             f"file       {', '.join(plan['file']) or '(none)'}",
             f"style      {plan['style']}",
             f"columns    {plan['columns']}   {plan['per_sheet']} pages/sheet",
             f"pages      {plan['logical_pages']}  ({plan['pages_source']})",
             f"sheets     {plan['sheets']}   blanks {plan['blank_slots']}"]
    if plan["built_pdf"]:
        lines.append(f"built      {plan['built_pdf']}")
    if plan["error"]:
        lines.append(f"error      {plan['error']}")
    for note in plan["font_notes"][:3]:
        lines.append(f"font       {note}")
    lines += ["", "GET /plan.json   the same as JSON",
              "GET /build       build now, then report",
              "GET /pdf         the PDF of the last build",
              "GET /set?content.table_rules=cols&sheet.running_head={chapter}",
              ""]
    return "\n".join(lines)


class _Handler(BaseHTTPRequestHandler):
    server_version = "mdprint"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):                  # quieter than the default
        pass

    # ---- helpers -----------------------------------------------------------------------
    def _send(self, body: bytes, content_type: str, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, payload, status: int = 200) -> None:
        self._send(json.dumps(payload, indent=2, default=str).encode("utf-8"),
                   "application/json; charset=utf-8", status)

    def _text(self, text: str, status: int = 200) -> None:
        self._send(text.encode("utf-8"), "text/plain; charset=utf-8", status)

    @property
    def jobs(self) -> JobServer:
        return self.server.jobs          # type: ignore[attr-defined]

    # ---- routes ------------------------------------------------------------------------
    def do_GET(self) -> None:                            # noqa: N802 — http.server's spelling
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query, keep_blank_values=True)
        route = parsed.path.rstrip("/") or "/"
        if route == "/plan.json":
            self._json(self.jobs.plan())
            return
        if route == "/set":
            pairs = [f"{key}={values[-1]}" for key, values in query.items()]
            if not pairs:
                self._text("nothing to set — use ?content.table_rules=cols", 400)
                return
            try:
                applied = self.jobs.apply(pairs)
            except SystemExit as exc:                     # the field table's own message
                self._text(str(exc), 400)
                return
            self._json({"ok": True, "applied": applied, "plan": self.jobs.plan()})
            return
        if route == "/build":
            self._json(self.jobs.build())
            return
        if route == "/pdf":
            data = self.jobs.pdf_bytes()
            if data is None:
                self._text("nothing built yet — GET /build first", 404)
                return
            self._send(data, "application/pdf")
            return
        if route in ("/", "/text"):
            self._text(_text_page(self.jobs))
            return
        self._text("not found — try /, /plan.json, /set, /build, /pdf", 404)


def make_server(job, *, host: str = "127.0.0.1", port: int = 8765, pages: int = 0,
                style_dir: str | None = None) -> tuple[ThreadingHTTPServer, JobServer]:
    """A server and its state, not yet started — the caller decides the thread."""
    jobs = JobServer(job, pages=pages, style_dir=style_dir)
    httpd = ThreadingHTTPServer((host, port), _Handler)
    httpd.jobs = jobs                                     # type: ignore[attr-defined]
    return httpd, jobs


def run(job, *, host: str = "127.0.0.1", port: int = 8765, pages: int = 0,
        style_dir: str | None = None, announce=print) -> None:
    """Serve until interrupted.  `announce` is how the address gets told to a human."""
    httpd, jobs = make_server(job, host=host, port=port, pages=pages, style_dir=style_dir)
    actual = httpd.server_address[1]
    announce(f"mdprint serve on http://{host}:{actual}/ — {jobs.plan()['file'] or 'no file'}")
    if host not in ("127.0.0.1", "localhost"):
        announce(f"  warning: bound to {host}, so anything on the network can reach it")
    announce("  GET / (plan as text) · /plan.json · /set?… · /build · /pdf")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass                     # Ctrl-C stops the server; that is the intended exit
    finally:
        httpd.shutdown()
        httpd.server_close()
