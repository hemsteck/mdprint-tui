"""One-off: translate the remaining German GUI text to English, token by token.

Rewrites only the *string literals* listed in MAP (matched by their value), so code,
indentation and formatting stay byte-identical.  Run it, then check for leftovers with
`--report`.

    python tools/translate_gui.py mdprint/gui/app.py mdprint/gui/widgets.py
    python tools/translate_gui.py --report mdprint/gui
"""
from __future__ import annotations

import io
import sys
import tokenize
from pathlib import Path

MAP: dict[str, str] = {
    # ---------------------------------------------------------------- page sources
    "geschätzt": "estimated",
    "geschätzt – über 80 kB": "estimated – over 80 kB",
    "aus dem Cache gezählt": "counted from cache",
    "aus dem Bau": "from the build",
    "gezählt": "counted",
    "manuell": "typed by hand",
    # ---------------------------------------------------------------- menu: file
    "Markdown hinzufügen…": "Add Markdown…",
    "Markdown auswählen": "Choose Markdown",
    "Ordner scannen": "Scan folder",
    "Cache aufräumen…": "Prune cache…",
    "Datei": "File",
    # ---------------------------------------------------------------- menu: job
    "Plan anzeigen": "Show plan",
    "Plan (Ctrl+P)": "Plan (Ctrl+P)",
    "Bauen": "Build",
    "Bauen (Ctrl+B)": "Build (Ctrl+B)",
    "Vorschau aktualisieren": "Refresh preview",
    "Vorschau (Ctrl+R)": "Preview (Ctrl+R)",
    "PDF öffnen": "Open PDF",
    "Kontrollblatt erzeugen…": "Make control sheet…",
    "Kontrollblatt": "Control sheet",
    "Job sichern": "Save job",
    "Job laden": "Load job",
    # ---------------------------------------------------------------- menu: presets
    "Voreinstellungen": "Presets",
    "Voreinstellung aktualisieren": "Update preset",
    "Voreinstellung sichern": "Save preset",
    "Name der Voreinstellung:": "Preset name:",
    "Voreinstellungen importieren": "Import presets",
    "Voreinstellungen exportieren": "Export presets",
    "Löschen": "Delete",
    "Ordner öffnen": "Open folder",
    # ---------------------------------------------------------------- locks
    "Alle Sperren lösen": "Release all locks",
    "keine Werte fest": "no values pinned",
    "[gelöst] ": "[released] ",
    " — Voreinstellungen lassen diesen Wert stehen": " — presets keep this value",
    "Alle Sperren gelöst — Voreinstellungen überschreiben wieder alles.":
        "All locks released — presets overwrite every value again.",
    # ---------------------------------------------------------------- styles
    "Stile": "Styles",
    "Stilübersicht": "Style overview",
    "Stilwahl (Galerie)…": "Pick style (gallery)…",
    "Stilprobe neu setzen": "Redraw style sample",
    "Alle Stilproben vorbereiten": "Prepare all style samples",
    "Stilwahl geöffnet — Stilproben werden bei Bedarf gesetzt.":
        "Style picker open — samples are drawn on demand.",
    "Stilprobe": "Style sample",
    # ---------------------------------------------------------------- window chrome
    "Seitenvorschau": "Page preview",
    "Ausschießplan": "Imposition plan",
    "Geometrie": "Geometry",
    "Protokoll": "Log",
    "Auto-Aktualisierung": "Auto-update",
    "Auto-Vorschau": "Auto-preview",
    "Verzögerung": "Delay",
    "bereit": "ready",
    "wie im Job": "as in the job",
    "wie im job": "as in the job",
    "keine Ausschießung (1 Seite je Blatt)": "no imposition (1 page per sheet)",
    "mdprint bereit — Standard: DIN A4, 1 Seite je Blatt.":
        "mdprint ready — default: DIN A4, two columns.",
    # ---------------------------------------------------------------- control sheet
    "Kontrollblatt:": "Control sheet:",
    "Kontrollblatt: Satzspiegel, Ausschießprüfung, Bericht":
        "Control sheet: guides, imposition check, report",
    "Hilfslinien, Ausschießprüfung, einseitiger Bericht":
        "guides, imposition check, one-sided report",
    "Satzspiegel wird nicht ins PDF gedruckt.": "Guides are not printed into the PDF.",
    "Bericht öffnen": "Open report",
    "Bericht (PDF)": "Report (PDF)",
    "Kontrollblatt…": "Control sheet…",
    "Kontrollblatt fehlgeschlagen": "Control sheet failed",
    "Kontrollblatt meldet Abweichungen – siehe Protokoll ":
        "Control sheet reports deviations — see log ",
    "und Bericht.": "and report.",
    "Kontrollblatt: ": "Control sheet: ",
    # ---------------------------------------------------------------- preview
    "Vorschau rendern…": "Rendering preview…",
    "Vorschau bereit": "Preview ready",
    "Vorschau fehlgeschlagen": "Preview failed",
    "Noch kein PDF vorhanden – bitte zuerst bauen ":
        "No PDF yet — build first ",
    "(Ctrl+B) oder die Auto-Vorschau einschalten.":
        "(Ctrl+B) or switch on auto-preview.",
    "Noch kein PDF vorhanden – bitte bauen.": "No PDF yet — please build.",
    "Auto-Vorschau an: nach jeder Werteänderung wird die erste ":
        "Auto-preview on: after every change the first ",
    "Seite neu gesetzt und ins Vorschaufenster gezeichnet.":
        "page is re-set and drawn into the preview pane.",
    "Auto-Vorschau aus.": "Auto-preview off.",
    "Auto-Vorschau…": "Auto-preview…",
    "Leseseiten": "Reading pages",
    "Druckblatt": "Sheet",
    # ---------------------------------------------------------------- cache
    "mdprint – Cache aufräumen": "mdprint – prune cache",
    "Stilproben und Vorschauen werden bei Bedarf neu gerendert.":
        "Style samples and previews are re-rendered on demand.",
    'Cache geleert – „Neu“ rendert die Stilprobe.':
        "Cache cleared — “New” redraws the style sample.",
    "Alle": "All",
    # ---------------------------------------------------------------- errors
    "Plan fehlgeschlagen": "Plan failed",
    "Plan-Fehler: ": "Plan error: ",
    "Bitte zuerst links eine Voreinstellung wählen.":
        "Pick a preset on the left first.",
    "Bitte zuerst eine Markdown-Datei hinzufügen.": "Add a Markdown file first.",
    "bauen…": "building…",
    "Standard (schreibgeschützt — Änderungen gehen als eigenes Preset ":
        "built-in (read-only — changes are saved as your own preset ",
    "gleichen Namens in den Speicher)": "with the same name)",
    "Standard-Presets lassen sich nicht umbenennen – ":
        "Built-in presets cannot be renamed — ",
    # ---------------------------------------------------------------- about text
    "Standard: DIN A4, 1 Seite je Blatt. Modi: pages · booklet · nup · zine · ":
        "Default: DIN A4, two columns. Modes: pages · booklet · nup · zine · ",
    "16 Stile mit gerenderter Stilprobe und Galerie (Ctrl+G), volle CSS-Kontrolle, ":
        "16 styles with rendered samples and a gallery (Ctrl+G), full CSS control, ",
    "Ausschießen inklusive.": "imposition included.",
    "Presets: links wählen lädt alle Werte, „Aktualisieren“ schreibt sie zurück.":
        "Presets: pick on the left to load them, “Update” writes the values back.",
    "Sperren: „fest“ neben einem Feld — Voreinstellungen lassen diesen Wert stehen.":
        "Locks: “pin” next to a field — presets then keep that value.",
    "Vorschau: Anpassen/Breite/100 %…, Mausrad scrollt, Ziehen verschiebt, ":
        "Preview: fit/width/100 %…, the wheel scrolls, dragging moves, ",
    "Strg+Rad zoomt,": "Ctrl+wheel zooms,",
    "2 Seiten nebeneinander und Hilfslinien (Satzspiegel) ":
        "two pages side by side and guides ",
    "zum Prüfen des Satzspiegels.": "for checking the type area.",
    "Bauen: Ctrl+B · Plan: Ctrl+P · Vorschau: Ctrl+R · ":
        "Build: Ctrl+B · Plan: Ctrl+P · Preview: Ctrl+R · ",
    "Über mdprint": "About mdprint",
    # ---------------------------------------------------------------- leftovers
    "Job laden…": "Load job…",
    "Job sichern…": "Save job…",
    "Auswahl anwenden": "Apply selection",
    "Sichern als…": "Save as…",
    "nutze „Sichern als…“.": "use “Save as…”.",
    "Umbenennen": "Rename",
    "Neuer Name:": "New name:",
    "Anpassen": "Fit",
    "Breite": "Width",
    "aus": "off",
    "Rand": "Margins",
    "Rand + Spalten": "Margins + columns",
    "Rand + Spalten + Zellen": "Margins + columns + cells",
    "alles + mm-Lineale": "everything + mm rulers",
    "Ordner wählen": "Choose folder",
    "Datei wählen": "Choose file",
    "Vorderseite": "Front",
    "Rückseite": "Back",
    "Seite 3": "Page 3",
    "Seite 4": "Page 4",
    "keine Vorschau": "no preview",
    "2 Seiten nebeneinander": "two pages side by side",
    "alle Seiten": "all pages",
    "Hilfslinien (Satzspiegel)": "Guides (type area)",
    "Seite ": "Page ",
    " (nur Ansicht)": " (view only)",
    "keine Stilprobe": "no style sample",
    "wird gesetzt …": "rendering …",
    "Stilwahl — Stilproben vergleichen": "Style picker — compare samples",
    "alle": "all",
    "Alle Stilproben bereitstellen": "Render all style samples",
    "kein Stil gewählt": "no style chosen",
    "Abbrechen": "Cancel",
    "Übernehmen": "Apply",
    "Ausschießen inklusive.\n": "imposition included.\n",
    "Presets: links wählen lädt alle Werte, „Aktualisieren“ schreibt sie zurück.\n":
        "Presets: pick on the left to load them, “Update” writes the values back.\n",
    "Sperren: „fest“ neben einem Feld — Voreinstellungen lassen diesen Wert stehen.\n":
        "Locks: “pin” next to a field — presets then keep that value.\n",
    "Strg+Rad zoomt,\n2 Seiten nebeneinander und Hilfslinien (Satzspiegel) ":
        "Ctrl+wheel zooms,\ntwo pages side by side and guides ",
    "zum Prüfen des Satzspiegels.\n\n": "for checking the type area.\n\n",
    # nested literals inside f-strings (ordinary STRING tokens)
    "Edge/Chrome fehlt!": "Edge/Chrome missing!",
    "Katalogstandard": "catalogue default",
}

