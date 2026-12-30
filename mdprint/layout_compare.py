"""Planned-vs-rendered layout comparison for the inspector overlay."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class BoxComparison:
    id: str
    kind: str = ''
    planned: dict = field(default_factory=dict)
    rendered: dict = field(default_factory=dict)
    dx_mm: float = 0.0
    dy_mm: float = 0.0
    dw_mm: float = 0.0
    dh_mm: float = 0.0
    status: str = 'pass'
    message: str = ''

    def as_dict(self):
        return asdict(self)


def _box(value):
    if isinstance(value, dict):
        if all(key in value for key in ('x0', 'y0', 'x1', 'y1')):
            return {key: float(value[key]) for key in ('x0', 'y0', 'x1', 'y1')}
        x, y = float(value.get('x', 0.0)), float(value.get('y', 0.0))
        w, h = float(value.get('w', value.get('width', 0.0))), float(value.get('h', value.get('height', 0.0)))
        return {'x0': x, 'y0': y, 'x1': x + w, 'y1': y + h}
    if isinstance(value, (list, tuple)) and len(value) == 4:
        return {'x0': float(value[0]), 'y0': float(value[1]), 'x1': float(value[2]), 'y1': float(value[3])}
    raise ValueError(f'Unsupported box value: {value!r}')


def compare_layout(planned, rendered, *, tolerance_mm=1.5):
    """Compare planned and rendered boxes by id; classify pass/moved/resized/missing/extra."""
    planned_map = {str(item.get('id')): item for item in planned or [] if isinstance(item, dict) and item.get('id') is not None}
    rendered_map = {str(item.get('id')): item for item in rendered or [] if isinstance(item, dict) and item.get('id') is not None}
    tolerance = max(0.0, float(tolerance_mm))
    results = []
    for box_id in sorted(set(planned_map) | set(rendered_map), key=lambda key: (key not in planned_map, key)):
        plan = planned_map.get(box_id)
        real = rendered_map.get(box_id)
        kind = str((plan or real or {}).get('kind', ''))
        if plan is not None and real is None:
            results.append(BoxComparison(box_id, kind, _box(plan.get('box', plan)), {}, status='missing', message='Planned box was not found in rendered output.'))
            continue
        if plan is None and real is not None:
            results.append(BoxComparison(box_id, kind, {}, _box(real.get('box', real)), status='extra', message='Rendered box has no planned counterpart.'))
            continue
        pbox = _box(plan.get('box', plan))
        rbox = _box(real.get('box', real))
        dx = round(rbox['x0'] - pbox['x0'], 3)
        dy = round(rbox['y0'] - pbox['y0'], 3)
        dw = round((rbox['x1'] - rbox['x0']) - (pbox['x1'] - pbox['x0']), 3)
        dh = round((rbox['y1'] - rbox['y0']) - (pbox['y1'] - pbox['y0']), 3)
        moved = max(abs(dx), abs(dy)) > tolerance
        resized = max(abs(dw), abs(dh)) > tolerance
        status = 'moved' if moved and not resized else 'resized' if resized and not moved else 'both' if moved and resized else 'pass'
        if status == 'pass':
            message = 'Within tolerance.'
        elif status == 'moved':
            message = f'Moved by ({dx:+.2f}, {dy:+.2f}) mm beyond ±{tolerance:g} mm.'
        elif status == 'resized':
            message = f'Resized by ({dw:+.2f}, {dh:+.2f}) mm beyond ±{tolerance:g} mm.'
        else:
            message = f'Moved ({dx:+.2f}, {dy:+.2f}) mm and resized ({dw:+.2f}, {dh:+.2f}) mm.'
        results.append(BoxComparison(box_id, kind, pbox, rbox, dx, dy, dw, dh, status, message))
    return results


def comparison_summary(results):
    counts = {'pass': 0, 'moved': 0, 'resized': 0, 'both': 0, 'missing': 0, 'extra': 0}
    for item in results or []:
        counts[item.status] = counts.get(item.status, 0) + 1
    return {
        'total': len(results or []), 'pass': counts['pass'], 'moved': counts['moved'],
        'resized': counts['resized'], 'both': counts['both'], 'missing': counts['missing'], 'extra': counts['extra'],
        'mismatches': counts['moved'] + counts['resized'] + counts['both'] + counts['missing'] + counts['extra'],
    }


def format_comparison(results):
    lines = []
    for item in results or []:
        if item.status != 'pass':
            lines.append(f'[{item.status.upper()}] {item.id}: {item.message}')
    return '\n'.join(lines)


__all__ = ['BoxComparison', 'compare_layout', 'comparison_summary', 'format_comparison']
