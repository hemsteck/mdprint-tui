---
title: mdprint Beispieldokument
subtitle: Booklet, A4-Spalten und Fold-Modi prüfen
author: Hermes
date: 2026-11-25
---

# Beispiel: Technische Notizen

Dieses Markdown wird mit einem **auswählbaren CSS-Profil** in verschiedene
Druckformate umgewandelt. Die *Quelldatei* bleibt unverändert.

## Nummerierung und Einzüge

1. Erster Schritt
2. Zweiter Schritt
   - Detail A
   - Detail B
      - Verschachteltes Detail
3. Dritter Schritt

- [x] Erledigter Punkt
- [ ] Offener Punkt

## Tabelle

| Format | Breite | Höhe | Druck |
|---|---:|---:|---|
| A4 | 297 mm | 210 mm | Duplex |
| A6 | 148,5 mm | 105 mm | Falzbogen |
| A7 | 74,25 mm | 105 mm | Heftseite |

## Sehr breite Tabelle

| Kennung | Bezeichnung | Einheit | Grenzwert | Messwert | Abweichung | Bewertung |
|---|---|---|---|---|---|---|
| K-001 | Druckaufbau | bar | 12,0 | 11,8 | -0,2 | ok |
| K-002 | Temperatur | °C | 85,0 | 91,2 | +6,2 | prüfen |
| K-003 | Durchfluss | l/min | 4,5 | 4,48 | -0,02 | ok |

## ASCII-Ausrichtung

```text
    Projekt/
    ├── Dokumente/
    │   ├── README.md
    │   └── Notizen.md
    └── Archiv/
        └── 2026/
```

## Langes Diagramm mit 78 Zeichen, das in eine A7-Spalte nicht passt

```text
CAPTURE ──────► WORK ──────► OUTPUT ──────► ARCHIVE ──────► STORAGE ──► DONE
  │              │             │              │              │          │
  └──────────────┴─────────────┴──────────────┴──────────────┴──────────┘
```

> Ein Zitat mit eingerücktem Rand und leichtem Hintergrund, das über mehrere
> Zeilen läuft und den Umbruch innerhalb der Spalte zeigen soll.

## Abschluss

[Links bleiben im PDF erhalten](https://example.org/) und normale `inline-code`-Elemente
werden gesondert formatiert.

### Unterabschnitt

Ein weiterer Absatz mit `code`, **fett**, *kursiv* und einer Fußnote[^1].

[^1]: Fußnoten erscheinen am Ende des Dokuments.
