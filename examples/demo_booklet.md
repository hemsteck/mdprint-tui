---
title: mdprint Beispieldokument
subtitle: Booklet, A4-Spalten, Zine und PocketMod aus einer Quelle
author: Hermes
date: 2026-11-25
status: Entwurf
tags: [mdprint, druck, test]
---

# Kapitel 1: Inbetriebnahme

Dieses Markdown wird mit einem **auswählbaren Stilprofil** in verschiedene
Druckformate umgewandelt — A7-Heft, dichtes A4-Dokument mit drei Spalten,
N-up-Handout oder ein einblättriges Zine. Die *Quelldatei* bleibt unverändert.

## Ablauf

1. Markdown schreiben
2. Stil und Modus wählen
3. Bauen und drucken

- [x] Blattformat und Raster festlegen
- [ ] Falz- und Schnittlinien prüfen
- [ ] Probedruck auf dem Zielgerät

## Formate und Raster

| Format | Breite | Höhe | Einsatz | Stapel |
|---|---:|---:|---|---:|
| A4 | 297 mm | 210 mm | Blatt im Drucker | 500 |
| A6 | 148,5 mm | 105 mm | Falzbogen | 250 |
| A7 | 74,25 mm | 105 mm | Heftseite | 100 |

## Messreihe

| Kennung | Bezeichnung | Einheit | Grenzwert | Messwert | Abweichung | Bewertung |
|---|---|---|---:|---:|---:|---|
| K-001 | Druckaufbau | bar | 12,0 | 11,80 | −0,20 | ok |
| K-002 | Temperatur | °C | 85,0 | 91,20 | +6,20 | prüfen |
| K-003 | Durchfluss | l/min | 4,5 | 4,48 | −0,02 | ok |
| K-004 | Laufzeit | h | 8,0 | 8,00 | 0,00 | ok |

## Baumstruktur

```text
    Projekt/
    ├── Dokumente/
    │   ├── README.md
    │   └── Notizen.md
    └── Archiv/
        └── 2026/
```

## Breites Diagramm

```text
CAPTURE ──────► WORK ──────► OUTPUT ──────► ARCHIVE ──────► STORAGE ──► DONE
  │              │             │              │              │          │
  └──────────────┴─────────────┴──────────────┴──────────────┴──────────┘
```

> Ein Zitat mit eingerücktem Rand und leichtem Hintergrund, das über mehrere
> Zeilen läuft und den Umbruch innerhalb der Spalte zeigen soll.

## Abschluss

