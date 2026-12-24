<!-- specimen:typography -->
# Specimen H1
## Heading level two
### Heading level three
#### Heading level four

A short paragraph with **bold**, *italic* and `inline code` — plus a [link](https://example.com) and a footnote reference.[^spec]

<!-- specimen:paragraphs -->
The quick brown fox jumps over the lazy dog. Pack my box with five dozen liquor jugs; how vexingly quick daft zebras jump. A second sentence keeps the measure comfortable and shows first-line rhythm in print.

> A plain pull quotation sits between the surrounding paragraphs.

> [!NOTE]
> A tinted callout keeps an important aside visible.

<!-- specimen:lists -->
- First bullet item
- Second bullet item
  - Nested item with enough text to wrap on a narrow measure
- Third bullet item

1. First numbered step
2. Second numbered step
3. Third numbered step

- [ ] Open task item
- [x] Completed task item

<!-- specimen:tables -->
| Feature | Setting | Value |
| --- | --- | --- |
| Columns | `content.columns` | Four |
| Leading | `content.leading` | Measured |
| Padding | `content.cell_pad_mm` | Adjustable |

<!-- specimen:code -->
```python
def specimen_hello(name: str) -> str:
    """A small block with enough lines to show leading and padding."""
    greeting = f"Hello, {name}!"
    print(greeting)
    return greeting
```

<!-- specimen:quotes -->
<figure class="mdp-figure">
<blockquote>Figures and quotes share decoration rules; captions stay attached to their block.</blockquote>
<figcaption>Figure 1. A specimen figure caption.</figcaption>
</figure>

Value     | Meaning
----------| -------------------
ink       | primary text colour
accent    | one highlight colour

<!-- specimen:page -->
<!--mdprint-page-->

Page breaks, margins and column geometry are visible on the next page of the specimen.

[^spec]: Footnote text for the specimen fixture.
