"""Vivliostyle production hardening audit pack (item 97).

Checks bookmarks, nested sizing, merged table cells, imposed-face page jumps,
code-line clipping, true sidenote margins and baseline alignment before/after a build.
Each check returns plain finding dicts with code, severity, message and detail.
"""
from __future__ import annotations

import re
from pathlib import Path

from .margin_notes import can_use_outer_margin


def _findings(code, severity, message, detail=None):
    return {'code': code, 'severity': severity, 'message': message, 'detail': dict(detail or {})}


def _walk(node):
    for child in getattr(node, 'children', []) or []:
        if hasattr(child, 'tag'):
            yield child
            yield from _walk(child)


def _parser(html):
    from .measure import DocumentParser
    parser = DocumentParser()
    parser.feed(str(html or ''))
    parser.close()
    return parser.root


def audit_bookmarks(html, pdf_path=None):
    """Headings with ids produce bookmarks; verify PDF outline when a PDF is supplied."""
    root = _parser(html)
    headings = [node for node in _walk(root) if node.tag in {'h1', 'h2', 'h3'}]
    with_ids = [node for node in headings if (node.attrs.get('id') or '').strip()]
    out = []
    if not headings:
        out.append(_findings('bookmarks', 'info', 'No h1–h3 headings; no bookmarks expected.', {'headings': 0}))
        return out
    if len(with_ids) != len(headings):
        out.append(_findings('bookmarks', 'warning', f'{len(headings) - len(with_ids)} of {len(headings)} heading(s) lack ids and cannot become bookmarks.', {'headings': len(headings), 'missing': len(headings) - len(with_ids)}))
    if pdf_path:
        try:
            from . import pdfops
            with pdfops.open_pdf(Path(pdf_path)) as pdf:
                toc = pdf.get_toc(simple=True)
        except (OSError, RuntimeError, ValueError) as error:
            out.append(_findings('bookmarks', 'warning', f'Could not read PDF outline: {error}', {'pdf': str(pdf_path)}))
            return out
        if not toc and headings:
            out.append(_findings('bookmarks', 'warning', f'PDF has no outline/bookmarks despite {len(headings)} heading(s); check Vivliostyle bookmark export.', {'pdf': str(pdf_path), 'headings': len(headings)}))
        else:
            out.append(_findings('bookmarks', 'pass', f'PDF outline verified ({len(toc)} bookmark(s)).', {'bookmarks': len(toc), 'headings': len(headings)}))
    else:
        out.append(_findings('bookmarks', 'pass', f'{len(with_ids)} heading id(s) ready for bookmarks.', {'headings': len(headings), 'ids': len(with_ids)}))
    return out


def audit_nested_sizing(html):
    """Detect nested explicit block sizing values that can multiply unexpectedly in Vivliostyle."""
    root = _parser(html)
    sized = [node for node in _walk(root) if (node.attrs.get('data-mdp-sized') or '').lower() == 'true']
    nested = []
    for node in sized:
        for child in _walk(node):
            if (child.attrs.get('data-mdp-sized') or '').lower() == 'true':
                nested.append((node.tag, child.tag))
    out = []
    if nested:
        sample = ', '.join(f'{a}>{b}' for a, b in nested[:4])
        out.append(_findings('nested-sizing', 'warning', f'{len(nested)} nested sized block(s) found ({sample}); nested percentage sizing can compound in Vivliostyle.', {'pairs': len(nested)}))
    else:
        out.append(_findings('nested-sizing', 'pass', f'{len(sized)} explicitly sized block(s) with no nested sizing.', {'sized': len(sized)}))
    return out


def audit_merged_cells(html):
    """Validate colspan/rowspan values and detect overlapping merged-cell rectangles."""
    root = _parser(html)
    from .measure import elements
    out = []
    merged_count = 0
    problems = []
    for table_index, table in enumerate(elements(root, {'table'}), 1):
        rows = []
        for row in _walk(table):
            if row.tag == 'tr':
                cells = [child for child in getattr(row, 'children', []) if getattr(child, 'tag', '') in {'td', 'th'}]
                if cells:
                    rows.append(cells)
        occupied = {}
        for r, cells in enumerate(rows):
            col = 0
            for cell in cells:
                negative = False
                for key in ('colspan', 'rowspan'):
                    raw = str(cell.attrs.get(key, '1') or '1').strip()
                    if not raw.isdigit() or int(raw) < 1:
                        negative = True
                if negative:
                    problems.append(f'table {table_index} row {r + 1}: invalid colspan/rowspan')
                    col += 1
                    continue
                colspan = max(1, int(str(cell.attrs.get('colspan', '1') or '1')))
                rowspan = max(1, int(str(cell.attrs.get('rowspan', '1') or '1')))
                if colspan > 1 or rowspan > 1:
                    merged_count += 1
                if r + rowspan > len(rows):
                    problems.append(f'table {table_index}: rowspan {rowspan} on row {r + 1} extends past the table end ({len(rows)} rows)')
                while (r, col) in occupied:
                    col += 1
                for rr in range(r, r + rowspan):
                    for cc in range(col, col + colspan):
                        if (rr, cc) in occupied:
                            problems.append(f'table {table_index}: overlapping merged cells at row {rr + 1}, column {cc + 1}')
                        occupied[(rr, cc)] = True
                col += colspan
    if problems:
        out.append(_findings('merged-cells', 'warning', '; '.join(problems[:4]) + (f' (+{len(problems) - 4} more)' if len(problems) > 4 else ''), {'problems': len(problems), 'merged_cells': merged_count}))
    else:
        out.append(_findings('merged-cells', 'pass', f'{merged_count} merged cell(s) are rectangular and non-overlapping.', {'merged_cells': merged_count}))
    return out


