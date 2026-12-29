"""Measured column widths for Markdown tables.

The solver is Qt-free and renderer-neutral: it takes the table's cell text rows,
a font with ``text_length()``, the resolved table font size and the available
width in points, then returns content-proportional column widths with per-column
minimum/preferred bounds, balanced slack and optional delimiter-dash weights.

Bounds:
* minimum — the longest unbreakable token plus cell padding (emergency wrapping
  falls back to one em plus padding when the row cannot fit at all);
* preferred — the natural one-line cell width, capped per column (a style/job
  bound) so a single verbose column cannot starve its neighbours;
* slack — first grown from minimum to preferred proportional to content need
  (scaled by delimiter weights when supplied), then shared evenly (or by the dash
  weights) so the table fills its track without a giant residual column.
"""
from __future__ import annotations

from dataclasses import dataclass

#: horizontal cell padding used by the flow planner (kept here so the solver has
#: no import dependency on ``measure``).
DEFAULT_PADDING = 3.0
DEFAULT_MAX_COLUMN_PT = 90.0


@dataclass(frozen=True)
class ColumnBounds:
    minimum: tuple[float, ...]
    preferred: tuple[float, ...]
    floor: float


@dataclass(frozen=True)
class ColumnSolution:
    widths: tuple[float, ...]
    available: float
    overflow: bool
    bounds: ColumnBounds
    weights: tuple[float, ...]

    @property
    def percents(self) -> tuple[float, ...]:
        total = sum(self.widths)
        if total <= 0:
            count = len(self.widths)
            return tuple(100.0 / count for _ in range(count)) if count else ()
        return tuple(100.0 * width / total for width in self.widths)


def normalise_rows(rows) -> list[list[str]]:
    """Stringify cell objects/strings into whitespace-normalised rows."""
    out: list[list[str]] = []
    for row in rows or ():
        cells = []
        for cell in row:
            text = cell if isinstance(cell, str) else getattr(cell, "text", lambda: str(cell))()
            cells.append(" ".join(str(text or "").split()))
        if cells:
            out.append(cells)
    return out


def _weights(count: int, dash_weights=None) -> tuple[float, ...]:
    if not dash_weights:
        return tuple(1.0 for _ in range(count))
    values = []
    for index in range(count):
        try:
            value = float(dash_weights[index])
        except (IndexError, TypeError, ValueError):
            value = 1.0
        values.append(value if value > 0 else 1.0)
    return tuple(values)


def _per_column(value, count: int, default: float) -> tuple[float, ...]:
    if value is None:
        return tuple(default for _ in range(count))
    if isinstance(value, (int, float)):
        return tuple(max(0.0, float(value)) for _ in range(count))
    out = []
    for index in range(count):
        try:
            number = float(value[index])
        except (IndexError, TypeError, ValueError):
            number = default
        out.append(max(0.0, number))
    return tuple(out)


def measure_column_bounds(rows, font, font_size: float, *,
                          padding: float = DEFAULT_PADDING,
                          max_column_pt: float = DEFAULT_MAX_COLUMN_PT,
                          column_min_pt=None,
                          column_max_pt=None) -> ColumnBounds:
    """Compute per-column minimum and preferred widths in points."""
    table_rows = normalise_rows(rows)
    count = max((len(row) for row in table_rows), default=0)
    if not count:
        return ColumnBounds((), (), max(1.0, float(font_size) + 2 * padding))
    font_size = max(0.1, float(font_size))
    floor = font_size + 2 * padding
    minimums = [floor] * count
    preferred = [floor] * count
    lower = _per_column(column_min_pt, count, 0.0)
    upper = _per_column(column_max_pt, count, max(1.0, float(max_column_pt)))
    for row in table_rows:
        for index, text in enumerate(row[:count]):
            words = text.split()
            longest = max((font.text_length(word, fontsize=font_size) for word in words),
                          default=font_size)
            natural = font.text_length(text, fontsize=font_size) if text else font_size
            cap = max(0.1, upper[index])
            total_cap = cap + 2 * padding
            minimums[index] = max(minimums[index], lower[index],
                                  min(longest * 1.03, cap) + 2 * padding)
            minimums[index] = min(minimums[index], total_cap)
            preferred[index] = max(preferred[index],
                                   min(natural, cap) + 2 * padding, minimums[index])
            preferred[index] = min(preferred[index], max(total_cap, minimums[index]))
    return ColumnBounds(tuple(minimums), tuple(preferred), floor)


