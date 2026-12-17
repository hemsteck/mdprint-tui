# Dense print field guide

A pocket reference for preparing compact Markdown documents for paper. Start with the stock you can actually load. Set the trim and printable margins before choosing a column count.

## Proof checklist

- Print the first sheet at actual size.
- Check both sides in daylight.
- Fold a blank sheet before committing to a duplex edge.
- Mark any clipping and measure it with a ruler.

| A4 | A5 | A6 | A7 | A8 | A9 |
| -- | -- | -- | -- | -- | -- |
| 210 | 148 | 105 | 74 | 52 | 37 |
| 297 | 210 | 148 | 105 | 74 | 52 |

## Pick a proof for each decision

| Check | What the proof must reveal |
| --- | --- |
| Reader-order typography | The smallest text is legible under ordinary lighting. |
| Imposed sheet alignment | The trimmed panels register on front and back. |
| Actual-size printer output | A printed 100 mm rule measures 100 mm. |
| Test-fold sequence | The page numbers advance after folding and trimming. |

**Keep related items together.** Scan down one column before shifting right. Short lists, small tables and compact code blocks can share the same page.

## Measure a placed element

A PDF point is 1/72 of an inch. Convert dimensions before exporting a vector drawing or choosing pixel dimensions for a scan.

```python
points = millimeters * 72 / 25.4
pixels = round(millimeters * dpi / 25.4)
```

## Choose stock and margins

Paper size specifies the physical sheet. Trim specifies the finished piece. Leave enough room between the trim and the nearest text for the cutter's tolerance.

- Use the printer's published imageable area as a starting point.
- Check the feed edge against a marked test sheet.
- Apply bleed only to items meant to reach the cut edge.
- Keep cut marks outside the finished piece.
- Record stock, grain direction and finishing in the job notes.

## From draft to press

| Stage | What to bring | What to check | When to proceed |
| --- | --- | --- | --- |
| Content preparation | Linked Markdown and local assets | Heading order and complete captions | The document reads end to end |
| Typography review | Reader proof with real tables | Narrowest columns and widest rows | You can locate an entry quickly |
| Stock and fold proof | One physical duplex print | Edge registration and fold direction | Both sides register after trimming |
| Production handoff | Final print PDF and paper choice | Page boxes and actual-size output | The operator can reproduce the proof |

**Check the paper path.** The short edge of a sheet may enter the printer first. Use a labeled test page to record the feed direction and what the printer calls long-edge duplex.

## Check the smallest details

Labels, page numbers and cell contents are often the smallest text on the sheet. Print one copy on the stock you intend to use. Check the column labels in ordinary light, first at reading distance and then at the distance a reader will hold the finished piece.

**Thin rules.** Test the thinnest horizontal and vertical rules. A faint gray rule may disappear on an economy print setting. A heavier rule can help keep your place across a row with many fields.

**Duplex registration.** Hold the proof to a window or place it on a light table. Compare trim marks on both faces. Repeat the check at the leading and trailing edges of the sheet.

**Scaling.** Print at actual size, measure the test rule with a physical ruler and record the result. A predictable print error can be diagnosed at the driver or stock setting before changing the document geometry.

**Handling.** Fold the actual stock if the finished piece will be folded. Check that the crease leaves comfortable clearance at the spine and that nearby text is easy to read. A heavier sheet may need more clearance than the first proof.

**Order.** Stack the imposed pages before cutting or folding and read the panels in sequence. Check intentional blanks and note which face will be visible after assembly.

## Conversion reference

