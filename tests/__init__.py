"""Test package for mdprint (run: python -m unittest discover -s tests -v)."""
import os
import tempfile

# The suite must never read or write the user's own settings (saved theme, font
# favourites): point both stores at a scratch folder for the whole run.  Individual
# tests may still override these to prove persistence.
_SCRATCH = tempfile.mkdtemp(prefix="mdprint-tests-")
os.environ.setdefault("MDPRINT_GUI_SETTINGS", os.path.join(_SCRATCH, "gui.json"))
os.environ.setdefault("MDPRINT_FONTS", os.path.join(_SCRATCH, "fonts.json"))
os.environ.pop("MDPRINT_THEME", None)
os.environ.setdefault("MDPRINT_PREWARM", "0")
