"""One headless Chromium kept alive for the process, driven over CDP.

Launching Edge costs ~2 s of start-up for every render — the page itself prints in a
fraction of that.  This module starts a single headless browser (on a free port, with
its own profile inside the cache) and prints documents through it with
``Page.printToPDF``, so previews, style samples and builds share one warm renderer.

No third-party dependency: CDP needs a WebSocket, and the workspace has none installed,
so the small client below speaks RFC 6455 itself (text frames, masking, 16/64-bit
lengths, ping/pong, close, fragmentation).

Everything degrades: if the browser cannot be started or a CDP call fails, callers fall
back to the cold one-shot path in ``render.render_pdf``.
"""
from __future__ import annotations

import base64
import contextlib
import hashlib
import json
import os
import socket
import struct
import subprocess
import threading
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
OP_TEXT, OP_CLOSE, OP_PING, OP_PONG = 0x1, 0x8, 0x9, 0xA


class CdpError(RuntimeError):
    pass


class DocumentLoadError(CdpError):
    """Chromium refused or failed to load the requested print document."""


# --------------------------------------------------------------------- websocket
class _Ws:
    """Minimal WebSocket client: text frames only, one request at a time."""

    def __init__(self, url: str, timeout: float = 60.0):
        parts = urlsplit(url)
        self.host = parts.hostname or "127.0.0.1"
        self.port = parts.port or 80
        self.path = parts.path or "/"
        self.timeout = timeout
        self.sock = socket.create_connection((self.host, self.port), timeout)
        self._handshake(url)
        self._buf = b""
        self._events: list[dict] = []

    def _handshake(self, url: str) -> None:
        key = base64.b64encode(os.urandom(16)).decode()
        request = (f"GET {self.path} HTTP/1.1\r\n"
                   f"Host: {self.host}:{self.port}\r\n"
                   f"Upgrade: websocket\r\nConnection: Upgrade\r\n"
                   f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n")
        self.sock.sendall(request.encode())
        raw = b""
        while b"\r\n\r\n" not in raw:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise CdpError("websocket handshake closed early")
            raw += chunk
        head, _, rest = raw.partition(b"\r\n\r\n")
        self._buf = rest
        status = head.split(b"\r\n", 1)[0].decode("latin-1")
        if "101" not in status:
            raise CdpError(f"websocket handshake failed: {status}")
        expect = base64.b64encode(
            hashlib.sha1((key + WS_GUID).encode()).digest()).decode()
        if expect.lower().encode() not in head.lower():
            raise CdpError("websocket handshake: bad Sec-WebSocket-Accept")

    # -- framing ---------------------------------------------------------------
    def _send_frame(self, payload: bytes, opcode: int = OP_TEXT) -> None:
        header = bytearray([0x80 | opcode])
        mask = os.urandom(4)
        n = len(payload)
        if n < 126:
            header.append(0x80 | n)
        elif n < 1 << 16:
            header.append(0x80 | 126)
            header += struct.pack(">H", n)
        else:
            header.append(0x80 | 127)
            header += struct.pack(">Q", n)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.sock.sendall(bytes(header) + mask + masked)

    def _read(self, n: int) -> bytes:
        while len(self._buf) < n:
            chunk = self.sock.recv(max(4096, n - len(self._buf)))
            if not chunk:
                raise CdpError("websocket closed")
            self._buf += chunk
        out, self._buf = self._buf[:n], self._buf[n:]
        return out

    def recv_text(self, deadline: float) -> str:
        """Next text message, answering pings; ignores binary frames."""
        frames: list[bytes] = []
        while True:
            if time.monotonic() > deadline:
                raise CdpError("websocket read timed out")
            self.sock.settimeout(max(0.05, min(self.timeout, deadline - time.monotonic())))
            b1, b2 = self._read(2)
            opcode = b1 & 0x0F
            masked = bool(b2 & 0x80)
            length = b2 & 0x7F
            if length == 126:
                length = struct.unpack(">H", self._read(2))[0]
            elif length == 127:
                length = struct.unpack(">Q", self._read(8))[0]
            mask = self._read(4) if masked else b"\x00\x00\x00\x00"
            payload = self._read(length) if length else b""
            if masked:
                payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
            if opcode == OP_PING:
                with contextlib.suppress(Exception):
                    self._send_frame(payload, OP_PONG)
                continue
            if opcode == OP_PONG:
                continue
            if opcode == OP_CLOSE:
                raise CdpError("websocket closed by peer")
            frames.append(payload)
            if b1 & 0x80:                      # FIN: message complete
                return b"".join(frames).decode("utf-8", "replace")

    def call(self, method: str, params: dict | None = None, *,
             session: str | None = None, deadline: float) -> dict:
        msg_id = self._next_id()
        message = {"id": msg_id, "method": method, "params": params or {}}
        if session:
            message["sessionId"] = session
        self._send_frame(json.dumps(message).encode())
        while True:
            reply = json.loads(self.recv_text(deadline))
            if reply.get("id") == msg_id:
                if "error" in reply:
                    raise CdpError(f"{method}: {reply['error'].get('message')}")
                return reply.get("result", {})
            self._events.append(reply)          # keep events for wait_event()

    def wait_event(self, method: str, *, session: str | None = None,
                   params: dict | None = None, deadline: float) -> dict:
        def matches(event):
            return (event.get("method") == method
                    and (session is None or event.get("sessionId") == session)
                    and all(event.get("params", {}).get(key) == value
                            for key, value in (params or {}).items()))

        for i, event in enumerate(self._events):
            if matches(event):
                return self._events.pop(i)
        while True:
            reply = json.loads(self.recv_text(deadline))
            if matches(reply):
                return reply
            self._events.append(reply)

    def forget_session(self, session: str) -> None:
        self._events[:] = [event for event in self._events if event.get("sessionId") != session]

    _counter = 0

    def _next_id(self) -> int:
        _Ws._counter += 1
        return _Ws._counter

    def close(self) -> None:
        with contextlib.suppress(Exception):
            self._send_frame(b"", OP_CLOSE)
        with contextlib.suppress(Exception):
            self.sock.close()


# ------------------------------------------------------------------- warm browser
def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class WarmBrowser:
    """A headless Chromium kept alive between renders.

    ``print_pdf`` opens a page target per document, waits for the load event and calls
    ``Page.printToPDF`` with ``preferCSSPageSize`` so the injected ``@page`` size (the
    A7/A4 geometry mdprint computes) decides the paper size, exactly like the
    ``--print-to-pdf`` one-shot path does.
    """

    def __init__(self, browser: str | Path, profile_dir: str | Path, *,
                 start_timeout: float = 40.0, call_timeout: float = 420.0,
                 flags: list[str] | None = None):
        self.exe = Path(browser)
        self.profile_dir = Path(profile_dir)
        self.start_timeout = start_timeout
        self.call_timeout = call_timeout
        self.flags = flags or []
        self.port: int | None = None
        self.proc: subprocess.Popen | None = None
        self._ws: _Ws | None = None
        self._lock = threading.RLock()
        self._stderr_path: Path | None = None
        self._stderr_file = None
        self.attempts = 0
        self.max_attempts = 2
        self.starts = 0
        self.renders = 0
        self.pids: list[int] = []              # every browser process this instance ran
        with _LOCK:                            # so exit/teardown can stop every instance
            _INSTANCES.append(self)

    # -- lifecycle -------------------------------------------------------------
    def start(self) -> None:
        """Start the browser; a profile left locked by a crashed run is sidestepped.

        Chromium refuses to start on a profile another process holds (exit 21), so a
        failed first attempt retries once with a fresh profile directory instead of
        taking the whole render path down with it.
        """
        base = Path(self.profile_dir)
        try:
            self._start_once(base)
            return
        except CdpError:
            if self.attempts >= self.max_attempts:
                raise
            self.attempts += 1
            # a retry must not repeat the same failure: the second attempt stops asking
            # Chromium to choose and pins a free port explicitly
            self._auto_port = False
            self._start_once(base.with_name(f"{base.name}-{self.attempts}"))

    def _start_once(self, profile_dir: Path) -> None:
        with self._lock:
            if self.alive():
                return
            self.profile_dir = Path(profile_dir)
            self.profile_dir.mkdir(parents=True, exist_ok=True)
            # Let Chromium pick the debugging port and read it back out of its own
            # profile (`DevToolsActivePort`).  Probing a port we chose ourselves is not
            # an identity check: on a machine with another Chrome/Edge running, that
            # probe can answer from *that* browser, and then `Target.createTarget`
            # creates tabs in someone else's session and attaching fails with
            # "No target with given id found".  The profile file is written by the
            # process we launched, so the endpoint is ours by construction.
            auto_port = getattr(self, "_auto_port", True)
            chosen = 0 if auto_port else free_port()
            self.port = chosen
            args = [str(self.exe), "--headless=new", "--disable-gpu", "--no-first-run",
                    "--no-default-browser-check", "--disable-extensions", "--disable-sync",
                    "--allow-file-access-from-files", "--font-render-hinting=none",
                    "--force-color-profile=srgb", "--disable-background-timer-throttling",
                    "--hide-scrollbars", "--disable-features=Translate,MediaRouter",
                    "--remote-allow-origins=*",
                    f"--remote-debugging-port={chosen}",
                    f"--user-data-dir={self.profile_dir}",
                    "about:blank"]
            if os.name != "nt":
                args.insert(2, "--no-sandbox")
            # extra flags are filtered: the one-shot set contains --headless and
            # --print-to-pdf switches that make a long-lived browser exit at once
            forbidden = ("--headless", "--print-to-pdf", "--user-data-dir",
                         "--remote-debugging-port", "--run-all-compositor")
            for flag in self.flags:
                if not flag.startswith(forbidden) and flag not in args:
                    args.append(flag)
            creation = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            self._stderr_path = self.profile_dir / "chromium-stderr.log"
            with contextlib.suppress(Exception):      # a retried start reuses the slot
                if self._stderr_file is not None:
                    self._stderr_file.close()
            self._stderr_file = open(self._stderr_path, "w", encoding="utf-8",
                                     errors="replace")
            self.proc = subprocess.Popen(args, stdout=subprocess.DEVNULL,
                                         stderr=self._stderr_file,
                                         creationflags=creation,
                                         start_new_session=os.name != "nt")
            self.starts += 1
            self.pids.append(self.proc.pid)
            with _LOCK:
                _PIDS.append(self.proc.pid)
            deadline = time.monotonic() + self.start_timeout
            url = None
            while time.monotonic() < deadline:
                code = self.proc.poll()
                if code is not None:
                    detail = self._stderr_tail()
                    self.stop()
                    raise CdpError(f"browser exited immediately ({code}){detail}")
                url = self._browser_ws_url()
                if url:
                    break
                time.sleep(0.15)
            if not url:
                detail = self._stderr_tail()
                self.stop()
                raise CdpError(f"browser did not expose a CDP endpoint{detail}")
            self._ws = _Ws(url, timeout=self.call_timeout)
    def _stderr_tail(self, limit: int = 600) -> str:
        path = getattr(self, "_stderr_path", None)
        if not path or not Path(path).is_file():
            return ""
        text = Path(path).read_text(encoding="utf-8", errors="replace").strip()
        return f"\nstderr: {text[-limit:]}" if text else ""

    def _devtools_port(self) -> int | None:
        """The port our browser actually opened, as written into its own profile.

        Chromium drops a `DevToolsActivePort` file into the profile directory when it
        starts with `--remote-debugging-port=0`; the first line is the port.  Reading
        that file back is what makes the endpoint unambiguously this browser's.
        """
        try:
            lines = (Path(self.profile_dir) / "DevToolsActivePort").read_text(
                encoding="utf-8", errors="replace").splitlines()
            return int(lines[0].strip())
        except Exception:
            return None

    def _browser_ws_url(self) -> str | None:
        # prefer the browser's own statement of its port; the pre-chosen port is only
        # a fallback for a build that does not write the file
        port = self._devtools_port() or self.port
        if not port:
            return None
        self.port = port
        try:
            with urllib.request.urlopen(
                    f"http://127.0.0.1:{port}/json/version", timeout=2) as resp:
                data = json.loads(resp.read().decode("utf-8", "replace"))
            return data.get("webSocketDebuggerUrl")
        except Exception:
            return None

    def alive(self) -> bool:
        return bool(self.proc and self.proc.poll() is None and self._ws is not None)

    def stop(self) -> None:
        """Close the browser and kill its whole process tree.

        ``Browser.close`` plus ``Popen.wait`` is not enough: Chromium's child processes
        outlive the parent and keep the profile directory locked, which makes the next
        start fail with "profile in use" (exit 21).  The tree is killed explicitly.
        """
        with self._lock:
            if self._ws is not None:
                with contextlib.suppress(Exception):
                    self._ws.call("Browser.close", deadline=time.monotonic() + 3)
                self._ws.close()
                self._ws = None
            if self.proc is not None:
                pid = self.proc.pid
                with contextlib.suppress(Exception):
                    self.proc.wait(timeout=5)
                if self.proc.poll() is None:
                    self._kill_tree(pid)
                self.proc = None
            with contextlib.suppress(Exception):
                if self._stderr_file is not None:
                    self._stderr_file.close()
                    self._stderr_file = None
            with contextlib.suppress(Exception):
                import shutil
                shutil.rmtree(self.profile_dir, ignore_errors=True)

    @staticmethod
    def _kill_tree(pid: int) -> None:
        """Kill a process and its children (Windows: taskkill /T, POSIX: the group)."""
        with contextlib.suppress(Exception):
            if os.name == "nt":
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)],
                               capture_output=True, timeout=10)
            else:
                import signal
                os.killpg(pid, signal.SIGKILL)

    # -- rendering -------------------------------------------------------------
    def print_pdf(self, html_path: str | Path, out_pdf: str | Path, *,
                  timeout: float | None = None) -> dict:
        """Print one local HTML file to PDF, restarting a dead browser once."""
        try:
            return self._print_once(html_path, out_pdf, timeout=timeout)
        except DocumentLoadError:
            raise
        except CdpError:
            # a dropped socket or a browser that died mid-session gets one restart
            self.stop()
            self.attempts = 0
            return self._print_once(html_path, out_pdf, timeout=timeout)

    def _print_once(self, html_path: str | Path, out_pdf: str | Path, *,
                    timeout: float | None = None) -> dict:
        """Print one local HTML file to PDF through the warm browser."""
        html_path = Path(html_path).resolve()
        out_pdf = Path(out_pdf).resolve()
        out_pdf.parent.mkdir(parents=True, exist_ok=True)
        limit = timeout or self.call_timeout
        with self._lock:
            started = time.perf_counter()
            if not self.alive():
                self.start()
            ws = self._ws
            assert ws is not None
            deadline = time.monotonic() + limit
            target = None
            attached = None
            try:
                # A target can disappear between create and attach while the browser is
                # still settling right after start (or when another session closes it).
                # Retry the *target* — restarting the browser for this costs a cold
                # start and inflates the start count for no reason.
                last_error: Exception | None = None
                for attempt in range(3):
                    target = ws.call("Target.createTarget", {"url": "about:blank"},
                                     deadline=deadline)["targetId"]
                    try:
                        attached = ws.call("Target.attachToTarget",
                                           {"targetId": target, "flatten": True},
                                           deadline=deadline)["sessionId"]
                        ws.call("Page.enable", session=attached, deadline=deadline)
                        ws.call("Page.setLifecycleEventsEnabled", {"enabled": True},
                                session=attached, deadline=deadline)
                        break
                    except CdpError as exc:
                        last_error = exc
                        if attached:
                            with contextlib.suppress(Exception):
                                ws.forget_session(attached)
                            attached = None
                        with contextlib.suppress(Exception):
                            ws.call("Target.closeTarget", {"targetId": target},
                                    deadline=time.monotonic() + 3)
                        target = None
                        time.sleep(0.1 * (attempt + 1))
                if not attached:
                    raise CdpError(f"could not attach to a page target ({last_error})")
                navigation = ws.call("Page.navigate", {"url": html_path.as_uri()},
                                     session=attached, deadline=deadline)
                if navigation.get("errorText") or not navigation.get("loaderId"):
                    raise DocumentLoadError(
                        f"Could not load print document: {navigation.get('errorText', html_path)}")
                ws.wait_event("Page.lifecycleEvent", session=attached, deadline=deadline,
                              params={"name": "load", "loaderId": navigation["loaderId"],
                                      "frameId": navigation["frameId"]})
                result = None
                for print_attempt in range(2):
                    try:
                        result = ws.call(
                            "Page.printToPDF",
                            {"printBackground": True, "preferCSSPageSize": True,
                             "generateDocumentOutline": True,
                             "displayHeaderFooter": False,
                             "marginTop": 0, "marginBottom": 0, "marginLeft": 0, "marginRight": 0},
                            session=attached, deadline=deadline)
                        break
                    except CdpError:
                        if print_attempt:
                            raise
                        time.sleep(0.15)
                data = base64.b64decode(result["data"])
            finally:
                if target:
                    with contextlib.suppress(Exception):
                        ws.call("Target.closeTarget", {"targetId": target},
                                deadline=time.monotonic() + 5)
                if attached:
                    ws.forget_session(attached)
            if len(data) < 600:
                raise CdpError(f"CDP produced no usable PDF ({len(data)} bytes)")
            out_pdf.write_bytes(data)
            self.renders += 1
            return {"engine": f"{self.exe.name} (warm, {time.perf_counter() - started:.2f}s)",
                    "path": out_pdf, "bytes": len(data), "stderr": ""}