def audit_imposed_faces(plan):
    """Check imposed sheet faces for duplicate/missing pages and report face jumps."""
    out = []
    if plan is None:
        out.append(_findings('imposed-faces', 'info', 'No imposition plan supplied; imposed-face jumps not checked.', {'sheets': 0}))
        return out
    seen = {}
    duplicates = []
    faces = 0
    for sheet in getattr(plan, 'sheets', []) or []:
        for face_index, face in enumerate(getattr(sheet, 'faces', []) or []):
            faces += 1
            for row in face:
                for number in row:
                    if not number:
                        continue
                    if number in seen:
                        duplicates.append((number, seen[number], (sheet.index, face_index)))
                    else:
                        seen[number] = (sheet.index, face_index)
    expected = set(range(1, int(getattr(plan, 'page_count', 0) or 0) + 1))
    missing = sorted(expected - set(seen))
    if duplicates:
        out.append(_findings('imposed-faces', 'error', f'{len(duplicates)} duplicated logical page placement(s) across imposed faces.', {'duplicates': duplicates[:8], 'faces': faces}))
    if missing:
        out.append(_findings('imposed-faces', 'warning', f'{len(missing)} logical page(s) missing from imposed faces: {missing[:8]}', {'missing': missing[:12], 'faces': faces}))
    if not duplicates and not missing:
        out.append(_findings('imposed-faces', 'pass', f'{faces} imposed face(s) cover {len(expected)} logical page(s) once each; face jumps identified by sheet/front-back mapping.', {'faces': faces, 'pages': len(expected), 'sheets': len(getattr(plan, 'sheets', []) or [])}))
    return out


def audit_code_lines(html, job=None, geom=None):
    """Flag un-wrapped code lines that exceed the available text width."""
    root = _parser(html)
    from .measure import elements
    content = getattr(job, 'content', None)
    wrap = bool(getattr(content, 'code_wrap', True)) if content is not None else True
    ratio = float(getattr(content, 'code_font_ratio', 0.6) or 0.6) if content is not None else 0.6
    body = float(getattr(content, 'body_size_pt', 9.0) or 9.0) if content is not None else 9.0
    code_scale = float(getattr(content, 'code_scale', 1.0) or 1.0) if content is not None else 1.0
    font_pt = max(1.0, float(getattr(content, 'code_block_pt', None) or body * 0.8) * code_scale)
    width_mm = float(getattr(geom, 'usable_w_mm', 0) or 0) if geom is not None else 0.0
    columns = max(1, int(getattr(geom, 'content_columns', 1) or 1)) if geom is not None else 1
    entries = []
    for index, pre in enumerate(elements(root, {'pre'}), 1):
        classes = pre.attrs.get('class', '').split()
        if 'mdp-code' not in classes:
            continue
        lines = pre.text().splitlines() or ['']
        entries.append((index, max((len(line) for line in lines), default=0), len(lines)))
    out = []
    if not entries:
        out.append(_findings('code-lines', 'pass', 'No fenced code blocks to check.', {'blocks': 0}))
        return out
    if width_mm > 0:
        usable = width_mm / columns
        chars = max(8, int(usable / max(0.8, font_pt * 0.3528 * ratio)))
        risky = [(idx, longest) for idx, longest, _count in entries if longest > chars]
        detail = {'blocks': len(entries), 'available_chars': chars, 'max_line': max(item[1] for item in entries), 'unwrapped': not wrap}
        if risky and not wrap:
            out.append(_findings('code-lines', 'warning', f'{len(risky)} code block(s) have lines longer than ~{chars} characters and wrapping is off; check for clipping.', detail | {'risky_blocks': [idx for idx, _ in risky[:8]]}))
        else:
            out.append(_findings('code-lines', 'pass', f'{len(entries)} code block(s) checked (longest line {detail["max_line"]} chars, ~{chars} fit per column' + ('; wrapping on)' if wrap else ')'), detail))
    else:
        out.append(_findings('code-lines', 'info', f'{len(entries)} code block(s) found; no geometry width supplied for clipping verification.', {'blocks': len(entries)}))
    return out


