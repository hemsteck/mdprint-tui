#!/usr/bin/env bash
# Build the portable mdprint Windows executables with PyInstaller.
#
#   packaging/build.sh              # both: one-file exe and one-folder bundle
#   packaging/build.sh --onefile    # only dist/mdprint.exe
#   packaging/build.sh --onefolder  # only dist/mdprint-portable/
#   packaging/build.sh --clean      # wipe build/ and dist/ first, then build both
#
# Run it from git-bash (or any POSIX shell).  It uses the project's virtualenv
# (./.venv/Scripts/python.exe) and writes into ./dist.  Nothing here commits or
# installs; run it after `pip install pyinstaller` (done once, see docs/PORTABLE-EXE.md).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
SPEC="$HERE/mdprint.spec"
PY="$ROOT/.venv/Scripts/python.exe"

if [ ! -x "$PY" ]; then
  echo "error: no virtualenv python at $PY" >&2
  echo "create it with: python -m venv .venv && .venv/Scripts/python.exe -m pip install -e .[dev,qt] pyinstaller" >&2
  exit 1
fi

DO_ONEFILE=0
DO_ONEFOLDER=0
DO_CLEAN=0
for arg in "$@"; do
  case "$arg" in
    --onefile)   DO_ONEFILE=1 ;;
    --onefolder) DO_ONEFOLDER=1 ;;
    --clean)     DO_CLEAN=1 ;;
    -h|--help)
      sed -n '2,12p' "$0"; exit 0 ;;
    *) echo "unknown option: $arg" >&2; exit 2 ;;
  esac
done
if [ "$DO_ONEFILE" -eq 0 ] && [ "$DO_ONEFOLDER" -eq 0 ]; then
  DO_ONEFILE=1
  DO_ONEFOLDER=1
fi

cd "$ROOT"

if [ "$DO_CLEAN" -eq 1 ]; then
  echo "== cleaning build/ and dist/ =="
  rm -rf "$ROOT/build" "$ROOT/dist"
fi

# PyInstaller is a native (non-MSYS) program here: it does not understand /c/... paths,
# so it is invoked with *relative* paths from the repository root.
run_build() {
  local label="$1" onefile="$2"
  echo
  echo "== building $label =="
  MDPRINT_ONEFILE="$onefile" "$PY" -m PyInstaller --noconfirm \
      --distpath dist --workpath build "packaging/mdprint.spec"
}

if [ "$DO_ONEFOLDER" -eq 1 ]; then
  run_build "one-folder: dist/mdprint-portable/" 0
fi
if [ "$DO_ONEFILE" -eq 1 ]; then
  run_build "one-file:   dist/mdprint.exe" 1
fi

echo
echo "== artifacts =="
[ -f "$ROOT/dist/mdprint.exe" ] && ls -lh "$ROOT/dist/mdprint.exe" | awk '{print "  " $NF "  " $5}'
[ -d "$ROOT/dist/mdprint-portable" ] && { du -sh "$ROOT/dist/mdprint-portable" 2>/dev/null | awk '{print "  " $2 "/  " $1}'; ls -lh "$ROOT/dist/mdprint-portable/mdprint.exe" | awk '{print "  " $NF "  " $5}'; }
echo
echo "done."
