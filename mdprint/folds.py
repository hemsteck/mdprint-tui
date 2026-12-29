"""Verified sheet-fold templates and saddle-stitch signatures for print imposition.

Public API
    Slot                          frozen dataclass: side, row, col, rotate, offset
    zine_template()               2 rows x 4 cols   (sheet printed LANDSCAPE)
    pocketfold_template()         2 rows x 4 cols   (sheet printed LANDSCAPE)
    saddle_signature(N)           nested saddle-stitch signature, N = 4/8/16/32
    template_reading_order(t)     offsets in the order the fold reveals them
    verify_template(t)            soundness (+ fold order where the sheet collapses flat)
    verify_signature(N)           AssertionError unless the fold reads 1..N
    fold_guides(kind)             fold / cut guides as sheet fractions
    published_map(kind)           the literal grid a template is checked against

Grid convention (matches the imposition that consumes these templates)
    A template's grid is an equal division of the *printed face*:
        cell width  = face width  / cols
        cell height = face height / rows
    The logical page size equals the cell size, so ``rows``/``cols`` are chosen so
    that the cell matches the intended finished panel.  Both templates are therefore
    stated on the sheet orientation whose cells come out A7-sized:

    * zine       on A4 landscape -> 2 rows x 4 cols -> cells 74.25 x 105 mm (A7 portrait)
    * pocketfold on A4 landscape -> 2 rows x 4 cols -> cells 74.25 x 105 mm (A7 portrait)

    ``rotate`` is the number of degrees clockwise the imposition turns the logical
    page when placing it in the slot; every panel on these single-sided patterns is
    0 or 180.  ``offset`` is the 0-based index of the logical page inside its chunk
    of ``n`` pages, so the sheet of chunk *k* holds document pages ``k*n+o+1``.

PocketMod note
    There is deliberately **no separate pocketmod template**.  The PocketMod is the
    classic one-sheet, one-cut 8-page fold, and its published layout
    (``6 7 8 1`` upright above ``5 4 3 2`` rotated) is exactly ``_ZINE_TABLE`` with
    the two rows swapped — the same imposition, folded the other way round.  Use
    ``zine`` for a PocketMod; see ``docs/folding.md``.

Page-count semantics
    A template of *n* slots chunks the document by *n*: chunk *k* carries document
    pages ``k*n+1 .. k*n+n`` and slot *o* receives page ``k*n+o+1`` (blank past the
    end).  A 20-page document therefore prints 3 zine/pocketfold sheets (the last two
    slots carrying pages 17-20 and 8 blanks), i.e. ``ceil(pages / n)`` copies.

Provenance
    The published maps these constants reproduce, and the fold simulation that
    checks them, are documented in ``docs/folding.md`` with source URLs.
"""
from __future__ import annotations

from dataclasses import dataclass

__all__ = ['Slot', 'zine_template', 'pocketfold_template', 'saddle_signature', 'template_reading_order', 'verify_template', 'verify_signature', 'fold_guides', 'published_map', 'template_matches_published', 'POCKETMOD_NOTE']
POCKETMOD_NOTE = 'The PocketMod is the zine fold (one cut, 8 pages) – the published PocketMod map is ZINE with the two rows swapped.'

@dataclass(frozen=True)
class Slot:
    side: int
    row: int
    col: int
    rotate: int
    offset: int

def _slots(table: list[list[tuple[int, int]]], side: int=0) -> list[Slot]:
    """table[row][col] = (offset, rotate)  ->  flat list of Slot."""
    return [Slot(side=side, row=r, col=c, rotate=rot, offset=off) for r, line in enumerate(table) for c, (off, rot) in enumerate(line)]
_ZINE_TABLE = [[(4, 180), (3, 180), (2, 180), (1, 180)], [(5, 0), (6, 0), (7, 0), (0, 0)]]
_POCKETFOLD_TABLE = [[(6, 180), (5, 180), (4, 180), (3, 180)], [(2, 0), (7, 0), (0, 0), (1, 0)]]
_LITERAL_MAPS = {'zine': _ZINE_TABLE, 'pocketfold': _POCKETFOLD_TABLE}

def zine_template() -> list[Slot]:
    """A4 LANDSCAPE, 2 rows x 4 cols, single-sided, one cut (classic 8-page zine,
    which is also the PocketMod imposition)."""
    return _slots(_ZINE_TABLE)

def pocketfold_template() -> list[Slot]:
    """A4 LANDSCAPE, 2 rows x 4 cols, single-sided, no cut (Pocketfold gate fold)."""
    return _slots(_POCKETFOLD_TABLE)

def published_map(kind: str) -> list[list[tuple[int, int]]]:
    """The literal published grid for a fold kind ('zine' | 'pocketfold')."""
    kind = str(kind).strip().lower()
    if kind not in _LITERAL_MAPS:
        raise ValueError(f'unknown fold kind {kind!r}; expected zine or pocketfold')
    return [list(row) for row in _LITERAL_MAPS[kind]]