#: literal fragments *inside* f-strings (Python 3.12+ tokenises these as
#: FSTRING_MIDDLE), matched exactly as written
F_MAP: dict[str, str] = {
    # ---- log/status lines
    "Stile: ": "Styles: ",
    "Stil ": "style ",
    "Voreinstellung geladen: ": "Preset loaded: ",
    "Voreinstellung aktualisiert: ": "Preset updated: ",
    "Voreinstellung gesichert: ": "Preset saved: ",
    "Voreinstellung umbenannt: ": "Preset renamed: ",
    "Voreinstellung gelöscht: ": "Preset deleted: ",
    " Voreinstellung(en) importiert: ": " preset(s) imported: ",
    "Voreinstellungen exportiert: ": "Presets exported: ",
    "Ordner nicht geöffnet: ": "Folder not opened: ",
    "Stile konnten nicht geladen werden: ": "Styles could not be loaded: ",
    " Markdown-Dateien in ": " Markdown files in ",
    "Datei nicht gefunden: ": "File not found: ",
    "hinzugefügt: ": "added: ",
    # ---- preset dialogs
    "“ ist ein Standard-Preset.\\n\\nDeine Werte werden als eigenes ":
        "” is a built-in preset.\\n\\nYour values are saved as your own ",
    "Preset mit demselben Namen gespeichert und überdecken das ":
        "preset with the same name and shadow the ",
    "Standard-Preset. Fortfahren?": "built-in preset. Continue?",
    "Voreinstellung „": "Delete preset “",
    "“ löschen?": "”?",
    "“ ist ein Standard-Preset und bleibt erhalten.":
        "” is a built-in preset and stays.",
    # ---- guides / page count
    "Satzspiegel-Hilfslinien kommen ins PDF (": "Type-area guides go into the PDF (",
    ") – Kontrolle, ": ") – for checking, ",
    "nicht für den Enddruck": "not for the final print",
    "geschätzt – über ": "estimated – over ",
    "Seitenzahl: Datei über ": "Page count: file over ",
    " kB – Plan bleibt ": " kB – the plan stays ",
    "geschätzt („Bauen“ kennt die echte Zahl).":
        "estimated (“Build” knows the real number).",
    "gezählt": "counted",
    "Seitenzahl ermittelt: ": "Page count: ",
    " logische Seiten (": " logical pages (",
    "Seitenzahl nicht ermittelbar: ": "Page count not obtainable: ",
    # ---- cache
    " Dateien": " files",
    " Dateien)": " files)",
    "Älteste Einträge löschen, bis unter ": "Delete the oldest entries until under ",
    "Wirklich alle ": "Really delete all ",
    " Dateien) löschen?\\n\\n": " files)?\\n\\n",
    # ---- style samples
    "Stilprobe „": "Style sample “",
    "“ nicht gesetzt — „Neu“ rendert sie.": "” not drawn — “New” renders it.",
    "“ aus – „Neu“ rendert sie.": "” off — “New” renders it.",
    "“ wird gesetzt …": "” is being rendered …",
    "Stilprobe nicht möglich: ": "Style sample not possible: ",
    "Stilprobe in ": "Style sample in ",
    "Stilprobe nicht anzeigbar: ": "Style sample not displayable: ",
    "Stilprobe fehlgeschlagen: ": "Style sample failed: ",
    "Stilproben-Anzeige fehlgeschlagen: ": "Style sample display failed: ",
    "Stilproben bereit (": "Style samples ready (",
    " Stile) — Stile ": " styles) — styles ",
    "Stilproben nicht gestartet: ": "Style samples not started: ",
    "Stilproben: ": "Style samples: ",
    " von ": " of ",
    " Stilen ": " styles ",
    "werden im Hintergrund gesetzt …": "are being rendered in the background …",
    " Stile · ": " styles · ",
    " mit fertiger Stilprobe": " with samples ready",
    " Stilproben bereit": " style samples ready",
    # ---- plan / preview / build
    " Eingabe(n) · ": " input(s) · ",
    "Plan mit ": "Plan with ",
    " Seiten (": " pages (",
    "Plan-Fehler: ": "Plan error: ",
    "Auto-Vorschau nicht geplant: ": "Auto-preview not scheduled: ",
    "Auto-Vorschau · ": "Auto-preview · ",
    " Seite(n) · ": " page(s) · ",
    " ms · erste Seite": " ms · first page",
    "Auto-Vorschau in ": "Auto-preview in ",
    "Auto-Vorschau fehlgeschlagen: ": "Auto-preview failed: ",
    "Starte Bau: ": "Starting build: ",
    " · Stil ": " · style ",
    " Datei(en)": " file(s)",
    "Fehler bei ": "Error in ",
    "Vorschau: ": "Preview: ",
    " Seiten, ": " pages, ",
    "Vorschau fehlgeschlagen: ": "Preview failed: ",
    # ---- control sheet
    "Kontrollblatt ": "Control sheet ",
    " Zellen korrekt, ": " cells correct, ",
    " planmäßig leer, ": " planned blank, ",
    " abweichend": " deviating",
    "Kontrollblatt fehlgeschlagen: ": "Control sheet failed: ",
    "Bericht konnte nicht geöffnet werden: ": "Report could not be opened: ",
    # ---- jobs / files
    "geöffnet: ": "opened: ",
    "Öffnen fehlgeschlagen: ": "Opening failed: ",
    "Job gesichert: ": "Job saved: ",
    "Sichern fehlgeschlagen: ": "Saving failed: ",
    "Job konnte nicht geladen werden: ": "Job could not be loaded: ",
    "Job geladen: ": "Job loaded: ",
    " Fehler": " errors",
    # ---- sheet map / preview chrome
    "Blatt ": "Sheet ",
    " je Druckseite": " per printed page",
    " weitere Blätter": " more sheets",
    "  ·  von ": "  ·  of ",
    " – „alle Seiten“ zum Blättern": " – “all pages” to page through",
    "Seite ": "Page ",
    "Preset gesichert: ": "Preset saved: ",
}