| Width in millimeters | Width in PDF points | Raster pixels at 300 ppi | Raster pixels at 600 ppi |
| ---: | ---: | ---: | ---: |
| 5 mm | 14.17 pt | 59 px | 118 px |
| 7 mm | 19.84 pt | 83 px | 165 px |
| 9 mm | 25.51 pt | 106 px | 213 px |
| 11 mm | 31.18 pt | 130 px | 260 px |
| 13 mm | 36.85 pt | 154 px | 307 px |
| 15 mm | 42.52 pt | 177 px | 354 px |
| 17 mm | 48.19 pt | 201 px | 402 px |
| 19 mm | 53.86 pt | 224 px | 449 px |
| 21 mm | 59.53 pt | 248 px | 496 px |
| 23 mm | 65.20 pt | 272 px | 543 px |
| 25 mm | 70.87 pt | 295 px | 591 px |
| 27 mm | 76.54 pt | 319 px | 638 px |
| 29 mm | 82.20 pt | 343 px | 685 px |
| 31 mm | 87.87 pt | 366 px | 732 px |
| 33 mm | 93.54 pt | 390 px | 780 px |
| 35 mm | 99.21 pt | 413 px | 827 px |
| 37 mm | 104.88 pt | 437 px | 874 px |
| 39 mm | 110.55 pt | 461 px | 921 px |
| 41 mm | 116.22 pt | 484 px | 969 px |
| 43 mm | 121.89 pt | 508 px | 1016 px |
| 45 mm | 127.56 pt | 531 px | 1063 px |
| 47 mm | 133.23 pt | 555 px | 1110 px |
| 49 mm | 138.90 pt | 579 px | 1157 px |
| 51 mm | 144.57 pt | 602 px | 1205 px |
| 53 mm | 150.24 pt | 626 px | 1252 px |
| 55 mm | 155.91 pt | 650 px | 1299 px |
| 57 mm | 161.57 pt | 673 px | 1346 px |
| 59 mm | 167.24 pt | 697 px | 1394 px |
| 61 mm | 172.91 pt | 720 px | 1441 px |
| 63 mm | 178.58 pt | 744 px | 1488 px |
| 65 mm | 184.25 pt | 768 px | 1535 px |
| 67 mm | 189.92 pt | 791 px | 1583 px |
| 69 mm | 195.59 pt | 815 px | 1630 px |
| 71 mm | 201.26 pt | 839 px | 1677 px |
| 73 mm | 206.93 pt | 862 px | 1724 px |
| 75 mm | 212.60 pt | 886 px | 1772 px |
| 77 mm | 218.27 pt | 909 px | 1819 px |
| 79 mm | 223.94 pt | 933 px | 1866 px |
| 81 mm | 229.61 pt | 957 px | 1913 px |
| 83 mm | 235.28 pt | 980 px | 1961 px |
| 85 mm | 240.94 pt | 1004 px | 2008 px |
| 87 mm | 246.61 pt | 1028 px | 2055 px |
| 89 mm | 252.28 pt | 1051 px | 2102 px |
| 91 mm | 257.95 pt | 1075 px | 2150 px |
| 93 mm | 263.62 pt | 1098 px | 2197 px |
| 95 mm | 269.29 pt | 1122 px | 2244 px |
| 97 mm | 274.96 pt | 1146 px | 2291 px |
| 99 mm | 280.63 pt | 1169 px | 2339 px |
| 101 mm | 286.30 pt | 1193 px | 2386 px |
| 103 mm | 291.97 pt | 1217 px | 2433 px |
| 105 mm | 297.64 pt | 1240 px | 2480 px |
| 107 mm | 303.31 pt | 1264 px | 2528 px |
| 109 mm | 308.98 pt | 1287 px | 2575 px |
| 111 mm | 314.65 pt | 1311 px | 2622 px |
| 113 mm | 320.31 pt | 1335 px | 2669 px |
| 115 mm | 325.98 pt | 1358 px | 2717 px |
| 117 mm | 331.65 pt | 1382 px | 2764 px |
| 119 mm | 337.32 pt | 1406 px | 2811 px |
| 121 mm | 342.99 pt | 1429 px | 2858 px |
| 123 mm | 348.66 pt | 1453 px | 2906 px |
| 125 mm | 354.33 pt | 1476 px | 2953 px |
| 127 mm | 360.00 pt | 1500 px | 3000 px |
| 129 mm | 365.67 pt | 1524 px | 3047 px |
| 131 mm | 371.34 pt | 1547 px | 3094 px |
| 133 mm | 377.01 pt | 1571 px | 3142 px |
| 135 mm | 382.68 pt | 1594 px | 3189 px |
| 137 mm | 388.35 pt | 1618 px | 3236 px |
| 139 mm | 394.02 pt | 1642 px | 3283 px |
| 141 mm | 399.69 pt | 1665 px | 3331 px |
| 143 mm | 405.35 pt | 1689 px | 3378 px |
| 145 mm | 411.02 pt | 1713 px | 3425 px |
| 147 mm | 416.69 pt | 1736 px | 3472 px |
| 149 mm | 422.36 pt | 1760 px | 3520 px |

**Read the column headers again after a page turn.** Distances are logical page measurements. Points are rounded to two decimals and pixel counts to the nearest whole pixel.

## Troubleshooting

- If the output is smaller than the proof, check the print dialog for Fit or Shrink.
- If the back is upside down, check the duplex edge against the feed test.
- If thin rules disappear, test the printer at its normal quality setting.
- If lines enter the trim, adjust the layout and print another physical proof.
