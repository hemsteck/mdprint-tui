---
title: mdprint compact tour
subtitle: One source, many print formats
author: mdprint samples
date: 2026-12-29
tags: [mdprint, sample, print]
---

# Compact print tour

This short source demonstrates headings, paragraphs, lists, tables, code,
quotations, callouts and footnotes in one buildable file.

## Before you print

1. Write the Markdown source.
2. Choose a mode and style.
3. Build the PDF, then run a physical proof.

- [x] Set the stock and margins
- [ ] Check fold and cut guides
- [ ] Print one test sheet at actual size

## Page sizes

| Stock | Width (mm) | Height (mm) |
| --- | ---: | ---: |
| A4 | 210 | 297 |
| A5 | 148 | 210 |
| A7 | 74 | 105 |

> Keep the source unchanged; the job controls the printed result.

> [!NOTE]
> Use `mdprint health` before a long run and `mdprint samples` to replay this file.

## Code and notes

```python
def proof_pages(sheets: int, sides: int = 2) -> int:
    """Return logical pages for a duplex proof."""
    return sheets * sides
```

A paragraph with **bold**, *italic*, `inline code`, a [link](https://example.org)
and a footnote reference.[^proof]

[^proof]: Print at 100 % and measure a known rule before trusting the output.

<!-- mdprint:span=2 -->

| Check | What to look for |
| --- | --- |
| Reader order | Text is legible at the smallest size. |
| Trim alignment | Front and back panels register. |