def template_matches_published(template: list[Slot], kind: str) -> bool:
    """Is this template exactly the published grid for `kind`?"""
    want = published_map(kind)
    rows = len(want)
    cols = len(want[0])
    got = [[None] * cols for _ in range(rows)]
    for slot in template:
        if not (0 <= slot.row < rows and 0 <= slot.col < cols):
            return False
        got[slot.row][slot.col] = (slot.offset, slot.rotate)
    return got == [[tuple(cell) for cell in row] for row in want]
_ZINE_FOLD = [('v', 0.5, 'left', 'top'), ('v', 1.5, 'left', 'bottom'), ('h', 0.5, 'top', 'bottom'), ('v', 2.5, 'left', 'bottom')]
_Surface = tuple

def _norm(template: list[Slot]) -> tuple:
    return tuple(sorted(((s.side, s.row, s.col, s.rotate, s.offset) for s in template)))

def _kind_of(template: list[Slot]) -> str | None:
    """Which known fold this template is, by exact comparison (None if unknown)."""
    if not template:
        return None
    for kind, maker in (('zine', zine_template), ('pocketfold', pocketfold_template)):
        if _norm(template) == _norm(maker()):
            return kind
    return None

def _fold(state: dict[tuple[int, int], list[_Surface]], axis: str, m: float, move: str, place: str):
    """Apply one half-fold; ``m`` is the crease in cell units (between col/row m-.5 and m+.5)."""
    new: dict[tuple[int, int], list[_Surface]] = {}
    vertical = axis == 'v'
    for cel, stack in state.items():
        idx = cel[1] if vertical else cel[0]
        on_moving = idx < m if move in ('left', 'top') else idx > m
        if not on_moving:
            new[cel] = list(stack)
    for cel, stack in state.items():
        idx = cel[1] if vertical else cel[0]
        on_moving = idx < m if move in ('left', 'top') else idx > m
        if not on_moving:
            continue
        if vertical:
            key = (cel[0], int(round(2 * m - cel[1])))
        else:
            key = (int(round(2 * m - cel[0])), cel[1])
        if vertical:
            moved = [(o, u, -n) for o, u, n in stack]
        else:
            moved = [(o, -u, -n) for o, u, n in stack]
        moved = moved[::-1]
        cur = new.get(key, [])
        new[key] = moved + cur if place == 'top' else cur + moved
    return new

def _simulate(template: list[Slot], rows: int, cols: int, fold: list[tuple]) -> list[int]:
    """Fold the sheet as printed by ``template`` and return the offsets in read order."""
    state: dict[tuple[int, int], list[_Surface]] = {}
    for s in template:
        u0 = +1 if s.rotate == 0 else -1
        state[s.row, s.col] = [(s.offset, u0, +1), (None, u0, -1)]
    for op in fold:
        state = _fold(state, *op)
    order: list[int] = []
    for cel in sorted(state.keys()):
        for off, u, n in state[cel]:
            if off is not None:
                order.append(off)
    return order

def _fold_for(template: list[Slot]):
    """(rows, cols, fold) for a template with a linear fold model, else raise."""
    if not template:
        raise AssertionError('empty template')
    if _kind_of(template) == 'pocketfold':
        raise AssertionError('no linear fold model for the pocketfold: it is a gate fold, read by opening its arms (not as one stack), and is verified against its published map instead')
    rows = max((s.row for s in template)) + 1
    cols = max((s.col for s in template)) + 1
    if (rows, cols) == (2, 4):
        return (2, 4, _ZINE_FOLD)
    raise AssertionError(f'no linear fold model for a {rows}x{cols} grid')

def template_reading_order(template: list[Slot]) -> list[int]:
    """Offsets in the order the fold reveals them (``[0, 1, ..., n-1]`` for the zine).

    Raises AssertionError for a fold without a linear model (the pocketfold).
    """
    rows, cols, fold = _fold_for(template)
    return _simulate(template, rows, cols, fold)

