"""Workbench v10 core helpers: source inbox clipper, worksheets/quiz generator, storyboards."""
from __future__ import annotations

import html
import re
from pathlib import Path
from urllib.request import urlopen

_WEB_ITEM = ('provenance', 'title', 'url', 'date', 'description')


def clean_html(source: str, url: str = '') -> dict:
    """Convert HTML into readable Markdown with title/date/url provenance."""
    raw = str(source or '')
    title_match = re.search(r'<title[^>]*>(.*?)</title>', raw, re.I | re.S)
    title = html.unescape(re.sub(r'<[^>]+>', '', title_match.group(1)).strip()) if title_match else ''
    date_match = re.search(r'<meta[^>]+(?:property|name)=["\'](?:article:published_time|date|pubdate)["\'][^>]+content=["\']([^"\']+)', raw, re.I)
    description_match = re.search(r'<meta[^>]+(?:property|name)=["\'](?:description|og:description)["\'][^>]+content=["\']([^"\']+)', raw, re.I)
    description = html.unescape(description_match.group(1)) if description_match else ''
    body = re.sub(r'<(script|style|nav|header|footer|noscript)[^>]*>.*?</\1>', ' ', raw, flags=re.I | re.S)
    content = re.search(r'<(article|main)[^>]*>(.*?)</\1>', body, re.I | re.S)
    if content:
        body = content.group(2)
    body = re.sub(r'<h([1-6])[^>]*>(.*?)</h\1>', lambda m: '\n' + '#' * int(m.group(1)) + ' ' + re.sub(r'<[^>]+>', '', m.group(2)).strip() + '\n', body, flags=re.I | re.S)
    def _table(match):
        block = match.group(0)
        rows = []
        for row_html in re.findall(r'<tr[^>]*>(.*?)</tr>', block, re.I | re.S):
            cells = [html.unescape(re.sub(r'<[^>]+>', ' ', cell)).strip().replace('|', '\\|') for cell in re.findall(r'<t[hd][^>]*>(.*?)</t[hd]>', row_html, re.I | re.S)]
            if cells:
                rows.append(cells)
        if not rows:
            return ' '
        width = max(len(row) for row in rows)
        rows = [row + [''] * (width - len(row)) for row in rows]
        lines = ['| ' + ' | '.join(rows[0]) + ' |', '| ' + ' | '.join(['---'] * width) + ' |']
        lines += ['| ' + ' | '.join(row) + ' |' for row in rows[1:]]
        return '\n\n' + '\n'.join(lines) + '\n\n'

    body = re.sub(r'<table[^>]*>.*?</table>', _table, body, flags=re.I | re.S)
    body = re.sub(r'<img[^>]+src=["\']([^"\']+)["\'][^>]*>', lambda m: '\n\n![' + (re.search(r'alt=["\']([^"\']*)["\']', m.group(0), re.I).group(1) if re.search(r'alt=["\']([^"\']*)["\']', m.group(0), re.I) else 'image') + '](' + m.group(1) + ')\n\n', body, flags=re.I | re.S)
    body = re.sub(r'<pre[^>]*>(.*?)</pre>', lambda m: '\n\n```\n' + html.unescape(re.sub(r'<[^>]+>', '', m.group(1))).strip() + '\n```\n\n', body, flags=re.I | re.S)
    body = re.sub(r'<li[^>]*>(.*?)</li>', lambda m: '\n- ' + re.sub(r'<[^>]+>', '', m.group(1)).strip(), body, flags=re.I | re.S)
    body = re.sub(r'<p[^>]*>(.*?)</p>', lambda m: '\n\n' + re.sub(r'<[^>]+>', '', m.group(1)).strip() + '\n\n', body, flags=re.I | re.S)
    body = re.sub(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', lambda m: f'[{re.sub(r"<[^>]+>", "", m.group(2)).strip()}]({m.group(1)})', body, flags=re.I | re.S)
    body = re.sub(r'<[^>]+>', ' ', body)
    body = html.unescape(body)
    body = re.sub(r'[ \t]+', ' ', body)
    body = re.sub(r'\n{3,}', '\n\n', body).strip()
    meta = ['---', f'title: "{title.replace(chr(34), chr(39))}"', f'source_url: "{url}"', f'date: "{date_match.group(1) if date_match else ""}"']
    if description:
        meta.append(f'description: "{description.replace(chr(34), chr(39))}"')
    meta.extend(['---', ''])
    return {'title': title, 'url': url, 'date': date_match.group(1) if date_match else '', 'description': description, 'markdown': '\n'.join(meta) + '\n' + body + '\n'}


def _localise_images(markdown: str, destination: Path, base_url: str = '', opener=None) -> str:
    """Copy or download remote/file images referenced by clipped Markdown into a sibling assets folder."""
    import base64
    from urllib.parse import urljoin, urlparse
    assets = destination.with_suffix('.assets')
    counter = {'n': 0}

    def replace(match):
        alt, target = match.group(1), match.group(2).strip()
        if target.startswith(('data:image/', 'http://', 'https://')):
            try:
                if target.startswith('data:image/'):
                    header, encoded = target.split(',', 1)
                    suffix = '.png' if 'png' in header else '.jpg'
                    payload = base64.b64decode(encoded)
                    name = f'image-{counter["n"]}{suffix}'
                else:
                    full = urljoin(base_url, target) if base_url else target
                    reader = opener or (lambda link: urlopen(link, timeout=20).read())
                    payload = reader(full)
                    suffix = Path(urlparse(full).path).suffix or '.png'
                    name = f'image-{counter["n"]}{suffix}'
                counter['n'] += 1
                assets.mkdir(parents=True, exist_ok=True)
                (assets / name).write_bytes(payload)
                return f'![{alt}]({assets.name}/{name})'
            except (OSError, ValueError, TypeError):
                return match.group(0)
        return match.group(0)

    return re.sub(r'!\[([^\]]*)\]\(([^)\s]+)\)', replace, markdown)


def clip_source(source: str, destination: str | Path, *, url: str = '', opener=None) -> dict:
    """Clip a URL, HTML string or local file/PDF-readable text into a Markdown inbox item."""
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    source = str(source or '').strip()
    raw = ''
    url_value = url
    if source.startswith(('http://', 'https://')):
        url_value = url_value or source
        reader = opener or (lambda link: urlopen(link, timeout=20).read().decode('utf-8', 'replace'))
        raw = reader(source)
        if isinstance(raw, bytes):
            raw = raw.decode('utf-8', 'replace')
    elif source.lower().endswith(('.pdf', '.md', '.txt')) and Path(source).is_file():
        path = Path(source)
        if path.suffix.lower() == '.pdf':
            import pymupdf as fitz
            with fitz.open(str(path)) as pdf:
                raw = '\n\n'.join(page.get_text() for page in pdf)
            url_value = url_value or path.as_uri()
            title = path.stem
            markdown = f'---\ntitle: "{title}"\nsource_url: "{url_value}"\nsource_file: "{path}"\n---\n\n' + raw
            result = {'title': title, 'url': url_value, 'date': '', 'description': '', 'markdown': markdown}
        else:
            text = path.read_text(encoding='utf-8', errors='replace')
            if '<html' in text[:1000].lower():
                result = clean_html(text, url_value or path.as_uri())
            elif text.lstrip().startswith('---'):
                result = {'title': path.stem, 'url': url_value or path.as_uri(), 'date': '', 'description': '', 'markdown': text}
            else:
                frontend = f'---\ntitle: "{path.stem}"\nsource_file: "{path}"\nsource_url: "{url_value or path.as_uri()}"\n---\n\n'
                result = {'title': path.stem, 'url': url_value or path.as_uri(), 'date': '', 'description': '', 'markdown': frontend + text}
    else:
        result = clean_html(source, url_value)
    markdown = _localise_images(result['markdown'], destination, base_url=url_value or source if source.startswith(('http://', 'https://')) else '', opener=opener)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(markdown, encoding='utf-8')
    result['markdown'] = markdown
    result['path'] = str(destination)
    result['slug'] = destination.stem
    return result


def inbox_items(root: str | Path) -> list[dict]:
    """List Markdown items in an inbox folder with parsed provenance."""
    root = Path(root)
    items = []
    if not root.is_dir():
        return items
    for path in sorted(root.glob('*.md')):
        text = path.read_text(encoding='utf-8', errors='replace')
        title = path.stem
        url = ''
        date = ''
        match = re.search(r'^---\n(.*?)\n---', text, re.S)
        if match:
            for line in match.group(1).splitlines():
                if line.startswith('title:'):
                    title = line.split(':', 1)[1].strip().strip('"')
                elif line.startswith('source_url:'):
                    url = line.split(':', 1)[1].strip().strip('"')
                elif line.startswith('date:'):
                    date = line.split(':', 1)[1].strip().strip('"')
        items.append({'path': str(path), 'title': title, 'url': url, 'date': date, 'words': len(text.split())})
    return items


def import_inbox_items(job, paths) -> list[str]:
    """Append inbox Markdown paths to job inputs in order."""
    existing = list(getattr(job, 'inputs', None) or [])
    seen = {str(Path(p).resolve()).lower() for p in existing}
    added = []
    for path in paths:
        resolved = str(Path(path).resolve())
        if resolved.lower() not in seen:
            existing.append(resolved)
            seen.add(resolved.lower())
            added.append(resolved)
    if added:
        job.inputs = existing
        job.combine = True
    return added


def worksheet_markdown(template='quiz', *, title='Worksheet', questions=6, options=4, include_answers=False, page_break_every=0, separate_answer_key=False) -> str:
    """Generate worksheet/quiz/flashcard/fold-card/zine Markdown with optional answer key."""
    title = str(title or 'Worksheet')
    count = max(1, int(questions or 6))
    options = max(2, int(options or 4))
    lines = [f'# {title}', '']
    if template == 'quiz':
        lines += ['Name: ____________________    Date: __________', '']
        for index in range(1, count + 1):
            lines += [f'## Question {index}', '', f'Write your answer for question {index}.', '']
            for option in range(options):
                lines.append(f'- [ ] {chr(65 + option)}) Option {option + 1}')
            lines.append('')
            if page_break_every and index % page_break_every == 0 and index < count:
                lines.append('```pagebreak')
                lines.append('')
        if include_answers:
            lines += ['# Answer key', ''] + [f'{i}. Answer {i}.' for i in range(1, count + 1)]
    elif template == 'answer-grid':
        lines += ['| # | Answer | Marks |', '| --- | --- | --- |'] + [f'| {i} |  | /1 |' for i in range(1, count + 1)]
        lines += ['', f'**Total: ____ / {count}**']
    elif template == 'flashcards':
        for index in range(1, count + 1):
            lines += [f'## Card {index}', '', 'Term: ____________________', '', 'Definition: ____________________', '']
            if page_break_every and index % page_break_every == 0:
                lines.append('```pagebreak')
                lines.append('')
        if include_answers:
            lines += ['# Answer key', ''] + [f'Card {i}: answer {i}.' for i in range(1, count + 1)]
    elif template == 'fold-card':
        for index in range(1, count + 1):
            lines += ['| Fold card — front | Fold card — inside |', '| --- | --- |', f'| **{title} {index}** | Notes / answer space |', '| Fold here → | Cut / score guide |', '']
            if page_break_every and index % page_break_every == 0:
                lines += ['```pagebreak', '']
        if include_answers:
            lines += ['# Answer key', ''] + [f'Card {i}: answer {i}.' for i in range(1, count + 1)]
    elif template == 'zine':
        for panel in range(1, 9):
            lines += [f'## Panel {panel}', '', 'Text or drawing space.', '']
            if page_break_every and panel % max(1, page_break_every) == 0 and panel < 8:
                lines.append('```pagebreak')
                lines.append('')
    else:
        for index in range(1, count + 1):
            lines += [f'## Task {index}', '', 'Answer: ____________________________________', '']
            if page_break_every and index % page_break_every == 0 and index < count:
                lines.append('```pagebreak')
                lines.append('')
    text = '\n'.join(lines).rstrip() + '\n'
    if separate_answer_key and include_answers and '# Answer key' in text:
        body, key = text.split('# Answer key', 1)
        text = body.rstrip() + '\n'
        if separate_answer_key is True:
            return text + '\n```pagebreak\n\n# Answer key' + key
    return text


def worksheet_templates():
    return ['quiz', 'answer-grid', 'flashcards', 'fold-card', 'zine']


STORY_STAGES = [
    {'id': 'import', 'name': 'Import', 'panels': ['documents', 'settings', 'github', 'outline']},
    {'id': 'style', 'name': 'Style', 'panels': ['style', 'modules', 'gallery', 'css_workspace']},
    {'id': 'proof', 'name': 'Proof', 'panels': ['proof', 'inspect', 'preflight', 'notes']},
    {'id': 'impose', 'name': 'Impose', 'panels': ['imposition', 'sheet', 'map']},
    {'id': 'print', 'name': 'Print', 'panels': ['print_queue', 'diagnostics', 'settings']},
]


def reorder_stages(order, stages=None):
    stages = list(stages or STORY_STAGES)
    by_id = {item['id']: item for item in stages}
    result = [by_id[item] for item in order if item in by_id]
    result += [item for item in stages if item['id'] not in order]
    return result


__all__ = ['STORY_STAGES', 'clean_html', 'clip_source', 'import_inbox_items', 'inbox_items', 'reorder_stages', 'worksheet_markdown', 'worksheet_templates']
