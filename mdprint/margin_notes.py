"""True sidenote / margin-note placement engine (item 95).

Provides deterministic collision-free, baseline-aligned placement for margin notes,
plus CSS/markup helpers that switch the renderer from an in-column float to a true
outer-margin note when the page margin has room for it.
"""
from __future__ import annotations

import math
import re

NOTE_SPAN_RE = re.compile(r'<span class="mdp-sidenote[^"]*"[^>]*>.*?</span>', re.S)


def snap_to_baseline(value_mm, top_margin_mm=0.0, baseline_mm=0.0):
    """Round a note top down to the next baseline row (or leave it when grid is off)."""
    value = float(value_mm or 0.0)
    if not baseline_mm or baseline_mm <= 0:
        return round(value, 3), False
    offset = max(0.0, value - top_margin_mm)
    step = math.ceil((offset - 1e-9) / baseline_mm)
    snapped = top_margin_mm + step * baseline_mm
    return round(snapped, 3), True


def estimate_note_height_mm(text, width_mm, body_pt=8.0, leading=1.25, min_height_mm=3.0):
    """Cheap deterministic height estimate for a note from its text length."""
    text = str(text or '')
    chars_per_line = max(8, int(float(width_mm or 34.0) / max(0.8, float(body_pt or 8.0) * 0.3528 * 0.5)))
    lines = max(1, int(math.ceil(len(text) / chars_per_line)))
    line_mm = max(2.0, float(body_pt or 8.0) * 0.3528 * float(leading or 1.25))
    return round(max(float(min_height_mm), lines * line_mm), 3)


def plan_margin_notes(notes, *, page_height_mm=297.0, top_margin_mm=15.0, bottom_margin_mm=15.0,
                      baseline_mm=0.0, min_gap_mm=1.0, default_side='right'):
    """Place notes on pages without overlaps, snapping tops to the baseline grid.

    Each note dict: ``anchor_y_mm``, ``height_mm``, optional ``side``, ``anchor``,
    ``text``. Returns placement dicts with ``page``, ``top_mm``, ``bottom_mm``,
    ``side``, ``collision``, ``deferred``, ``baseline_aligned`` and ``moved_mm``.

    Notes are considered in anchor order per side. A note that cannot fit before the
    bottom margin is deferred to the next page (page-break rule: notes stay whole and
    read on); collisions push the later note down until it clears the earlier one.
    """
    top = float(top_margin_mm or 0.0)
    bottom = float(page_height_mm or 297.0) - float(bottom_margin_mm or 0.0)
    gap = max(0.0, float(min_gap_mm or 0.0))
    placed = []
    page_cursor = {}
    for index, note in enumerate(notes or []):
        side = str(note.get('side') or default_side or 'right')
        height = max(1.0, float(note.get('height_mm') or 3.0))
        anchor_y = max(top, float(note.get('anchor_y_mm') or top))
        page = int(note.get('page') or 0)
        key = (page, side)
        cursor = page_cursor.get(key, top)
        target = max(anchor_y, cursor)
        snapped, aligned = snap_to_baseline(target, top, baseline_mm)
        if snapped < target - 1e-6:
            snapped, aligned = snap_to_baseline(target + baseline_mm, top, baseline_mm)
        target = snapped
        collision = cursor > anchor_y + 1e-6 and target > anchor_y + 1e-6
        deferred = False
        if target + height > bottom:
            page += 1
            deferred = True
            key = (page, side)
            cursor = page_cursor.get(key, top)
            target = cursor
            snapped, aligned = snap_to_baseline(target, top, baseline_mm)
            if snapped + height > bottom:
                target = top
                snapped, aligned = snap_to_baseline(target, top, baseline_mm)
            target = snapped
            collision = False
        page_cursor[key] = target + height + gap
        placed.append({
            'index': index,
            'page': page,
            'side': side,
            'anchor': note.get('anchor', ''),
            'top_mm': round(target, 3),
            'bottom_mm': round(target + height, 3),
            'height_mm': round(height, 3),
            'anchor_y_mm': round(anchor_y, 3),
            'moved_mm': round(target - anchor_y, 3),
            'collision': collision,
            'deferred': deferred,
            'baseline_aligned': bool(aligned),
            'overflow': target + height > bottom + 1e-6,
        })
    return placed


