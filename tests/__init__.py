"""Test package for mdprint (run: python -m unittest discover -s tests -v)."""
import atexit
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

# The suite must never read or write the user's own settings (saved theme, font
# favourites): point both stores at a scratch folder for the whole run.  Individual
# tests may still override these to prove persistence.
_SCRATCH = tempfile.mkdtemp(prefix="mdprint-tests-")
os.environ.setdefault("MDPRINT_GUI_SETTINGS", os.path.join(_SCRATCH, "gui.json"))
os.environ.setdefault("MDPRINT_FONTS", os.path.join(_SCRATCH, "fonts.json"))
os.environ.setdefault("MDPRINT_PRINTLOG", os.path.join(_SCRATCH, "printlog.jsonl"))
os.environ.pop("MDPRINT_THEME", None)
os.environ.setdefault("MDPRINT_PREWARM", "0")
# A widget test wants a window and nothing else — no debounced plan, no page count, no
# prewarm, no browser probe.  Without this a suite of Tk windows in one process stalls in
# `setUp` on work that was never about the code under test (see gui/app.py::TEST_MODE).
os.environ.setdefault("MDPRINT_TEST_MODE", "1")

# --------------------------------------------------------------------- per-test watchdog
# One hung test used to stall the entire suite (and did it silently: three runs died with no
# summary line at all).  Every test now gets a bound; when it is exceeded the *name* of the test
# is printed before exiting, so a stall can be reported instead of guessed at.
import threading  # noqa: E402
import unittest as _unittest  # noqa: E402

_TEST_TIMEOUT_S = float(os.environ.get("MDPRINT_TEST_TIMEOUT", "180") or 0)
_original_run = _unittest.TestCase.run


def _run_with_watchdog(self, result=None):
    if _TEST_TIMEOUT_S <= 0:
        return _original_run(self, result)

    def bail() -> None:
        # A stack dump turns "it hangs" into "it is blocked here": the one thing a watchdog is
        # for.  Printed for every thread, because the interesting frame is often a worker.
        print(f"\nmdprint tests: {self.id()} exceeded {_TEST_TIMEOUT_S:.0f}s and was stopped "
              "(MDPRINT_TEST_TIMEOUT=0 disables the bound)", flush=True)
        frames = sys._current_frames()
        for thread in threading.enumerate():
            frame = frames.get(thread.ident)
            print(f"  --- thread {thread.name} ({'daemon' if thread.daemon else 'main'}) ---",
                  flush=True)
            if frame is not None:
                traceback.print_stack(frame)
        os._exit(3)                  # a blocked Tk or browser call cannot be unwound politely

    watchdog = threading.Timer(_TEST_TIMEOUT_S, bail)
    watchdog.daemon = True
    watchdog.start()
    try:
        return _original_run(self, result)
    finally:
        watchdog.cancel()
        # Release the callback and its test case on this thread before Tk teardown.
        watchdog.join()


_unittest.TestCase.run = _run_with_watchdog

# --------------------------------------------------------------------------- run lock
# Two test processes at once fight over the same machine: the GUI tests drive a real
# Edge/Chromium and the timing tests measure it.  Running two cost a full afternoon — the
# first plan took 2.96 s instead of 1.13 s, the startup budget missed by 2 ms, and two runs
# hit the 600-second timeout while the other held the browser.  So: one run at a time.
#
# `MDPRINT_NO_TEST_LOCK=1` skips it, `MDPRINT_TEST_LOCK_WAIT=<seconds>` changes the wait
# (default 900; 0 warns and continues instead of waiting).
_LOCK = Path(__file__).resolve().parents[1] / "out" / "_gate" / "tests.lock"
_WAIT_S = float(os.environ.get("MDPRINT_TEST_LOCK_WAIT", "180") or 0)
_lock_fd: int | None = None


def _try_lock(fd: int) -> bool:
    """An exclusive lock on the first byte of `fd`, or False if another run holds it."""
    try:
        import msvcrt
    except ImportError:                                    # POSIX
        import fcntl
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            return False
    try:
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        return True
    except OSError:
        return False