# --------------------------------------------------------------------- singleton
_LOCK = threading.RLock()
_WARM: WarmBrowser | None = None
#: every instance in this process and every browser PID it started, held *strongly*:
#: a collected instance must never leave an orphan browser behind (the OS process
#: outlives the Python object, and a weakref would let it slip past exit cleanup)
_INSTANCES: list[WarmBrowser] = []
_PIDS: list[int] = []

DISABLE_ENV = "MDPRINT_WARM_BROWSER"


def disabled() -> bool:
    return os.environ.get(DISABLE_ENV, "").strip().lower() in ("0", "off", "no", "false")


def get_warm(browser: str | Path | None = None, profile_dir: str | Path | None = None,
             flags: list[str] | None = None) -> WarmBrowser:
    """The process-wide warm browser (started on first use)."""
    global _WARM
    from . import render
    with _LOCK:
        exe = render.find_browser(browser)
        if exe is None:
            raise CdpError("no Chromium-based browser found")
        if _WARM is not None and _WARM.exe != Path(exe):
            stop_warm()
        if _WARM is None:
            # a per-process profile: a crashed run must never leave a lock that blocks
            # the next one (Edge exits immediately when its profile is in use)
            profile = profile_dir or (Path(__file__).resolve().parent.parent / ".cache"
                                      / f"warm-profile-{os.getpid()}")
            _WARM = WarmBrowser(exe, profile, flags=flags or render.browser_flags(exe))
            import atexit
            atexit.register(stop_all)
        return _WARM


def stop_all() -> None:
    """Stop every warm browser in this process (the singleton and any ad-hoc one).

    Two sweeps: every instance is asked to stop, then every browser PID this process ever
    started is killed by tree.  The second sweep matters because a browser outlives the
    Python object that launched it — a collected instance would otherwise leave an orphan
    process holding its profile (and RAM) behind.
    """
    with _LOCK:
        instances = list(_INSTANCES)
        pids = list(_PIDS)
    for browser in instances:
        with contextlib.suppress(Exception):
            browser.stop()
    for pid in pids:
        with contextlib.suppress(Exception):
            WarmBrowser._kill_tree(pid)
    with _LOCK:
        _PIDS[:] = []


def stop_warm() -> None:
    global _WARM
    with _LOCK:
        if _WARM is not None:
            _WARM.stop()
            _WARM = None
    stop_all()


def stats() -> dict:
    with _LOCK:
        if _WARM is None:
            return {"running": False, "starts": 0, "renders": 0}
        return {"running": _WARM.alive(), "starts": _WARM.starts,
                "renders": _WARM.renders, "port": _WARM.port}
