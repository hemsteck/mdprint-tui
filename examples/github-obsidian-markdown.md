---
title: Compact GitHub and Obsidian proof
lang: en
aliases: [Dialect fixture, Print syntax sampler]
tags: [fixture/markdown, print/proof]
---

# Compact GitHub and Obsidian proof

A compact fixture for the GitHub and Obsidian Markdown features mdprint prints.

## Tables, tasks and formatting

| Left | Center | Right |
| :--- | :----: | ----: |
| escaped \| pipe | `x\|y` | 12 mm |
| plain | ready | 14 mm |

Table: Second table
| Key | Status | Value |
| --- | :----: | ----: |
| escaped \| bar | `a\|b` | 18 mm |
| second | ready | 22 mm |

- [ ] First open task
- [x] First complete task

~~Deleted phrase~~ and :sparkles: emoji source.

## Footnotes, highlights and callouts

Two footnotes sit here.[^a] The second finishes the note.[^b]

[^a]: First footnote with **emphasis**.
[^b]: Second footnote with [a link](https://example.org/note).

Two highlights are ==first highlight== and ==second highlight==.

> [!NOTE]
> First callout note.

> [!WARNING]
> Second callout warning.

## Links, comments, blocks and embeds

Two wiki links are [[markdown-fixture/companion|the companion]] and
[[markdown-fixture/companion#Second section|second fragment]].

Two Obsidian comments are %%hidden first note%% and %%hidden second note%% here.

Explicit blocks: first identifier. ^fixture-first

Second identifier. ^fixture-second

Block links include [[markdown-fixture/companion#^companion-one]] and
[[markdown-fixture/companion#^companion-two|second block]].

![[markdown-fixture/companion#First section]]

![[markdown-fixture/companion#Second section]]

One deliberate missing embed reports a warning: ![[missing-first.pdf#page=1]]

## Images, math and rich fences

![First pixel](data:image/gif;base64,R0lGODlhAQABAAAAACw=)

![Second pixel](data:image/gif;base64,R0lGODlhAQABAAAAACw=)

Inline math: $x^2 + y^2$ and $a_1 + b_2$ plus $c^2$ and $d^2$.

```geojson
{"type":"Point","coordinates":[0,0]}
```

```geojson
{"type":"Point","coordinates":[1,1]}
```

```topojson
{"type":"Topology","objects":{"a":{"type":"Point"}},"arcs":[]}
```

```topojson
{"type":"Topology","objects":{"b":{"type":"Point"}},"arcs":[]}
```

```stl
solid first
endsolid first
```

```stl
solid second
endsolid second
```

![[missing-first.wav]]

A final collapsible block uses <kbd>Ctrl</kbd> and <sub>one</sub>.
