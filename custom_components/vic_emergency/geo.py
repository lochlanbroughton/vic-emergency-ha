"""Distance to a shape on the map, and whether a place is inside it.

Positions are (longitude, latitude), as in GeoJSON.
"""

from dataclasses import dataclass, field
from itertools import pairwise
from math import cos, hypot, inf, isfinite, radians
from typing import Any

type Position = tuple[float, float]

KM_PER_DEGREE = 111.195


@dataclass
class Shapes:
    """Any GeoJSON geometry, flattened."""

    points: list[Position] = field(default_factory=list)
    lines: list[list[Position]] = field(default_factory=list)
    # Each polygon is a list of rings: the outer one, then any holes.
    polygons: list[list[list[Position]]] = field(default_factory=list)


@dataclass(frozen=True)
class Where:
    """Where a place is, compared with some shapes."""

    km: float
    inside: bool


def _position(value: Any) -> Position:
    if not isinstance(value, list) or len(value) < 2:
        raise ValueError("not a position")
    longitude, latitude = value[0], value[1]
    for number, limit in ((longitude, 180), (latitude, 90)):
        if (
            isinstance(number, bool)
            or not isinstance(number, (int, float))
            or not isfinite(number)
            or abs(number) > limit
        ):
            raise ValueError("not a position")
    return (float(longitude), float(latitude))


def _some(value: Any) -> list[Any]:
    if not isinstance(value, list) or not value:
        raise ValueError("empty or not a list")
    return value


def _positions(value: Any) -> list[Position]:
    return [_position(p) for p in _some(value)]


def _add(shapes: Shapes, geometry: Any) -> None:
    if not isinstance(geometry, dict):
        raise ValueError("not a geometry")
    kind = geometry.get("type")
    if kind == "GeometryCollection":
        for part in _some(geometry.get("geometries")):
            _add(shapes, part)
        return
    coordinates = geometry.get("coordinates")
    if kind == "Point":
        shapes.points.append(_position(coordinates))
    elif kind == "MultiPoint":
        shapes.points += _positions(coordinates)
    elif kind == "LineString":
        shapes.lines.append(_positions(coordinates))
    elif kind == "MultiLineString":
        shapes.lines += [_positions(line) for line in _some(coordinates)]
    elif kind == "Polygon":
        shapes.polygons.append([_positions(ring) for ring in _some(coordinates)])
    elif kind == "MultiPolygon":
        shapes.polygons += [
            [_positions(ring) for ring in _some(polygon)]
            for polygon in _some(coordinates)
        ]
    else:
        raise ValueError("unknown geometry")


def read_geometry(geometry: Any) -> Shapes | None:
    """Read a geometry. None if any part of it can't be read.

    A partly read warning area could put someone outside a warning that covers them.
    """
    shapes = Shapes()
    try:
        _add(shapes, geometry)
    except ValueError, RecursionError:
        return None
    return shapes


def _origin_to_segment(a: Position, b: Position) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = dx * dx + dy * dy
    t = 0.0 if length == 0 else max(0.0, min(1.0, -(a[0] * dx + a[1] * dy) / length))
    return hypot(a[0] + t * dx, a[1] + t * dy)


def _origin_inside(ring: list[Position]) -> bool:
    inside = False
    previous = ring[-1]
    for point in ring:
        if (point[1] > 0) != (previous[1] > 0):
            crossing = point[0] - point[1] * (previous[0] - point[0]) / (
                previous[1] - point[1]
            )
            if crossing > 0:
                inside = not inside
        previous = point
    return inside


def locate(shapes: Shapes, latitude: float, longitude: float) -> Where:
    """The shortest distance from a place to the shapes, and whether it's inside one."""
    # A flat map centred on the place: well under 1% out at these distances.
    km_per_degree_east = KM_PER_DEGREE * cos(radians(latitude))

    def flat(p: Position) -> Position:
        return (
            (p[0] - longitude) * km_per_degree_east,
            (p[1] - latitude) * KM_PER_DEGREE,
        )

    def along(line: list[Position]) -> float:
        if len(line) == 1:
            return hypot(*line[0])
        return min(_origin_to_segment(a, b) for a, b in pairwise(line))

    km = inf
    for point in shapes.points:
        km = min(km, hypot(*flat(point)))
    for line in shapes.lines:
        km = min(km, along([flat(p) for p in line]))
    for polygon in shapes.polygons:
        rings = [[flat(p) for p in ring] for ring in polygon]
        if _origin_inside(rings[0]) and not any(map(_origin_inside, rings[1:])):
            return Where(0.0, True)
        km = min(km, *map(along, rings))
    return Where(km, False)
