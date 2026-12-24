"""`mdprint serve` — the plan, the settings and a build, over HTTP, for a small screen.

The HTTP service provides one page of plain text (or JSON, for a script) that says
what the current job would produce, lets a setting be changed from the URL, builds on request,
and hands back the PDF.

Deliberately small and deliberately local:

* it binds `127.0.0.1` unless told otherwise, and says so loudly when it does not;
* the only file it ever serves is the PDF it built itself — the path comes from its own state,
  never from the request, so there is nothing to traverse;
* every setting goes through the field table (`overrides.apply_sets`), so an unknown name or a bad
  value is a clear error rather than a silent difference between the web view and the CLI.
"""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import geometry, overrides, pipeline, planinfo, printout
from .desktop_state import Finished, revision
from .session import Session
from .spec import Job
from .styles import get_style


class JobServer:
    """The state a served job has: the job, the sitting, and the last build."""

    def __init__(self, job, *, pages: int = 0, style_dir: str | None = None,
                 printer: str | None = None, copies: int = 1):
        self.job = job
        self.session = Session()
        self.style_dir = style_dir or job.css.style_dir or ""
        self.finished: Finished | None = None
        self.built_revision = None
        self.last_error = ""
        self.assumed_pages = pages
        self.printer = printer                # honoured by GET /print (else the system default)
        self.copies = max(1, int(copies or 1))
        self.lock = threading.Lock()
        if pages:
            self.session.note_pages(pages, "from the command line")

    # ---- what the pages are ------------------------------------------------------------
    def style(self):
        return get_style(self.job.effective_style_id(), self.style_dir or None)

    def current_result(self):
        if (self.finished and self.built_revision == revision(self.job, self.style_dir)
                and self.finished.files_current()):
            return self.finished.result
        return None

    def pages_source(self, built: int, pages: int) -> str:
        """Where the page count came from — a plan built on a guess has to say so."""
        if built:
            return "from the build"
        if self.assumed_pages:
            return self.session.pages_source or "assumed from the command line"
        return f"assumed ({pages}) — GET /build to find out for real"

    def plan(self) -> dict:
        """The imposition plan, computed from geometry only — no render, so it is instant.

        The shape and the warnings come from `planinfo` — the same one the CLI's `plan --json`
        and the GUI's summary use, so every front end agrees on what a setting does.
        """
        style = self.style()
        geom = geometry.resolve(self.job, style)
        result = self.current_result()
        built = result.logical_pages if result else 0
        pages = built or self.assumed_pages or 8
        return planinfo.plan_dict(
            self.job, style, geom, pages,
            pages_source=self.pages_source(built, pages),
            built_pdf=Path(result.print_pdf).name if result else "",
            error=self.last_error,
        )

    # ---- actions -----------------------------------------------------------------------
    def apply(self, pairs: list[str]) -> list[str]:
        """`content.table_rules=cols` from the query string; raises ValueError on a bad one."""
        with self.lock:
            overrides.apply_sets(self.job, pairs, self.session)
        return pairs

    def build(self) -> dict:
        """Build the job and report what came out.  Never raises: the answer is the report."""
        with self.lock:
            self.built_revision = None
            try:
                stamp = revision(self.job, self.style_dir)
                style = self.style()
                results = pipeline.build_job(Job.from_dict(self.job.to_dict()), style=style)
            except Exception as exc:                      # noqa: BLE001 — the answer is the report
                self.last_error = f"{type(exc).__name__}: {exc}"
                return {"ok": False, "error": self.last_error}
            self.last_error = ""
            result = next((item for item in results if item.print_pdf), None)
            if result is None:
                return {"ok": False, "error": "no result"}
            self.finished = Finished.capture(result)
            self.built_revision = stamp
            return {
                "ok": True,
                "pdf": Path(result.print_pdf).name,
                "logical_pages": result.logical_pages,
                "sheets": result.sheets,
                "seconds": round(result.seconds, 2),
                "engine": result.engine,
                "warnings": list(result.warnings),
                "stats": {key: result.stats.get(key)
                          for key in ("headings", "tables", "images", "dialect", "callouts",
                                      "caption_numbers", "references", "reference_warnings",
                                      "embed_warnings", "tasks")
                          if result.stats.get(key)},
            }

    def preflight(self, profile_name: str = "office") -> tuple[int, dict]:
        """Evaluate the last build's finished PDF against a named preflight policy."""
        from . import preflight as preflight_module
        try:
            chosen = preflight_module.profile(profile_name)
        except KeyError as error:
            return 400, {"ok": False, "error": str(error)}
        with self.lock:
            result = self.current_result()
            if result is None:
                return 404, {"ok": False, "error": "nothing built yet — GET /build first"}
            report = result.proof_report
            if report is None:
                return 404, {"ok": False, "error": "the build has no preflight report"}
            verdict = preflight_module.evaluate(report, chosen)
            payload = {"ok": verdict.ok, "profile": verdict.as_dict()}
            return (200 if verdict.ok else 409), payload

    def pdf_bytes(self) -> bytes | None:
        with self.lock:
            result = self.current_result()
            if result is None:
                return None
            try:
                return Path(result.print_pdf).read_bytes()
            except OSError:
                return None

    def print_now(self, *, dry_run: bool = False) -> tuple[int, dict]:
        """Send the last build's PDF to a printer.  Returns ``(http_status, payload)``.

        404 until something has been built (there is nothing to print), and the same print
        path `mdprint print` uses — never a copy of it.  A print failure is reported honestly
        (500, with the reason) rather than raised, so the response is never a traceback.
        """
        with self.lock:
            if self.finished is None:
                return 404, {"ok": False,
                             "error": "nothing built yet — GET /build first"}
            result = self.current_result()
            if result is None:
                return 409, {"ok": False, "error": "the PDF is out of date — GET /build again"}
            reports = printout.print_job_results(self.job, [result],
                                                 printer=self.printer, copies=self.copies,
                                                 dry_run=dry_run)
            failed = [r for r in reports if not r["ok"]]
            payload = {
                "ok": not failed,
                "printer": self.printer or "(system default)",
                "pdf": Path(result.print_pdf).name,
                "results": reports,
            }
            if failed:
                payload["error"] = failed[0]["message"]
                return 500, payload
            first = reports[0] if reports else {}
            payload["status"] = first.get("status", "")
            payload["tool"] = first.get("tool", "")
            return 200, payload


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
    for note in plan["warnings"][:3]:
        lines.append(f"warning    {note}")
    lines += ["", "GET /plan.json   the same as JSON",
              "GET /preflight?profile=print-shop   check the last build's PDF",
              "GET /build       build now, then report",
              "GET /pdf         the PDF of the last build",
              "GET /print       send that PDF to a printer (add ?dry=1 to preview)",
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
            except ValueError as exc:                     # the field table's own message
                self._text(str(exc), 400)
                return
            self._json({"ok": True, "applied": applied, "plan": self.jobs.plan()})
            return
        if route == "/build":
            self._json(self.jobs.build())
            return
        if route == "/preflight":
            profile_name = str(query.get("profile", ["office"])[-1] or "office")
            status, payload = self.jobs.preflight(profile_name)
            self._json(payload, status)
            return
        if route == "/pdf":
            data = self.jobs.pdf_bytes()
            if data is None:
                self._text("nothing built yet — GET /build first", 404)
                return
            self._send(data, "application/pdf")
            return
        if route == "/print":
            want_dry = str(query.get("dry", ["0"])[-1]).lower() in ("1", "true", "yes", "on")
            status, payload = self.jobs.print_now(dry_run=want_dry)
            self._json(payload, status)
            return
        if route in ("/", "/text"):
            self._text(_text_page(self.jobs))
            return
        self._text("not found — try /, /plan.json, /set, /build, /preflight, /pdf, /print", 404)


def make_server(job, *, host: str = "127.0.0.1", port: int = 8765, pages: int = 0,
                style_dir: str | None = None, printer: str | None = None,
                copies: int = 1) -> tuple[ThreadingHTTPServer, JobServer]:
    """A server and its state, not yet started — the caller decides the thread."""
    jobs = JobServer(job, pages=pages, style_dir=style_dir, printer=printer, copies=copies)
    httpd = ThreadingHTTPServer((host, port), _Handler)
    httpd.jobs = jobs                                     # type: ignore[attr-defined]
    return httpd, jobs


def run(job, *, host: str = "127.0.0.1", port: int = 8765, pages: int = 0,
        style_dir: str | None = None, printer: str | None = None, copies: int = 1,
        announce=print) -> None:
    """Serve until interrupted.  `announce` is how the address gets told to a human."""
    httpd, jobs = make_server(job, host=host, port=port, pages=pages, style_dir=style_dir,
                              printer=printer, copies=copies)
    actual = httpd.server_address[1]
    announce(f"mdprint serve on http://{host}:{actual}/ — {jobs.plan()['file'] or 'no file'}")
    if host not in ("127.0.0.1", "localhost"):
        announce(f"  warning: bound to {host}, so anything on the network can reach it")
    announce("  GET / (plan as text) · /plan.json · /set?… · /build · /pdf · /print")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass                     # Ctrl-C stops the server; that is the intended exit
    finally:
        httpd.shutdown()
        httpd.server_close()
