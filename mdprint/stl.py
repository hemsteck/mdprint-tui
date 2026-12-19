"""Render ASCII STL triangle meshes as a static SVG figure (offline)."""
from __future__ import annotations

import html
import math
import re

_VERTEX = re.compile(
    r"vertex\s+([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)"
    r"\s+([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)"
    r"\s+([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)", re.IGNORECASE)
_SOLID = re.compile(r"^\s*solid\s+(\S+)", re.IGNORECASE | re.MULTILINE)


class StlError(ValueError):
    """STL source could not be parsed as a triangle mesh."""


def parse_ascii(source: str) -> tuple[str, list[tuple[tuple[float, float, float], ...]]]:
    vertices = [tuple(float(part) for part in match.groups())
                for match in _VERTEX.finditer(source)]
    if len(vertices) < 3 or len(vertices) % 3:
        raise StlError("STL needs triangles (three vertex lines per facet).")
    if not all(math.isfinite(value) for vertex in vertices for value in vertex):
        raise StlError("STL contains a non-finite coordinate.")
    name_match = _SOLID.search(source)
    name = name_match.group(1) if name_match else ""
    triangles = [tuple(vertices[index:index + 3]) for index in range(0, len(vertices), 3)]
    return name, triangles


def build_svg(source: str, *, width: int = 360, height: int = 260, padding: int = 16) -> str:
    """Project an ASCII STL mesh to a shaded SVG wireframe."""
    name, triangles = parse_ascii(source)
    # yaw around Z, then pitch around X, then orthographic projection with Y up
    yaw, pitch = math.radians(35), math.radians(24)
    cy, sy, cp, sp = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch)

    def rotate(point):
        x, y, z = point
        x1, y1 = x * cy - y * sy, x * sy + y * cy
        y2, z2 = y1 * cp - z * sp, y1 * sp + z * cp
        return x1, y2, z2

    rotated = [tuple(rotate(vertex) for vertex in triangle) for triangle in triangles]
    all_points = [point for triangle in rotated for point in triangle]
    min_x, max_x = min(p[0] for p in all_points), max(p[0] for p in all_points)
    min_z, max_z = min(p[2] for p in all_points), max(p[2] for p in all_points)
    span_x, span_z = max(max_x - min_x, 1e-9), max(max_z - min_z, 1e-9)
    scale = min((width - 2 * padding) / span_x, (height - 2 * padding) / span_z)
    ox = padding + ((width - 2 * padding) - span_x * scale) / 2
    oy = padding + ((height - 2 * padding) - span_z * scale) / 2
    light = (0.3, 0.4, 0.86)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" class="mdp-stl" '
             f'viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
             f'role="img" aria-label="STL model">',
             f'<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" '
             'fill="none" stroke="#9aa9ad" stroke-width="0.8"/>']
    # Painter's order: far faces first (smaller rotated z).
    faces = []
    for triangle in rotated:
        depth = sum(point[2] for point in triangle) / 3
        faces.append((depth, triangle))
    for _depth, triangle in sorted(faces, key=lambda item: item[0]):
        points = []
        for x, _y, z in triangle:
            px = ox + (x - min_x) * scale
            py = height - (oy + (z - min_z) * scale)
            points.append(f"{px:.2f},{py:.2f}")
        a, b, c = triangle
        u = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
        v = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
        normal = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2],
                  u[0] * v[1] - u[1] * v[0])
        length = math.sqrt(sum(component * component for component in normal)) or 1.0
        shade = abs(sum(normal[i] * light[i] for i in range(3))) / length
        level = int(188 + shade * 56)
        fill = f"rgb({level - 26},{level},{level - 12})"
        parts.append(f'<polygon points="{" ".join(points)}" fill="{fill}" '
                     'stroke="#176354" stroke-width="0.55" stroke-linejoin="round"/>')
    parts.append("</svg>")
    return "".join(parts)


def caption_for(source: str, default: str = "STL model") -> str:
    match = _SOLID.search(source)
    return html.escape(match.group(1)) if match else html.escape(default)
