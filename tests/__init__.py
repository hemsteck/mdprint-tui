"""Test package for mdprint (run: python -m unittest discover -s tests -v)."""
import atexit
import os
import tempfile
import time
from pathlib import Path

# The suite must never read or write the user's own settings (saved theme, font
# favourites): point both stores at a scratch folder for the whole run.  Individual
# tests may still override these to prove persistence.
_SCRATCH = tempfile.mkdtemp(prefix="mdprint-tests-")
os.environ.setdefault("MDPRINT_GUI_SETTINGS", os.path.join(_SCRATCH, "gui.json"))
os.environ.setdefault("MDPRINT_FONTS", os.path.join(_SCRATCH, "fonts.json"))
os.environ.pop("MDPRINT_THEME", None)
os.environ.setdefault("MDPRINT_PREWARM", "0")

# --------------------------------------------------------------------------- run lock
# Two test processes at once fight over the same machine: the GUI tests drive a real
# Edge/Chromium and the timing tests measure it.  Running two cost a full afternoon — the
# first plan took 2.96 s instead of 1.13 s, the startup budget missed by 2 ms, and two runs
# hit the 600-second timeout while the other held the browser.  So: one run at a time.
#
# `MDPRINT_NO_TEST_LOCK=1` skips it, `MDPRINT_TEST_LOCK_WAIT=<seconds>` changes the wait
# (default 900; 0 warns and continues instead of waiting).
_LOCK = Path(__file__).resolve().parents[1] / "out" / "_gate" / "tests.lock"
_WAIT_S = float(os.environ.get("MDPRINT_TEST_LOCK_WAIT", "900") or 0)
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
        print("mdprint tests: waiting for the other test run to finish …", flush=True)
        started = time.time()
        while not _try_lock(fd):
            if time.time() - started > _WAIT_S:
                print(f"mdprint tests: still locked after {_WAIT_S:.0f}s — continuing; "
                      "treat timing failures as contention, not regressions")
                os.close(fd)
                return
            time.sleep(1.0)
    try:
        os.truncate(fd, 0)
        os.write(fd, f"pid {os.getpid()}\n".encode())
    except OSError:
        pass
    _lock_fd = fd
    atexit.register(_release)


_acquire()
