# Oversize block and span showcase

This sample keeps wide tables, code listings and annotations short enough to
build quickly on any renderer.

## Explicit table spans

<!-- mdprint:span=2 -->

| Narrow | Table | Uses | Two | Columns |
| --- | --- | --- | --- | --- |
| one | two | three | four | five |
| alpha | beta | gamma | delta | epsilon |

<!-- mdprint:span=4 -->

| Wide | Table | Spans | Four | Columns | Of | Text |
| --- | --- | --- | --- | --- | --- | --- |
| first | second | third | fourth | fifth | sixth | seventh |
| A | B | C | D | E | F | G |

## Compact code listing

```python
def panel_grid(width_mm: float, columns: int, gap_mm: float = 4.0) -> list[float]:
    usable = width_mm - gap_mm * (columns - 1)
    step = usable / columns
    return [round(index * (step + gap_mm), 2) for index in range(columns)]
```

## Directory tree

```ascii-art
project/
+-- examples/
|   +-- demo.md
+-- styles/
    +-- catalog.json
```

## Manual placement

A short block sits between the spans so the proof shows text flow around it.
Use `mdprint build` with four columns and 7.5 pt type for a compact review.

| Key | Value |
| --- | --- |
| Paper | A5 landscape |
| Columns | 4 |
| Proof | Actual size |