def placement_conflicts(placements):
    """Return pairs of placements on the same page/side whose vertical spans overlap."""
    conflicts = []
    ordered = sorted(placements or [], key=lambda item: (item.get('page', 0), item.get('side', ''), item.get('top_mm', 0)))
    for left_index, left in enumerate(ordered):
        for right in ordered[left_index + 1:]:
            if (left.get('page'), left.get('side')) != (right.get('page'), right.get('side')):
                continue
            if right.get('top_mm', 0) < left.get('bottom_mm', 0) - 1e-6:
                conflicts.append((left.get('index'), right.get('index')))
    return conflicts


def can_use_outer_margin(job, geom, width_mm=None, gutter_mm=4.0):
    """True outer-margin notes need one text column and enough outer page margin."""
    content = getattr(job, 'content', None)
    if content is None or not bool(getattr(content, 'sidenotes', False)):
        return False
    columns = int(getattr(content, 'columns', 0) or getattr(geom, 'content_columns', 1) or 1)
    if columns > 1:
        return False
    width = float(width_mm if width_mm is not None else (getattr(content, 'sidenote_width_mm', 34.0) or 34.0))
    side = str(getattr(content, 'sidenote_side', 'right') or 'right')
    margins = getattr(geom, 'margins', (12.0, 12.0, 12.0, 12.0))
    try:
        left, right = float(margins[3]), float(margins[1])
    except (TypeError, ValueError, IndexError):
        left = right = 12.0
    outer = right if side != 'left' else left
    return outer >= width + gutter_mm - 1e-6


def margin_note_css(job, geom, width_mm=None, gutter_mm=4.0):
    """Generate CSS for true outer-margin notes with baseline and page-break rules."""
    content = getattr(job, 'content', None)
    if content is None:
        return ''
    width = float(width_mm if width_mm is not None else (getattr(content, 'sidenote_width_mm', 34.0) or 34.0))
    side = str(getattr(content, 'sidenote_side', 'right') or 'right')
    baseline = float(getattr(content, 'baseline_grid_mm', 0.0) or 0.0)
    body = float(getattr(content, 'body_size_pt', 9.0) or 9.0)
    note_pt = max(5.0, body * 0.82)
    if baseline > 0:
        line = max(1.2, round((baseline / max(1.0, note_pt * 0.3528)) * 100) / 100)
    else:
        line = float(getattr(content, 'leading', 1.25) or 1.25)
    outer = 'right' if side != 'left' else 'left'
    align = 'left' if outer == 'right' else 'right'
    return (
        '/* true outer-margin sidenotes (item 95) */\n'
        f'.mdp-sidenotes-outer .mdp-sidenote-anchor {{ position: relative; }}\n'
        f'.mdp-sidenotes-outer .mdp-sidenote {{ position: absolute; top: 0; float: none; clear: none; '
        f'width: {width:.2f}mm; max-width: {width:.2f}mm; margin: 0; '
        f'{"inset-inline-start: calc(100% + " + str(gutter_mm) + "mm);" if outer == "right" else "inset-inline-end: calc(100% + " + str(gutter_mm) + "mm);"} '
        f'font-size: {note_pt:.2f}pt; line-height: {line:.2f}; text-align: {align}; '
        'break-inside: avoid; page-break-inside: avoid; orphans: 2; widows: 2; hyphens: auto; }\n'
        '.mdp-sidenotes-outer .mdp-sidenote::before { content: ""; display: block; height: 0; }\n'
    )


def annotate_sidenote_markup(markup, *, side='right', width_mm=34.0):
    """Wrap each rendered sidenote span in an anchor wrapper and number it for placement."""
    if 'mdp-sidenote' not in str(markup or ''):
        return markup
    counter = {'n': 0}

    def wrap(match):
        counter['n'] += 1
        span = match.group(0)
        css_class = 'mdp-side-left' if str(side).lower() == 'left' else 'mdp-side-right'
        span = span.replace('class="mdp-sidenote', f'data-mdp-sidenote="{counter["n"]}" class="mdp-sidenote {css_class} ', 1)
        return f'<span class="mdp-sidenote-anchor" data-mdp-note-anchor="{counter["n"]}">{span}</span>'

    return NOTE_SPAN_RE.sub(wrap, str(markup))


__all__ = ['NOTE_SPAN_RE', 'annotate_sidenote_markup', 'can_use_outer_margin', 'estimate_note_height_mm', 'margin_note_css', 'placement_conflicts', 'plan_margin_notes', 'snap_to_baseline']