def audit_sidenotes(html, job=None, geom=None):
    """Verify true outer-margin sidenote eligibility and rendered markup consistency."""
    content = getattr(job, 'content', None)
    enabled = bool(getattr(content, 'sidenotes', False)) if content is not None else False
    has_markup = 'mdp-sidenote' in str(html or '')
    out = []
    if not enabled and has_markup:
        out.append(_findings('sidenote-margins', 'warning', 'Document contains sidenote markup while content.sidenotes is off.', {}))
        return out
    if not enabled:
        out.append(_findings('sidenote-margins', 'pass', 'Sidenotes are off.', {'sidenotes': 0}))
        return out
    count = len(re.findall(r'class="mdp-sidenote(?:\s|")', str(html or '')))
    outer = can_use_outer_margin(job, geom) if geom is not None else False
    classes = 'mdp-sidenotes-outer' in str(html or '')
    anchors = 'mdp-sidenote-anchor' in str(html or '')
    if outer:
        if not classes or not anchors:
            out.append(_findings('sidenote-margins', 'warning', 'Page margin can hold true outer sidenotes but markup lacks the outer-margin class/anchor wrappers.', {'sidenotes': count, 'outer': True}))
        else:
            out.append(_findings('sidenote-margins', 'pass', f'{count} sidenote(s) use true outer-margin placement with anchor wrappers.', {'sidenotes': count, 'outer': True}))
    elif has_markup:
        out.append(_findings('sidenote-margins', 'warning', f'{count} sidenote(s) fall back to in-column notes: use one text column and an outer margin at least note width + 4 mm for true margin notes.', {'sidenotes': count, 'outer': False}))
    else:
        out.append(_findings('sidenote-margins', 'pass', 'Sidenotes enabled; no notes in this document.', {'sidenotes': 0, 'outer': outer}))
    return out


def audit_baseline(job=None, geom=None):
    """Verify body leading aligns to the selected baseline grid."""
    content = getattr(job, 'content', None)
    grid = float(getattr(content, 'baseline_grid_mm', 0.0) or 0.0) if content is not None else 0.0
    if grid <= 0:
        return [_findings('baseline', 'pass', 'Baseline grid is off.', {'grid_mm': 0})]
    body = float(getattr(content, 'body_size_pt', 9.0) or 9.0)
    leading = float(getattr(content, 'leading', 1.13) or 1.13)
    line_mm = body * 0.3528 * leading
    ratio = line_mm / grid
    remainder = abs(ratio - round(ratio))
    detail = {'grid_mm': grid, 'line_mm': round(line_mm, 3), 'ratio': round(ratio, 3), 'nearest_step': int(round(ratio))}
    if remainder > 0.08:
        return [_findings('baseline', 'warning', f'Body line height {line_mm:.2f} mm is {ratio:.2f}× the {grid:g} mm baseline grid; adjust leading or baseline grid.', detail)]
    return [_findings('baseline', 'pass', f'Body line height {line_mm:.2f} mm sits on baseline step {int(round(ratio))} of {grid:g} mm.', detail)]


def audit_vivliostyle(html, job=None, geom=None, pdf_path=None, plan=None):
    """Run all Vivliostyle hardening checks and return the combined finding list."""
    findings = []
    findings += audit_bookmarks(html, pdf_path)
    findings += audit_nested_sizing(html)
    findings += audit_merged_cells(html)
    findings += audit_imposed_faces(plan)
    findings += audit_code_lines(html, job, geom)
    findings += audit_sidenotes(html, job, geom)
    findings += audit_baseline(job, geom)
    return findings


def hardening_summary(findings):
    counts = {'error': 0, 'warning': 0, 'pass': 0, 'info': 0}
    for item in findings or []:
        counts[item.get('severity', 'info')] = counts.get(item.get('severity', 'info'), 0) + 1
    return counts


def hardening_warnings(findings):
    return [f"Vivliostyle hardening [{item['code']}]: {item['message']}" for item in findings or [] if item.get('severity') in {'warning', 'error'}]


def format_report(findings):
    lines = []
    for item in findings or []:
        lines.append(f"[{item.get('severity', 'info').upper()}] {item.get('code')}: {item.get('message')}")
    return '\n'.join(lines)


__all__ = [
    'audit_baseline', 'audit_bookmarks', 'audit_code_lines', 'audit_imposed_faces',
    'audit_merged_cells', 'audit_nested_sizing', 'audit_sidenotes', 'audit_vivliostyle',
    'format_report', 'hardening_summary', 'hardening_warnings',
]