def requote(literal: str, new_value: str) -> str:
    """Re-emit a string literal with the same prefix and quoting style."""
    prefix = ""
    body = literal
    while body and body[0] in "fFbBrRuU":
        prefix += body[0]
        body = body[1:]
    triple = body.startswith('"""') or body.startswith("'''")
    quote = body[:3] if triple else body[0]
    escaped = new_value.replace("\\", "\\\\")
    if triple:
        escaped = escaped.replace(quote, "\\" + quote[0])
    else:
        escaped = escaped.replace(quote, "\\" + quote).replace("\n", "\\n")
    return f"{prefix}{quote}{escaped}{quote}"


def rewrite(path: Path) -> int:
    """Replace mapped string literals in place; returns how many were changed."""
    src = path.read_text(encoding="utf-8")
    lines = src.splitlines(keepends=True)
    offsets: list[int] = []
    acc = 0
    for line in lines:
        offsets.append(acc)
        acc += len(line)

    def offset(rc: tuple[int, int]) -> int:
        row, col = rc
        return offsets[row - 1] + col if row - 1 < len(offsets) else len(src)

    edits: list[tuple[int, int, str]] = []
    for tok in tokenize.generate_tokens(io.StringIO(src).readline):
        if tok.type == tokenize.STRING:
            try:
                value = eval(tok.string)
            except Exception:
                continue
            if isinstance(value, str) and value in MAP:
                edits.append((offset(tok.start), offset(tok.end),
                              requote(tok.string, MAP[value])))
        elif tok.type == tokenize.FSTRING_MIDDLE and tok.string in F_MAP:
            # only the literal text changes; the {…} parts are separate tokens and are
            # copied through untouched
            edits.append((offset(tok.start), offset(tok.end), F_MAP[tok.string]))
    if not edits:
        return 0
    result: list[str] = []
    cursor = 0
    for start, end, text in edits:
        result.append(src[cursor:start])
        result.append(text)
        cursor = end
    result.append(src[cursor:])
    new_src = "".join(result)
    if new_src != src:
        path.write_text(new_src, encoding="utf-8")
    return len(edits)