def available_width(columns: int, column_width: float, gap: float) -> float:
    """Width of ``columns`` text columns plus the gaps between them."""
    columns = max(1, int(columns))
    return columns * float(column_width) + (columns - 1) * float(gap)


def _grow(amount: float, weights, caps=None):
    """Allocate ``amount`` by weight without exceeding each column's cap."""
    count = len(weights)
    allocated = [0.0] * count
    caps = list(caps) if caps is not None else [float("inf")] * count
    active = [index for index in range(count)
              if weights[index] > 0 and caps[index] > 0]
    remaining = max(0.0, float(amount))
    while remaining > 1e-9 and active:
        total = sum(weights[index] for index in active)
        if total <= 0:
            break
        given = 0.0
        for index in active:
            # A zero-demand column may still receive balanced slack; give it a
            # tiny positive cap only when caps are finite and zero.
            share = remaining * weights[index] / total
            room = max(0.0, caps[index] - allocated[index])
            take = min(share, room)
            allocated[index] += take
            given += take
        remaining -= given
        active = [index for index in active
                  if caps[index] - allocated[index] > 1e-9]
        if given <= 1e-9:
            break
    return allocated, remaining


def solve_widths(rows, font, font_size: float, available: float, *,
                 padding: float = DEFAULT_PADDING,
                 max_column_pt: float = DEFAULT_MAX_COLUMN_PT,
                 column_min_pt=None,
                 column_max_pt=None,
                 dash_weights=None,
                 bounds: ColumnBounds | None = None,
                 strict: bool = True) -> ColumnSolution:
    """Return column widths (pt) filling ``available`` with measured bounds.

    ``dash_weights`` are the delimiter-row dash counts (relative weights) used
    for growth and balanced-slack distribution.  ``strict`` raises when even the
    emergency one-em floor cannot fit; non-strict mode returns equal emergency
    widths with ``overflow=True`` so markup generation never crashes a build.
    """
    bounds = bounds or measure_column_bounds(
        rows, font, font_size, padding=padding, max_column_pt=max_column_pt,
        column_min_pt=column_min_pt, column_max_pt=column_max_pt)
    minimums = list(bounds.minimum)
    preferred = list(bounds.preferred)
    count = len(minimums)
    available = max(0.0, float(available))
    weights = _weights(count, dash_weights)
    if not count:
        return ColumnSolution((), available, False, bounds, weights)
    if available <= 0:
        return ColumnSolution(tuple(0.0 for _ in range(count)), 0.0, True, bounds, weights)
    overflow = False
    if sum(minimums) > available + 1e-9:
        # Emergency break: reset below the longest-token floor.
        fallback = bounds.floor
        minimums = [fallback for _ in range(count)]
        if sum(minimums) > available + 1e-9:
            if strict:
                raise ValueError("The table has too many fields for this paper and text size.")
            overflow = True
            widths = tuple(available / count for _ in range(count))
            return ColumnSolution(widths, available, overflow, bounds, weights)
        preferred = [max(value, minimums[index]) for index, value in enumerate(preferred)]
    base = sum(minimums)
    slack = max(0.0, available - base)
    needs = [max(0.0, preferred[index] - minimums[index]) for index in range(count)]
    weighted_needs = [needs[index] * weights[index] for index in range(count)]
    if sum(weighted_needs) <= 0:
        weighted_needs = [weights[index] for index in range(count)]
    if sum(needs) > 0:
        grow, _left = _grow(slack, weighted_needs, needs)
        # If the weighted split leaves residual slack, give it to remaining
        # content demand (proportional to each column's remaining need).
        remaining = max(0.0, slack - sum(grow))
        while remaining > 1e-9:
            room = [max(0.0, needs[index] - grow[index]) for index in range(count)]
            if sum(room) <= 1e-9:
                break
            extra, _left = _grow(remaining, room, room)
            grow = [grow[index] + extra[index] for index in range(count)]
            remaining = max(0.0, slack - sum(grow))
    else:
        grow = [0.0] * count
    remaining = max(0.0, slack - sum(grow))
    if remaining > 1e-9:
        # Balanced slack follows the preferred column shape (and delimiter weights):
        # a short ID column must not absorb as much leftover width as a wide notes
        # column, while equal short columns still share equally.
        extra_weights = [weights[index] * max(preferred[index], 1.0)
                         for index in range(count)]
        extra, _left = _grow(remaining, extra_weights)
        grow = [grow[index] + extra[index] for index in range(count)]
    widths = tuple(minimums[index] + grow[index] for index in range(count))
    total = sum(widths)
    if total <= 0:
        return ColumnSolution(tuple(available / count for _ in range(count)),
                              available, True, bounds, weights)
    # Normalise tiny floating drift so the emitted percentages always sum to 100.
    factor = available / total
    widths = tuple(width * factor for width in widths)
    return ColumnSolution(widths, available, overflow, bounds, weights)