[Links bleiben im PDF erhalten](https://example.org/) und `inline-code` wird
gesondert gesetzt.

### Unterabschnitt

Ein weiterer Absatz mit `code`, **fett**, *kursiv* und einem [^1]-Verweis.

[^1]: Fußnotenmarker werden derzeit als Text ausgegeben.


# Kapitel 2: Kalibrierung der Messkette

Dieses Markdown wird mit einem **auswählbaren Stilprofil** in verschiedene
Druckformate umgewandelt — A7-Heft, dichtes A4-Dokument mit drei Spalten,
N-up-Handout oder ein einblättriges Zine. Die *Quelldatei* bleibt unverändert.

## Ablauf

1. Markdown schreiben
2. Stil und Modus wählen
3. Bauen und drucken

- [x] Blattformat und Raster festlegen
- [ ] Falz- und Schnittlinien prüfen
- [ ] Probedruck auf dem Zielgerät

## Formate und Raster

| Format | Breite | Höhe | Einsatz | Stapel |
|---|---:|---:|---|---:|
| A4 | 297 mm | 210 mm | Blatt im Drucker | 500 |
| A6 | 148,5 mm | 105 mm | Falzbogen | 250 |
| A7 | 74,25 mm | 105 mm | Heftseite | 100 |

## Messreihe

| Kennung | Bezeichnung | Einheit | Grenzwert | Messwert | Abweichung | Bewertung |
|---|---|---|---:|---:|---:|---|
| K-001 | Druckaufbau | bar | 12,0 | 11,80 | −0,20 | ok |
| K-002 | Temperatur | °C | 85,0 | 91,20 | +6,20 | prüfen |
| K-003 | Durchfluss | l/min | 4,5 | 4,48 | −0,02 | ok |
| K-004 | Laufzeit | h | 8,0 | 8,00 | 0,00 | ok |

## Baumstruktur

```text
    Projekt/
    ├── Dokumente/
    │   ├── README.md
    │   └── Notizen.md
    └── Archiv/
        └── 2026/
```

## Breites Diagramm

```text
CAPTURE ──────► WORK ──────► OUTPUT ──────► ARCHIVE ──────► STORAGE ──► DONE
  │              │             │              │              │          │
  └──────────────┴─────────────┴──────────────┴──────────────┴──────────┘
```

> Ein Zitat mit eingerücktem Rand und leichtem Hintergrund, das über mehrere
> Zeilen läuft und den Umbruch innerhalb der Spalte zeigen soll.

## Abschluss

[Links bleiben im PDF erhalten](https://example.org/) und `inline-code` wird
gesondert gesetzt.

### Unterabschnitt

Ein weiterer Absatz mit `code`, **fett**, *kursiv* und einem [^1]-Verweis.

[^1]: Fußnotenmarker werden derzeit als Text ausgegeben.


# Kapitel 3: Messreihen und Auswertung

Dieses Markdown wird mit einem **auswählbaren Stilprofil** in verschiedene
Druckformate umgewandelt — A7-Heft, dichtes A4-Dokument mit drei Spalten,
N-up-Handout oder ein einblättriges Zine. Die *Quelldatei* bleibt unverändert.

## Ablauf

1. Markdown schreiben
2. Stil und Modus wählen
3. Bauen und drucken

- [x] Blattformat und Raster festlegen
- [ ] Falz- und Schnittlinien prüfen
- [ ] Probedruck auf dem Zielgerät

## Formate und Raster

| Format | Breite | Höhe | Einsatz | Stapel |
|---|---:|---:|---|---:|
| A4 | 297 mm | 210 mm | Blatt im Drucker | 500 |
| A6 | 148,5 mm | 105 mm | Falzbogen | 250 |
| A7 | 74,25 mm | 105 mm | Heftseite | 100 |

## Messreihe

| Kennung | Bezeichnung | Einheit | Grenzwert | Messwert | Abweichung | Bewertung |
|---|---|---|---:|---:|---:|---|
| K-001 | Druckaufbau | bar | 12,0 | 11,80 | −0,20 | ok |
| K-002 | Temperatur | °C | 85,0 | 91,20 | +6,20 | prüfen |
| K-003 | Durchfluss | l/min | 4,5 | 4,48 | −0,02 | ok |
| K-004 | Laufzeit | h | 8,0 | 8,00 | 0,00 | ok |

## Baumstruktur

```text
    Projekt/
    ├── Dokumente/
    │   ├── README.md
    │   └── Notizen.md
    └── Archiv/
        └── 2026/
```

## Breites Diagramm

```text
CAPTURE ──────► WORK ──────► OUTPUT ──────► ARCHIVE ──────► STORAGE ──► DONE
  │              │             │              │              │          │
  └──────────────┴─────────────┴──────────────┴──────────────┴──────────┘
```

> Ein Zitat mit eingerücktem Rand und leichtem Hintergrund, das über mehrere
> Zeilen läuft und den Umbruch innerhalb der Spalte zeigen soll.

## Abschluss

[Links bleiben im PDF erhalten](https://example.org/) und `inline-code` wird
gesondert gesetzt.

### Unterabschnitt

Ein weiterer Absatz mit `code`, **fett**, *kursiv* und einem [^1]-Verweis.

[^1]: Fußnotenmarker werden derzeit als Text ausgegeben.


# Kapitel 4: Dokumentation im Betrieb

Dieses Markdown wird mit einem **auswählbaren Stilprofil** in verschiedene
Druckformate umgewandelt — A7-Heft, dichtes A4-Dokument mit drei Spalten,
N-up-Handout oder ein einblättriges Zine. Die *Quelldatei* bleibt unverändert.

## Ablauf

1. Markdown schreiben
2. Stil und Modus wählen
3. Bauen und drucken

- [x] Blattformat und Raster festlegen
- [ ] Falz- und Schnittlinien prüfen
- [ ] Probedruck auf dem Zielgerät

## Formate und Raster

| Format | Breite | Höhe | Einsatz | Stapel |
|---|---:|---:|---|---:|
| A4 | 297 mm | 210 mm | Blatt im Drucker | 500 |
| A6 | 148,5 mm | 105 mm | Falzbogen | 250 |
| A7 | 74,25 mm | 105 mm | Heftseite | 100 |

## Messreihe

| Kennung | Bezeichnung | Einheit | Grenzwert | Messwert | Abweichung | Bewertung |
|---|---|---|---:|---:|---:|---|
| K-001 | Druckaufbau | bar | 12,0 | 11,80 | −0,20 | ok |
| K-002 | Temperatur | °C | 85,0 | 91,20 | +6,20 | prüfen |
| K-003 | Durchfluss | l/min | 4,5 | 4,48 | −0,02 | ok |
| K-004 | Laufzeit | h | 8,0 | 8,00 | 0,00 | ok |

## Baumstruktur

```text
    Projekt/
    ├── Dokumente/
    │   ├── README.md
    │   └── Notizen.md
    └── Archiv/
        └── 2026/
```

## Breites Diagramm

```text
CAPTURE ──────► WORK ──────► OUTPUT ──────► ARCHIVE ──────► STORAGE ──► DONE
  │              │             │              │              │          │
  └──────────────┴─────────────┴──────────────┴──────────────┴──────────┘
```

> Ein Zitat mit eingerücktem Rand und leichtem Hintergrund, das über mehrere
> Zeilen läuft und den Umbruch innerhalb der Spalte zeigen soll.

## Abschluss

[Links bleiben im PDF erhalten](https://example.org/) und `inline-code` wird
gesondert gesetzt.

### Unterabschnitt

Ein weiterer Absatz mit `code`, **fett**, *kursiv* und einem [^1]-Verweis.

[^1]: Fußnotenmarker werden derzeit als Text ausgegeben.


# Kapitel 5: Prüfintervalle

Dieses Markdown wird mit einem **auswählbaren Stilprofil** in verschiedene
Druckformate umgewandelt — A7-Heft, dichtes A4-Dokument mit drei Spalten,
N-up-Handout oder ein einblättriges Zine. Die *Quelldatei* bleibt unverändert.

## Ablauf

1. Markdown schreiben
2. Stil und Modus wählen
3. Bauen und drucken

- [x] Blattformat und Raster festlegen
- [ ] Falz- und Schnittlinien prüfen
- [ ] Probedruck auf dem Zielgerät

## Formate und Raster

| Format | Breite | Höhe | Einsatz | Stapel |
|---|---:|---:|---|---:|
| A4 | 297 mm | 210 mm | Blatt im Drucker | 500 |
| A6 | 148,5 mm | 105 mm | Falzbogen | 250 |
| A7 | 74,25 mm | 105 mm | Heftseite | 100 |

## Messreihe

| Kennung | Bezeichnung | Einheit | Grenzwert | Messwert | Abweichung | Bewertung |
|---|---|---|---:|---:|---:|---|
| K-001 | Druckaufbau | bar | 12,0 | 11,80 | −0,20 | ok |
| K-002 | Temperatur | °C | 85,0 | 91,20 | +6,20 | prüfen |
| K-003 | Durchfluss | l/min | 4,5 | 4,48 | −0,02 | ok |
| K-004 | Laufzeit | h | 8,0 | 8,00 | 0,00 | ok |

## Baumstruktur

```text
    Projekt/
    ├── Dokumente/
    │   ├── README.md
    │   └── Notizen.md
    └── Archiv/
        └── 2026/
```

## Breites Diagramm

```text
CAPTURE ──────► WORK ──────► OUTPUT ──────► ARCHIVE ──────► STORAGE ──► DONE
  │              │             │              │              │          │
  └──────────────┴─────────────┴──────────────┴──────────────┴──────────┘
```

> Ein Zitat mit eingerücktem Rand und leichtem Hintergrund, das über mehrere
> Zeilen läuft und den Umbruch innerhalb der Spalte zeigen soll.

## Abschluss

[Links bleiben im PDF erhalten](https://example.org/) und `inline-code` wird
gesondert gesetzt.

### Unterabschnitt

Ein weiterer Absatz mit `code`, **fett**, *kursiv* und einem [^1]-Verweis.

[^1]: Fußnotenmarker werden derzeit als Text ausgegeben.


# Kapitel 6: Wartungsplan

Dieses Markdown wird mit einem **auswählbaren Stilprofil** in verschiedene
Druckformate umgewandelt — A7-Heft, dichtes A4-Dokument mit drei Spalten,
N-up-Handout oder ein einblättriges Zine. Die *Quelldatei* bleibt unverändert.

## Ablauf

1. Markdown schreiben
2. Stil und Modus wählen
3. Bauen und drucken

- [x] Blattformat und Raster festlegen
- [ ] Falz- und Schnittlinien prüfen
- [ ] Probedruck auf dem Zielgerät

## Formate und Raster

| Format | Breite | Höhe | Einsatz | Stapel |
|---|---:|---:|---|---:|
| A4 | 297 mm | 210 mm | Blatt im Drucker | 500 |
| A6 | 148,5 mm | 105 mm | Falzbogen | 250 |
| A7 | 74,25 mm | 105 mm | Heftseite | 100 |

## Messreihe

| Kennung | Bezeichnung | Einheit | Grenzwert | Messwert | Abweichung | Bewertung |
|---|---|---|---:|---:|---:|---|
| K-001 | Druckaufbau | bar | 12,0 | 11,80 | −0,20 | ok |
| K-002 | Temperatur | °C | 85,0 | 91,20 | +6,20 | prüfen |
| K-003 | Durchfluss | l/min | 4,5 | 4,48 | −0,02 | ok |
| K-004 | Laufzeit | h | 8,0 | 8,00 | 0,00 | ok |

## Baumstruktur

```text
    Projekt/
    ├── Dokumente/
    │   ├── README.md
    │   └── Notizen.md
    └── Archiv/
        └── 2026/
```

## Breites Diagramm

```text
CAPTURE ──────► WORK ──────► OUTPUT ──────► ARCHIVE ──────► STORAGE ──► DONE
  │              │             │              │              │          │
  └──────────────┴─────────────┴──────────────┴──────────────┴──────────┘
```

> Ein Zitat mit eingerücktem Rand und leichtem Hintergrund, das über mehrere
> Zeilen läuft und den Umbruch innerhalb der Spalte zeigen soll.

## Abschluss

[Links bleiben im PDF erhalten](https://example.org/) und `inline-code` wird
gesondert gesetzt.

### Unterabschnitt

Ein weiterer Absatz mit `code`, **fett**, *kursiv* und einem [^1]-Verweis.

[^1]: Fußnotenmarker werden derzeit als Text ausgegeben.


# Kapitel 7: Störungen und Gegenmaßnahmen

Dieses Markdown wird mit einem **auswählbaren Stilprofil** in verschiedene
Druckformate umgewandelt — A7-Heft, dichtes A4-Dokument mit drei Spalten,
N-up-Handout oder ein einblättriges Zine. Die *Quelldatei* bleibt unverändert.

## Ablauf

1. Markdown schreiben
2. Stil und Modus wählen
3. Bauen und drucken

- [x] Blattformat und Raster festlegen
- [ ] Falz- und Schnittlinien prüfen
- [ ] Probedruck auf dem Zielgerät

## Formate und Raster

| Format | Breite | Höhe | Einsatz | Stapel |
|---|---:|---:|---|---:|
| A4 | 297 mm | 210 mm | Blatt im Drucker | 500 |
| A6 | 148,5 mm | 105 mm | Falzbogen | 250 |
| A7 | 74,25 mm | 105 mm | Heftseite | 100 |

## Messreihe

| Kennung | Bezeichnung | Einheit | Grenzwert | Messwert | Abweichung | Bewertung |
|---|---|---|---:|---:|---:|---|
| K-001 | Druckaufbau | bar | 12,0 | 11,80 | −0,20 | ok |
| K-002 | Temperatur | °C | 85,0 | 91,20 | +6,20 | prüfen |
| K-003 | Durchfluss | l/min | 4,5 | 4,48 | −0,02 | ok |
| K-004 | Laufzeit | h | 8,0 | 8,00 | 0,00 | ok |

## Baumstruktur

```text
    Projekt/
    ├── Dokumente/
    │   ├── README.md
    │   └── Notizen.md
    └── Archiv/
        └── 2026/
```

## Breites Diagramm

```text
CAPTURE ──────► WORK ──────► OUTPUT ──────► ARCHIVE ──────► STORAGE ──► DONE
  │              │             │              │              │          │
  └──────────────┴─────────────┴──────────────┴──────────────┴──────────┘
```

> Ein Zitat mit eingerücktem Rand und leichtem Hintergrund, das über mehrere
> Zeilen läuft und den Umbruch innerhalb der Spalte zeigen soll.

## Abschluss

[Links bleiben im PDF erhalten](https://example.org/) und `inline-code` wird
gesondert gesetzt.

### Unterabschnitt

Ein weiterer Absatz mit `code`, **fett**, *kursiv* und einem [^1]-Verweis.

[^1]: Fußnotenmarker werden derzeit als Text ausgegeben.


# Kapitel 8: Sicherheit und Unterweisung

Dieses Markdown wird mit einem **auswählbaren Stilprofil** in verschiedene
Druckformate umgewandelt — A7-Heft, dichtes A4-Dokument mit drei Spalten,
N-up-Handout oder ein einblättriges Zine. Die *Quelldatei* bleibt unverändert.

## Ablauf

1. Markdown schreiben
2. Stil und Modus wählen
3. Bauen und drucken

- [x] Blattformat und Raster festlegen
- [ ] Falz- und Schnittlinien prüfen
- [ ] Probedruck auf dem Zielgerät

## Formate und Raster

| Format | Breite | Höhe | Einsatz | Stapel |
|---|---:|---:|---|---:|
| A4 | 297 mm | 210 mm | Blatt im Drucker | 500 |
| A6 | 148,5 mm | 105 mm | Falzbogen | 250 |
| A7 | 74,25 mm | 105 mm | Heftseite | 100 |

## Messreihe

| Kennung | Bezeichnung | Einheit | Grenzwert | Messwert | Abweichung | Bewertung |
|---|---|---|---:|---:|---:|---|
| K-001 | Druckaufbau | bar | 12,0 | 11,80 | −0,20 | ok |
| K-002 | Temperatur | °C | 85,0 | 91,20 | +6,20 | prüfen |
| K-003 | Durchfluss | l/min | 4,5 | 4,48 | −0,02 | ok |
| K-004 | Laufzeit | h | 8,0 | 8,00 | 0,00 | ok |

## Baumstruktur

```text
    Projekt/
    ├── Dokumente/
    │   ├── README.md
    │   └── Notizen.md
    └── Archiv/
        └── 2026/
```

## Breites Diagramm

```text
CAPTURE ──────► WORK ──────► OUTPUT ──────► ARCHIVE ──────► STORAGE ──► DONE
  │              │             │              │              │          │
  └──────────────┴─────────────┴──────────────┴──────────────┴──────────┘
```

> Ein Zitat mit eingerücktem Rand und leichtem Hintergrund, das über mehrere
> Zeilen läuft und den Umbruch innerhalb der Spalte zeigen soll.

## Abschluss

[Links bleiben im PDF erhalten](https://example.org/) und `inline-code` wird
gesondert gesetzt.

### Unterabschnitt

Ein weiterer Absatz mit `code`, **fett**, *kursiv* und einem [^1]-Verweis.

[^1]: Fußnotenmarker werden derzeit als Text ausgegeben.


# Kapitel 9: Materialwirtschaft

Dieses Markdown wird mit einem **auswählbaren Stilprofil** in verschiedene
Druckformate umgewandelt — A7-Heft, dichtes A4-Dokument mit drei Spalten,
N-up-Handout oder ein einblättriges Zine. Die *Quelldatei* bleibt unverändert.

## Ablauf

1. Markdown schreiben
2. Stil und Modus wählen
3. Bauen und drucken

- [x] Blattformat und Raster festlegen
- [ ] Falz- und Schnittlinien prüfen
- [ ] Probedruck auf dem Zielgerät

## Formate und Raster

| Format | Breite | Höhe | Einsatz | Stapel |
|---|---:|---:|---|---:|
| A4 | 297 mm | 210 mm | Blatt im Drucker | 500 |
| A6 | 148,5 mm | 105 mm | Falzbogen | 250 |
| A7 | 74,25 mm | 105 mm | Heftseite | 100 |

## Messreihe

| Kennung | Bezeichnung | Einheit | Grenzwert | Messwert | Abweichung | Bewertung |
|---|---|---|---:|---:|---:|---|
| K-001 | Druckaufbau | bar | 12,0 | 11,80 | −0,20 | ok |
| K-002 | Temperatur | °C | 85,0 | 91,20 | +6,20 | prüfen |
| K-003 | Durchfluss | l/min | 4,5 | 4,48 | −0,02 | ok |
| K-004 | Laufzeit | h | 8,0 | 8,00 | 0,00 | ok |

## Baumstruktur

```text
    Projekt/
    ├── Dokumente/
    │   ├── README.md
    │   └── Notizen.md
    └── Archiv/
        └── 2026/
```

## Breites Diagramm

```text
CAPTURE ──────► WORK ──────► OUTPUT ──────► ARCHIVE ──────► STORAGE ──► DONE
  │              │             │              │              │          │
  └──────────────┴─────────────┴──────────────┴──────────────┴──────────┘
```

> Ein Zitat mit eingerücktem Rand und leichtem Hintergrund, das über mehrere
> Zeilen läuft und den Umbruch innerhalb der Spalte zeigen soll.

## Abschluss

[Links bleiben im PDF erhalten](https://example.org/) und `inline-code` wird
gesondert gesetzt.

### Unterabschnitt

Ein weiterer Absatz mit `code`, **fett**, *kursiv* und einem [^1]-Verweis.

[^1]: Fußnotenmarker werden derzeit als Text ausgegeben.


# Kapitel 10: Wiederkehrende Prüfungen

Dieses Markdown wird mit einem **auswählbaren Stilprofil** in verschiedene
Druckformate umgewandelt — A7-Heft, dichtes A4-Dokument mit drei Spalten,
N-up-Handout oder ein einblättriges Zine. Die *Quelldatei* bleibt unverändert.

## Ablauf

1. Markdown schreiben
2. Stil und Modus wählen
3. Bauen und drucken

- [x] Blattformat und Raster festlegen
- [ ] Falz- und Schnittlinien prüfen
- [ ] Probedruck auf dem Zielgerät

## Formate und Raster

| Format | Breite | Höhe | Einsatz | Stapel |
|---|---:|---:|---|---:|
| A4 | 297 mm | 210 mm | Blatt im Drucker | 500 |
| A6 | 148,5 mm | 105 mm | Falzbogen | 250 |
| A7 | 74,25 mm | 105 mm | Heftseite | 100 |

## Messreihe

| Kennung | Bezeichnung | Einheit | Grenzwert | Messwert | Abweichung | Bewertung |
|---|---|---|---:|---:|---:|---|
| K-001 | Druckaufbau | bar | 12,0 | 11,80 | −0,20 | ok |
| K-002 | Temperatur | °C | 85,0 | 91,20 | +6,20 | prüfen |
| K-003 | Durchfluss | l/min | 4,5 | 4,48 | −0,02 | ok |
| K-004 | Laufzeit | h | 8,0 | 8,00 | 0,00 | ok |

## Baumstruktur

```text
    Projekt/
    ├── Dokumente/
    │   ├── README.md
    │   └── Notizen.md
    └── Archiv/
        └── 2026/
```

## Breites Diagramm

```text
CAPTURE ──────► WORK ──────► OUTPUT ──────► ARCHIVE ──────► STORAGE ──► DONE
  │              │             │              │              │          │
  └──────────────┴─────────────┴──────────────┴──────────────┴──────────┘
```

> Ein Zitat mit eingerücktem Rand und leichtem Hintergrund, das über mehrere
> Zeilen läuft und den Umbruch innerhalb der Spalte zeigen soll.

## Abschluss

[Links bleiben im PDF erhalten](https://example.org/) und `inline-code` wird
gesondert gesetzt.

### Unterabschnitt

Ein weiterer Absatz mit `code`, **fett**, *kursiv* und einem [^1]-Verweis.

[^1]: Fußnotenmarker werden derzeit als Text ausgegeben.