def report(root: Path) -> int:
    """List German-looking strings that are still in the tree."""
    import re
    words = re.compile(
        r"(?i)(\b(der|die|das|den|dem|des|und|oder|nicht|noch|kein|keine|ist|sind|wird|"
        r"werden|hat|haben|kann|können|muss|mit|von|zum|zur|auf|aus|bei|nach|vor|alle|"
        r"mehr|nur|auch|bitte|dann|also|wenn|falls)\b|ä|ö|ü|ß|Seite|Stil|Bau|Vorschau|"
        r"Datei|Ordner|Sperre|Fehler|geladen|gesichert|bereit|Protokoll|Geometrie|"
        r"Kontroll|Voreinstellung|Ausgabe|Eingabe|Modus|Rand|Spalte|Zeile|Schrift|"
        r"Überschrift|Tabelle|Blatt|Bogen|Falz|Schnitt|Hilfslinien|Bericht|Wert|Zeichen|"
        r"Ansicht|Laden|Sichern|Öffnen|Schließen|Abbrechen|Neu|Entfernen|Anwenden)")
    total = 0
    for path in sorted(root.rglob("*.py")):
        src = path.read_text(encoding="utf-8")
        hits = []
        for tok in tokenize.generate_tokens(io.StringIO(src).readline):
            if tok.type != tokenize.STRING:
                continue
            try:
                value = eval(tok.string)
            except Exception:
                continue
            if isinstance(value, str) and len(value) >= 3 and words.search(value):
                hits.append((tok.start[0], value.replace("\n", " ")[:100]))
        if hits:
            print(f"--- {path}")
            total += len(hits)
            for line, value in hits:
                print(f"{line:5} | {value}")
    print(f"{total} German-looking strings left")
    return total


