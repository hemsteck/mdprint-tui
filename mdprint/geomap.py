"""Render simple GeoJSON geometry as a static SVG figure (offline, no dependencies)."""
from __future__ import annotations

import html
import json


class MapError(ValueError):
    """GeoJSON could not be drawn as a static map."""


def _collect(obj, points, lines, polygons):
    if not isinstance(obj, dict):
        raise MapError("GeoJSON must be an object.")
    kind = str(obj.get("type") or "")
    if kind == "FeatureCollection":
        for feature in obj.get("features") or []:
            _collect(feature, points, lines, polygons)
        return
    if kind == "Feature":
        _collect(obj.get("geometry") or {}, points, lines, polygons)
        return
    if kind == "GeometryCollection":
        for geometry in obj.get("geometries") or []:
            _collect(geometry, points, lines, polygons)
        return
    coords = obj.get("coordinates")
    if kind == "Point" and coords:
        points.append((float(coords[0]), float(coords[1])))
    elif kind == "MultiPoint":
        points.extend((float(pair[0]), float(pair[1])) for pair in coords or [] if len(pair) >= 2)
    elif kind == "LineString":
        segments = [coords or []]
        for segment in segments:
            if len(segment) >= 2:
                lines.append([(float(pair[0]), float(pair[1])) for pair in segment])
    elif kind == "MultiLineString":
        for line in coords or []:
            if len(line) >= 2:
                lines.append([(float(pair[0]), float(pair[1])) for pair in line])
    elif kind == "Polygon":
        for ring in coords or []:
            if len(ring) >= 3:
                polygons.append([(float(pair[0]), float(pair[1])) for pair in ring])
    elif kind == "MultiPolygon":
        for polygon in coords or []:
            for ring in polygon or []:
                if len(ring) >= 3:
                    polygons.append([(float(pair[0]), float(pair[1])) for pair in ring])
    elif kind in {"Topology", "TopologyCollection"}:
        raise MapError("TopoJSON is not supported by the static map renderer.")
    elif kind:
        raise MapError(f"Unsupported GeoJSON type: {kind}")


def build_svg(source: str, *, width: int = 360, height: int = 220, padding: int = 14) -> str:
    """Return an SVG string for a GeoJSON Feature/FeatureCollection/Geometry."""
    try:
        data = json.loads(source)
    except json.JSONDecodeError as error:
        raise MapError(f"GeoJSON is not valid JSON: {error.msg}") from error
    points: list[tuple[float, float]] = []
    lines: list[list[tuple[float, float]]] = []
    polygons: list[list[tuple[float, float]]] = []
    _collect(data, points, lines, polygons)
    all_points = points + [pair for line in lines for pair in line] + [
        pair for ring in polygons for pair in ring]
    if not all_points:
        raise MapError("GeoJSON contains no point, line or polygon coordinates.")
    xs = [pair[0] for pair in all_points]
    ys = [pair[1] for pair in all_points]
    min_x, max_x, min_y, max_y = min(xs), max(xs), min(ys), max(ys)
    span_x = max(max_x - min_x, 1e-9)
    span_y = max(max_y - min_y, 1e-9)
    scale = min((width - 2 * padding) / span_x, (height - 2 * padding) / span_y)
    ox = padding + ((width - 2 * padding) - span_x * scale) / 2
    oy = padding + ((height - 2 * padding) - span_y * scale) / 2

    def project(pair):
        return ox + (pair[0] - min_x) * scale, height - (oy + (pair[1] - min_y) * scale)

    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" class="mdp-geomap" '
             f'viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
             f'role="img" aria-label="GeoJSON map">',
             f'<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" '
             'fill="none" stroke="#9aa9ad" stroke-width="0.8"/>']
    for ring in polygons:
        path = " ".join(f"{x:.2f},{y:.2f}" for x, y in map(project, ring))
        parts.append(f'<polygon points="{path}" fill="#d8e8e4" fill-opacity="0.75" '
                     'stroke="#176354" stroke-width="1"/>')
    for line in lines:
        path = " ".join(f"{x:.2f},{y:.2f}" for x, y in map(project, line))
        parts.append(f'<polyline points="{path}" fill="none" stroke="#176354" '
                     'stroke-width="1.4" stroke-linejoin="round" stroke-linecap="round"/>')
    for point in points:
        x, y = project(point)
        parts.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="3" fill="#176354"/>')
    parts.append("</svg>")
    return "".join(parts)


def caption_for(source: str, default: str = "GeoJSON map") -> str:
    """Best-effort feature name or default caption."""
    try:
        data = json.loads(source)
    except json.JSONDecodeError:
        return html.escape(default)
    if isinstance(data, dict):
        name = data.get("name") or ""
        if not name and data.get("type") == "Feature" and isinstance(data.get("properties"), dict):
            name = data["properties"].get("name") or data["properties"].get("title") or ""
        if name:
            return html.escape(str(name))
    return html.escape(default)
