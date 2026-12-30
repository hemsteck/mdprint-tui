"""Dense-table continuation planner (item 91).

Splits long pipe tables into page-sized chunks with repeated headers, mixed-width band
detection, continuation markers and companion prose between chunks. The planner is pure
and deterministic; `rewrite_dense_tables` applies the plan to Markdown as valid tables.
"""
from __future__ import annotations

import re

_PIPE_LINE = re.compile(r'^\s*\|.*\|\s*$')
_DELIM_CELL = re.compile(r'^\s*:?-{2,}:?\s*$')


def _cells(line):
    stripped = line.strip()
    if stripped.startswith('|'):
        stripped = stripped[1:]
    if stripped.endswith('|'):
        stripped = stripped[:-1]
    return [cell.strip() for cell in re.split(r'(?<!\\)\|', stripped)]


def _delimiter(line):
    cells = _cells(line)
    return bool(cells) and all(_DELIM_CELL.match(cell or '') for cell in cells)


def parse_pipe_tables(markdown):
    """Return all pipe tables with line spans, header/delimiter, rows, caption and bands."""
    lines = str(markdown or '').splitlines()
    tables = []
    index = 0
    while index < len(lines):
        line = lines[index]
        if not _PIPE_LINE.match(line):
            index += 1
            continue
        if index + 1 >= len(lines) or not _PIPE_LINE.match(lines[index + 1]) or not _delimiter(lines[index + 1]):
            index += 1
            continue
        header_line = line
        delim_line = lines[index + 1]
        columns = len(_cells(delim_line))
        rows = []
        end = index + 2
        while end < len(lines) and _PIPE_LINE.match(lines[end]):
            cells = _cells(lines[end])
            rows.append({'line': end, 'raw': lines[end], 'cells': cells, 'columns': len(cells)})
            end += 1
        caption = ''
        start = index
        look = index - 1
        while look >= 0 and lines[look].strip().startswith('Table:'):
            caption = lines[look].strip()[6:].strip()
            start = look
            break
        bands = []
        for r_index, row in enumerate(rows):
            if bands and bands[-1]['columns'] == row['columns']:
                bands[-1]['end_row'] = r_index
            else:
                bands.append({'start_row': r_index, 'end_row': r_index, 'columns': row['columns']})
        tables.append({
            'index': len(tables) + 1,
            'start_line': start,
            'header_line': index,
            'delimiter_line': index + 1,
            'end_line': end,
            'header': header_line,
            'delimiter': delim_line,
            'columns': columns,
            'rows': rows,
            'caption': caption,
            'bands': bands,
            'mixed_width': len({row['columns'] for row in rows}) > 1,
        })
        index = end
    return tables


def plan_dense_tables(markdown, *, rows_per_page=16, continuation_caption=True, companion_prose=True):
    """Plan continuation chunks for tables that span more than one page."""
    limit = max(1, int(rows_per_page or 16))
    tables = parse_pipe_tables(markdown)
    plan_tables = []
    continuations = []
    for table in tables:
        total_rows = len(table['rows'])
        chunks = []
        if total_rows <= limit:
            chunks.append({'page_index': 0, 'start_row': 0, 'end_row': total_rows - 1, 'rows': table['rows'], 'continued': False})
        else:
            start = 0
            page = 0
            while start < total_rows:
                end = min(total_rows, start + limit)
                chunks.append({'page_index': page, 'start_row': start, 'end_row': end - 1, 'rows': table['rows'][start:end], 'continued': page > 0})
                start = end
                page += 1
        base = f"Table {table['index']}." + (f" {table['caption']}" if table['caption'] else '')
        for chunk in chunks:
            marker = ''
            prose = ''
            if chunk['continued']:
                marker = f'{base} (continued)' if continuation_caption else f"Table {table['index']} (continued)"
                if companion_prose:
                    prose = f'{marker} — rows {chunk["start_row"] + 1}–{chunk["end_row"] + 1} of {total_rows}.'
                chunk['marker'] = marker
                chunk['companion_prose'] = prose
                continuations.append({
                    'table_index': table['index'], 'page_index': chunk['page_index'],
                    'start_row': chunk['start_row'], 'end_row': chunk['end_row'],
                    'marker': marker, 'companion_prose': prose,
                    'bands': [band for band in table['bands'] if band['end_row'] >= chunk['start_row'] and band['start_row'] <= chunk['end_row']],
                })
            else:
                chunk['marker'] = ''
                chunk['companion_prose'] = ''
        plan_tables.append({
            'index': table['index'], 'caption': table['caption'], 'columns': table['columns'],
            'total_rows': total_rows, 'chunks': chunks, 'mixed_width': table['mixed_width'],
            'bands': table['bands'], 'dense': total_rows > limit,
        })
    return {
        'rows_per_page': limit,
        'tables': plan_tables,
        'continuations': continuations,
        'dense_tables': [table['index'] for table in plan_tables if table['dense']],
        'mixed_width_tables': [table['index'] for table in plan_tables if table['mixed_width']],
        'marker_count': len(continuations),
    }


def rewrite_dense_tables(markdown, plan=None):
    """Rewrite dense tables as repeated-header chunks separated by companion prose."""
    lines = str(markdown or '').splitlines()
    parsed = parse_pipe_tables(markdown)
    plan = plan or plan_dense_tables(markdown)
    replacements = {}
    for table_plan, table in zip(plan['tables'], parsed):
        if not table_plan['dense']:
            continue
        out = []
        header = lines[table['header_line']]
        delimiter = lines[table['delimiter_line']]
        for index, chunk in enumerate(table_plan['chunks']):
            if index > 0:
                out.append('')
                out.append(chunk.get('companion_prose') or chunk.get('marker') or '')
                out.append('')
            out.append(header)
            out.append(delimiter)
            for row in chunk['rows']:
                out.append(row['raw'])
        replacements[(table['start_line'], table['end_line'])] = out
    if not replacements:
        return str(markdown or '')
    result = []
    index = 0
    while index < len(lines):
        replaced = next(((span, out) for span, out in replacements.items() if span[0] == index), None)
        if replaced is not None:
            (start, end), out = replaced
            result.extend(out)
            index = end
        else:
            result.append(lines[index])
            index += 1
    return '\n'.join(result) + ('\n' if str(markdown).endswith('\n') else '')


def continuation_summary(plan):
    count = len(plan.get('continuations') or [])
    dense = plan.get('dense_tables') or []
    mixed = plan.get('mixed_width_tables') or []
    if not dense:
        return f"No dense tables (all tables fit within {plan.get('rows_per_page', 16)} rows); {len(mixed)} mixed-width table(s)."
    return f"{len(dense)} dense table(s), {count} continuation chunk(s), {len(mixed)} mixed-width table(s)."


__all__ = ['continuation_summary', 'parse_pipe_tables', 'plan_dense_tables', 'rewrite_dense_tables']