def fragments(paths: list[Path]) -> int:
    """List the German-looking literal fragments inside f-strings (for F_MAP)."""
    import re
    words = re.compile(
        r"(?i)(\b(der|die|das|den|dem|des|und|oder|nicht|noch|kein|keine|ist|sind|wird|"
        r"werden|hat|haben|kann|können|muss|mit|von|zum|zur|auf|aus|bei|nach|vor|alle|"
        r"mehr|nur|auch|bitte|dann|also|wenn|falls)\b|ä|ö|ü|ß|Seite|Stil|Bau|Vorschau|"
        r"Datei|Ordner|Sperre|Fehler|geladen|gesichert|bereit|Protokoll|Geometrie|"
        r"Kontroll|Voreinstellung|Ausgabe|Eingabe|Modus|Rand|Spalte|Zeile|Schrift|"
        r"Überschrift|Tabelle|Blatt|Bogen|Falz|Schnitt|Hilfslinien|Bericht|Wert|Zeichen|"
        r"Ansicht|Laden|Sichern|Öffnen|Schließen|Abbrechen|Neu|Entfernen|Anwenden)")
    total = 0
    for path in paths:
        src = path.read_text(encoding="utf-8")
        hits = []
        for tok in tokenize.generate_tokens(io.StringIO(src).readline):
            if tok.type != tokenize.FSTRING_MIDDLE:
                continue
            if words.search(tok.string):
                hits.append((tok.start[0], tok.string))
        if hits:
            print(f"--- {path}")
            total += len(hits)
            for line, text in hits:
                print(f"{line:5} | {text!r}")
    print(f"{total} fragments left")
    return total


if __name__ == "__main__":
    args = sys.argv[1:]
    if args and args[0] == "--report":
        raise SystemExit(0 if report(Path(args[1] if len(args) > 1 else ".")) == 0 else 1)
    if args and args[0] == "--fragments":
        fragments([Path(p) for p in args[1:]])
        raise SystemExit(0)
    for name in args:
        path = Path(name)
        print(f"{path}: {rewrite(path)} strings translated")
