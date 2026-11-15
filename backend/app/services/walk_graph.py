"""Budowa grafu pieszego z elementów OSM (Overpass `out geom`); czysty moduł bez I/O (ADR 0008)."""

import itertools
import math
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from app.services.walk_profile import INNER_CANDIDATES, STREET_LIKE, classify

INNER_THRESHOLD_M = 30.0  # ścieżka dalej niż tyle od ulicy to ścieżka „wewnątrz kwartału”
CELL_DEG = 0.001  # ok. 70–110 m: komórka siatki do szukania najbliższej ulicy
METERS_PER_DEGREE = 111_320.0
EARTH_DIAMETER_M = 12_742_000.0


@dataclass
class GraphData:
    """Graf w postaci list równoległych (wynik budowy i zawartość pliku grafu)."""

    lat: list[float] = field(default_factory=list)
    lon: list[float] = field(default_factory=list)
    seg_u: list[int] = field(default_factory=list)
    seg_v: list[int] = field(default_factory=list)
    seg_length: list[float] = field(default_factory=list)  # metry
    seg_class: list[int] = field(default_factory=list)  # `RoadClass`
    seg_factor: list[float] = field(default_factory=list)  # mnożnik kosztu klasy (np. schody)
    seg_inner: list[int] = field(default_factory=list)  # 1 = ścieżka wewnątrz kwartału


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    h = (
        math.sin((p2 - p1) / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    )
    return EARTH_DIAMETER_M * math.asin(math.sqrt(h))


def build_graph(
    elements: Iterable[Mapping[str, Any]], inner_threshold_m: float = INNER_THRESHOLD_M
) -> GraphData:
    """Graf z dróg OSM (elementy `way` z polami `nodes`, `geometry`, `tags`); inne elementy są pomijane."""
    data = GraphData()
    index: dict[int, int] = {}
    for element in elements:
        if element.get("type") != "way":
            continue
        kind = classify(element.get("tags") or {})
        if kind is None:
            continue
        points = _way_points(element, index, data)
        for (a, _), (b, _) in itertools.pairwise(points):
            if a == b:
                continue
            length = haversine_m(data.lat[a], data.lon[a], data.lat[b], data.lon[b])
            data.seg_u.append(a)
            data.seg_v.append(b)
            data.seg_length.append(length)
            data.seg_class.append(int(kind[0]))
            data.seg_factor.append(kind[1])
            data.seg_inner.append(0)
    mark_inner_paths(data, inner_threshold_m)
    return data


def _way_points(element: Mapping[str, Any], index: dict[int, int], data: GraphData) -> list[tuple[int, int]]:
    """Węzły drogi jako (numer w grafie, id OSM); węzły bez współrzędnych (poza obszarem) są pomijane."""
    ids = element.get("nodes") or []
    geometry = element.get("geometry") or []
    points: list[tuple[int, int]] = []
    for osm_id, point in zip(ids, geometry, strict=False):
        if not point:
            continue
        node = index.get(osm_id)
        if node is None:
            node = index[osm_id] = len(data.lat)
            data.lat.append(point["lat"])
            data.lon.append(point["lon"])
        points.append((node, osm_id))
    return points


def mark_inner_paths(data: GraphData, threshold_m: float) -> None:
    """Oznacza ścieżki bez opisu leżące dalej niż `threshold_m` od ulicy, chodnika lub przejścia."""
    if not data.lat:
        return
    kx = math.cos(math.radians(sum(data.lat) / len(data.lat))) * METERS_PER_DEGREE
    cells: dict[tuple[int, int], list[int]] = defaultdict(list)
    for i, cls in enumerate(data.seg_class):
        if cls in STREET_LIKE:
            a, b = data.seg_u[i], data.seg_v[i]
            for cy in range(_cell(min(data.lat[a], data.lat[b])), _cell(max(data.lat[a], data.lat[b])) + 1):
                for cx in range(
                    _cell(min(data.lon[a], data.lon[b])), _cell(max(data.lon[a], data.lon[b])) + 1
                ):
                    cells[(cy, cx)].append(i)
    for i, cls in enumerate(data.seg_class):
        if cls not in INNER_CANDIDATES:
            continue
        a, b = data.seg_u[i], data.seg_v[i]
        mid_lat, mid_lon = (data.lat[a] + data.lat[b]) / 2, (data.lon[a] + data.lon[b]) / 2
        cy, cx = _cell(mid_lat), _cell(mid_lon)
        nearest = math.inf
        for ny in (cy - 1, cy, cy + 1):
            for nx in (cx - 1, cx, cx + 1):
                for j in cells.get((ny, nx), ()):
                    nearest = min(nearest, _distance_to_segment(data, j, mid_lat, mid_lon, kx))
        data.seg_inner[i] = int(nearest > threshold_m)


def _cell(degrees: float) -> int:
    return math.floor(degrees / CELL_DEG)


def _distance_to_segment(data: GraphData, seg: int, lat: float, lon: float, kx: float) -> float:
    """Odległość (m) punktu od odcinka w rzutowaniu równoprostokątnym."""
    a, b = data.seg_u[seg], data.seg_v[seg]
    ax, ay = (lon - data.lon[a]) * kx, (lat - data.lat[a]) * METERS_PER_DEGREE
    bx, by = (data.lon[b] - data.lon[a]) * kx, (data.lat[b] - data.lat[a]) * METERS_PER_DEGREE
    length_sq = bx * bx + by * by
    t = 0.0 if length_sq == 0 else max(0.0, min(1.0, (ax * bx + ay * by) / length_sq))
    return math.hypot(ax - t * bx, ay - t * by)