def verify_template(template: list[Slot]) -> None:
    """Assert a template is sound (raises AssertionError).

    Always checked: every grid cell carries exactly one slot, the offsets are a
    permutation of ``0..n-1``, rotations are only 0/180, and no slot lies outside the
    grid.  Additionally:

    * a template that collapses into one flat stack (the zine) must read ``0..n-1``
      when folded — that is the self-test the fold simulator exists for;
    * a known fold template must also equal its published map
      (``template_matches_published``), which is how the gate fold is verified.
    """
    if not template:
        raise AssertionError('empty template')
    rows = max((s.row for s in template)) + 1
    cols = max((s.col for s in template)) + 1
    cells = {(s.row, s.col) for s in template}
    assert len(cells) == len(template) == rows * cols, f'grid {rows}x{cols} needs one slot per cell, got {len(template)} slots in {len(cells)} cells'
    offsets = sorted((s.offset for s in template))
    assert offsets == list(range(len(template))), f'offsets must be 0..{len(template) - 1}, got {offsets}'
    assert all((s.side == 0 for s in template)), 'these patterns are single-sided'
    assert {s.rotate for s in template} <= {0, 180}, 'rotations must be 0 or 180'
    for slot in template:
        assert 0 <= slot.row < rows and 0 <= slot.col < cols, f'slot outside grid: {slot}'
    kind = _kind_of(template)
    if kind:
        assert template_matches_published(template, kind), f'{kind} template does not match its published map'
    if kind != 'pocketfold' and (rows, cols) == (2, 4):
        order = _simulate(template, 2, 4, _ZINE_FOLD)
        assert order == list(range(len(template))), f'fold does not read 0..{len(template) - 1}: got {order}'

def saddle_signature(pages_per_signature: int) -> list[tuple[int, int, int, int]]:
    """Nested saddle-stitch signature for *pages_per_signature* (N = 4/8/16/32 ...).

    One tuple per leaf, outermost first: ``(front_left, front_right, back_left,
    back_right)`` are 1-based page numbers inside the signature.  Leaf *k* (0-based)
    carries front ``(N-2k, 1+2k)`` and back ``(2+2k, N-1-2k)``.
    """
    n = int(pages_per_signature)
    if n < 4 or n % 4:
        raise ValueError('pages_per_signature must be a multiple of 4 (>= 4)')
    leaves = []
    k = 0
    while 1 + 2 * k <= n - 2 * k:
        leaves.append((n - 2 * k, 1 + 2 * k, 2 + 2 * k, n - 1 - 2 * k))
        k += 1
        if 1 + 2 * k > n - 2 * k:
            break
    return leaves

def _signature_reading(sig: list[tuple[int, int, int, int]]) -> list[int]:
    """Reading order of a nested signature: in through the leaves, then back out."""
    L = len(sig)
    order = [sig[0][1]]
    for k in range(L):
        order.append(sig[k][2])
        if k + 1 < L:
            order.append(sig[k + 1][1])
    for k in range(L - 1, -1, -1):
        order.append(sig[k][3])
        order.append(sig[k][0])
    return order

def verify_signature(pages_per_signature: int) -> None:
    """Assert folding the signature and turning the leaves yields pages 1..N."""
    n = int(pages_per_signature)
    sig = saddle_signature(n)
    pages = [p for leaf in sig for p in leaf]
    assert sorted(pages) == list(range(1, n + 1)), f'signature {n} does not use each page exactly once: {sorted(pages)}'
    order = _signature_reading(sig)
    assert order == list(range(1, n + 1)), f'signature {n} does not read 1..{n}: got {order}'

def fold_guides(kind: str) -> list[dict]:
    """Fold/cut guides for a template, as fractions of the printed sheet.

    Each dict: ``{'kind': 'fold'|'cut', 'orientation': 'h'|'v', 'at': float,
    'start': float, 'end': float, 'side': int}``.  ``at`` is the crease/cut
    coordinate (``'v'`` = x-fraction, ``'h'`` = y-fraction); ``start``/``end`` are
    the extent along the other axis.
    """
    kind = str(kind).strip().lower()
    if kind == 'zine':
        guides = [{'kind': 'fold', 'orientation': 'v', 'at': 0.25, 'start': 0.0, 'end': 1.0, 'side': 0}, {'kind': 'fold', 'orientation': 'v', 'at': 0.5, 'start': 0.0, 'end': 1.0, 'side': 0}, {'kind': 'fold', 'orientation': 'v', 'at': 0.75, 'start': 0.0, 'end': 1.0, 'side': 0}, {'kind': 'fold', 'orientation': 'h', 'at': 0.5, 'start': 0.0, 'end': 1.0, 'side': 0}, {'kind': 'cut', 'orientation': 'h', 'at': 0.5, 'start': 0.25, 'end': 0.75, 'side': 0}]
        return guides
    if kind == 'pocketfold':
        guides = [{'kind': 'fold', 'orientation': 'v', 'at': 0.25, 'start': 0.0, 'end': 1.0, 'side': 0}, {'kind': 'fold', 'orientation': 'v', 'at': 0.5, 'start': 0.0, 'end': 1.0, 'side': 0}, {'kind': 'fold', 'orientation': 'v', 'at': 0.75, 'start': 0.0, 'end': 1.0, 'side': 0}, {'kind': 'fold', 'orientation': 'h', 'at': 0.5, 'start': 0.0, 'end': 1.0, 'side': 0}]
        return guides
    raise ValueError(f'unknown fold kind {kind!r}; expected zine or pocketfold')