def auto_colgroup(block: str, job, geom, span: int, counts: list[int]) -> str:
    """Measured column widths for ``Column sizing = auto``.

    Widths come from cell text (font metrics), per-column min/max fields and
    optional delimiter-dash weights. Returns an empty string for an empty or
    unreadable table; overflow uses the solver's emergency fallback so a build
    never fails on a very wide table.
    """
    import pymupdf as fitz

    from .measure import DocumentParser, Table, elements
    from .paper import PT_PER_MM

    parser = DocumentParser()
    parser.feed(block)
    node = next(elements(parser.root, {"table"}), None)
    if node is None:
        return ""
    table = Table.read(node)
    rows = table.column_rows()
    if not rows:
        return ""
    c = job.content
    font = fitz.Font("hebo")
    table_pt = max(2.0, float(c.body_size_pt or 7.5) * 0.92 * float(c.table_scale or 1))
    columns = max(1, int(getattr(geom, "content_columns", 1) or 1))
    if c.table_wrap in ("left", "right"):
        available = 0.48 * geom.column_w_mm * PT_PER_MM
    else:
        span = max(1, min(int(span or 1), columns))
        available = (span * geom.column_w_mm
                     + max(0, span - 1) * geom.column_gap_mm) * PT_PER_MM
    min_mm = max(0.0, float(getattr(c, "table_column_min_mm", 0.0) or 0.0))
    max_mm = max(0.0, float(getattr(c, "table_column_max_mm", 31.75) or 31.75))
    solution = solve_widths(
        rows, font, table_pt, available,
        column_min_pt=min_mm * PT_PER_MM if min_mm > 0 else None,
        column_max_pt=max_mm * PT_PER_MM,
        max_column_pt=max_mm * PT_PER_MM,
        dash_weights=counts if (counts and c.table_width_from_dashes) else None,
        strict=False)
    if not solution.widths:
        return ""
    return "<colgroup>" + "".join(
        f'<col style="width:{percent:.3f}%">' for percent in solution.percents
    ) + "</colgroup>"


__all__ = ["ColumnBounds", "ColumnSolution", "DEFAULT_MAX_COLUMN_PT",
           "DEFAULT_PADDING", "auto_colgroup", "available_width",
           "measure_column_bounds", "normalise_rows", "solve_widths"]