def _release() -> None:
    global _lock_fd
    if _lock_fd is None:
        return
    try:
        import msvcrt
        os.lseek(_lock_fd, 0, os.SEEK_SET)
        msvcrt.locking(_lock_fd, msvcrt.LK_UNLCK, 1)
    except (ImportError, OSError):
        pass
    try:
        os.close(_lock_fd)
    except OSError:
        pass
    _lock_fd = None


def _holder(fd: int | None = None) -> tuple[int, float] | None:
    """(pid, seconds held) of the run that wrote the lock file, if it can be read.

    The file is byte-locked by its owner, so a plain read can fail on Windows: when we have
    our own descriptor on it, read *through* that instead (the lock does not block it).
    """
    text: list[str] = []
    try:
        if fd is not None:
            os.lseek(fd, 0, os.SEEK_SET)
            raw = os.read(fd, 64).decode("utf-8", "replace")
            text = raw.split()
        else:
            text = _LOCK.read_text(encoding="utf-8", errors="replace").split()
    except OSError:
        return None
    if not text:
        return None
    # two formats: the old "pid <n>", and "<pid> <start-epoch>"
    if text[0] == "pid" and len(text) > 1 and text[1].isdigit():
        return int(text[1]), 0.0
    if not text[0].isdigit():
        return None
    seconds = 0.0
    if len(text) > 1:
        try:
            seconds = max(0.0, time.time() - float(text[1]))
        except ValueError:
            seconds = 0.0
    return int(text[0]), seconds


def _alive(pid: int) -> bool:
    """Is that process still running?  (A killed run leaves its lock file behind.)"""
    if pid <= 0:
        return False
    if os.name == "nt":
        import subprocess
        try:
            out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"],
                                 capture_output=True, text=True, timeout=10).stdout
        except (OSError, subprocess.SubprocessError):
            return True                    # cannot tell: assume alive, never steal blindly
        return str(pid) in out
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _acquire() -> None:
    global _lock_fd
    if os.environ.get("MDPRINT_NO_TEST_LOCK"):
        return
    try:
        _LOCK.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(_LOCK), os.O_RDWR | os.O_CREAT, 0o644)
    except OSError:
        return                     # no writable out/: not worth failing a test run over
    if not _try_lock(fd):
        if _WAIT_S <= 0:
            print("mdprint tests: another run holds the lock and waiting is off — "
                  "treat timing failures below as contention, not regressions")
            os.close(fd)
            return
        holder = _holder(fd)
        who = f" (pid {holder[0]}, running {holder[1] / 60:.0f} min)" if holder else ""
        print(f"mdprint tests: waiting for the other test run to finish …{who}", flush=True)
        started = time.time()
        checked = 0.0
        while not _try_lock(fd):
            # A run that was killed leaves its lock file behind; the OS lock usually dies
            # with it, but if the file is unheld and its pid is gone it is stale and must
            # not cost the next run its whole wait.  Probing liveness spawns a process, so
            # it happens at most every 10 s, not every second.
            if time.time() - started - checked > 10:
                checked = time.time() - started
                holder = _holder(fd)
                if holder and not _alive(holder[0]):
                    print(f"mdprint tests: pid {holder[0]} is gone — breaking its stale lock")
                    try:
                        os.truncate(fd, 0)
                    except OSError:
                        pass
                    if _try_lock(fd):
                        break
            if time.time() - started > _WAIT_S:
                print(f"mdprint tests: still locked after {_WAIT_S:.0f}s — continuing; "
                      "treat timing failures as contention, not regressions")
                os.close(fd)
                return
            time.sleep(1.0)
    try:
        os.truncate(fd, 0)
        os.write(fd, f"{os.getpid()} {int(time.time())}\n".encode())
    except OSError:
        pass
    _lock_fd = fd
    atexit.register(_release)


_acquire()
