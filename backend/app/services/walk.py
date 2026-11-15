"""Router pieszy po grafie dróg OSM (ADR 0008): przyklejanie punktów do ulic i ograniczony Dijkstra.

Graf jest trzymany w zwartych tablicach `array` (format CSR), a nie w listach krotek: dla całego Gdańska
to dziesiątki MB zamiast setek. Koszt to „metry równoważne”: długość odcinka razy mnożnik klasy (schody)
i kara za ścieżki wewnątrz kwartału; czas dojścia to koszt podzielony przez prędkość 4,5 km/h.
To szacunek, nie nawigacja.
"""

import heapq
import math
from array import array
from bisect import bisect_left
from collections.abc import Mapping
from dataclasses import dataclass
from typing import NamedTuple

from app.services.walk_graph import CELL_DEG, METERS_PER_DEGREE, GraphData

SPEED_MS = 4.5 / 3.6  # 4,5 km/h
SNAP_MAX_M = 80.0  # dalej od ulicy punkt nie jest przyklejany (np. wnętrze budynku, woda)
DEFAULT_INNER_PENALTY = 2.0
CELL_KEY = 100_000  # klucz komórki siatki: wiersz * CELL_KEY + kolumna


class Snap(NamedTuple):
    """Punkt przyklejony do odcinka ulicy: odcinek, położenie wzdłuż niego (0–1) i odległość w metrach."""

    segment: int
    t: float
    distance: float


class RoutePart(NamedTuple):
    road_class: int
    meters: float
    inner: bool


@dataclass(frozen=True)
class WalkRoute:
    cost_m: float  # metry równoważne (kary i schody), razem z dojściem do ulicy
    points: list[tuple[float, float]]  # od punktu na ulicy przy starcie do punktu na ulicy przy celu
    parts: list[RoutePart]  # kolejne odcinki trasy (do statystyk i rysowania)


def seconds_for_cost(cost_m: float) -> int:
    """Czas dojścia (s) dla kosztu w metrach równoważnych."""
    return round(cost_m / SPEED_MS)


class WalkGraph:
    def __init__(self, data: GraphData, inner_penalty: float = DEFAULT_INNER_PENALTY) -> None:
        self._lat = array("d", data.lat)
        self._lon = array("d", data.lon)
        self._u = array("I", data.seg_u)
        self._v = array("I", data.seg_v)
        self._length = array("f", data.seg_length)
        self._class = array("B", data.seg_class)
        self._inner = array("B", data.seg_inner)
        self._cost = array(
            "f",
            (
                length * factor * (inner_penalty if inner else 1.0)
                for length, factor, inner in zip(
                    data.seg_length, data.seg_factor, data.seg_inner, strict=True
                )
            ),
        )
        self._kx = (
            math.cos(math.radians(sum(data.lat) / len(data.lat))) * METERS_PER_DEGREE
            if data.lat
            else METERS_PER_DEGREE
        )
        self._build_adjacency()
        self._build_grid()

    @property
    def node_count(self) -> int:
        return len(self._lat)

    @property
    def segment_count(self) -> int:
        return len(self._u)

    def _build_adjacency(self) -> None:
        """Sąsiedztwo CSR: dla węzła `n` krawędzie to `adj_to[adj_start[n]:adj_start[n + 1]]`."""
        n = len(self._lat)
        counts = [0] * (n + 1)
        for u, v in zip(self._u, self._v, strict=True):
            counts[u + 1] += 1
            counts[v + 1] += 1
        for i in range(n):
            counts[i + 1] += counts[i]
        self._adj_start = array("I", counts)
        fill = counts[:-1]
        self._adj_to = array("I", bytes(4 * 2 * len(self._u)))
        self._adj_seg = array("I", bytes(4 * 2 * len(self._u)))
        for seg, (u, v) in enumerate(zip(self._u, self._v, strict=True)):
            for here, there in ((u, v), (v, u)):
                slot = fill[here]
                fill[here] += 1
                self._adj_to[slot] = there
                self._adj_seg[slot] = seg

    def _cells_of(self, seg: int) -> list[int]:
        a, b = self._u[seg], self._v[seg]
        rows = range(
            math.floor(min(self._lat[a], self._lat[b]) / CELL_DEG),
            math.floor(max(self._lat[a], self._lat[b]) / CELL_DEG) + 1,
        )
        cols = range(
            math.floor(min(self._lon[a], self._lon[b]) / CELL_DEG),
            math.floor(max(self._lon[a], self._lon[b]) / CELL_DEG) + 1,
        )
        return [row * CELL_KEY + col for row in rows for col in cols]

    def _build_grid(self) -> None:
        """Siatka do szukania najbliższego odcinka: posortowane klucze komórek, przesunięcia i odcinki."""
        counts: dict[int, int] = {}
        for seg in range(len(self._u)):
            for key in self._cells_of(seg):
                counts[key] = counts.get(key, 0) + 1
        keys = sorted(counts)
        slot = {key: i for i, key in enumerate(keys)}
        starts = [0] * (len(keys) + 1)
        for i, key in enumerate(keys):
            starts[i + 1] = starts[i] + counts[key]
        fill = starts[:-1]
        self._cell_keys = array("q", keys)
        self._cell_start = array("I", starts)
        self._cell_items = array("I", bytes(4 * starts[-1]))
        for seg in range(len(self._u)):
            for key in self._cells_of(seg):
                i = slot[key]
                self._cell_items[fill[i]] = seg
                fill[i] += 1

    def point_on(self, seg: int, t: float) -> tuple[float, float]:
        a, b = self._u[seg], self._v[seg]
        return (
            self._lat[a] + (self._lat[b] - self._lat[a]) * t,
            self._lon[a] + (self._lon[b] - self._lon[a]) * t,
        )

    def snap(self, lat: float, lon: float, max_m: float = SNAP_MAX_M) -> Snap | None:
        """Najbliższy odcinek ulicy w promieniu `max_m` albo `None`."""
        rows = int(max_m / (METERS_PER_DEGREE * CELL_DEG)) + 1
        cols = int(max_m / (self._kx * CELL_DEG)) + 1
        row0, col0 = math.floor(lat / CELL_DEG), math.floor(lon / CELL_DEG)
        best: Snap | None = None
        seen: set[int] = set()
        for row in range(row0 - rows, row0 + rows + 1):
            for col in range(col0 - cols, col0 + cols + 1):
                key = row * CELL_KEY + col
                slot = bisect_left(self._cell_keys, key)
                if slot == len(self._cell_keys) or self._cell_keys[slot] != key:
                    continue
                for pos in range(self._cell_start[slot], self._cell_start[slot + 1]):
                    seg = self._cell_items[pos]
                    if seg in seen:
                        continue
                    seen.add(seg)
                    candidate = self._project(seg, lat, lon)
                    if best is None or candidate.distance < best.distance:
                        best = candidate
        return best if best is not None and best.distance <= max_m else None

    def _project(self, seg: int, lat: float, lon: float) -> Snap:
        a, b = self._u[seg], self._v[seg]
        ax, ay = (lon - self._lon[a]) * self._kx, (lat - self._lat[a]) * METERS_PER_DEGREE
        bx, by = (self._lon[b] - self._lon[a]) * self._kx, (self._lat[b] - self._lat[a]) * METERS_PER_DEGREE
        length_sq = bx * bx + by * by
        t = 0.0 if length_sq == 0 else max(0.0, min(1.0, (ax * bx + ay * by) / length_sq))
        return Snap(seg, t, math.hypot(ax - t * bx, ay - t * by))

    def _start_entries(self, snap: Snap) -> list[tuple[float, int]]:
        """Koszty dojścia z punktu na ulicy do obu końców jego odcinka."""
        cost = self._cost[snap.segment]
        return [
            (snap.distance + snap.t * cost, self._u[snap.segment]),
            (snap.distance + (1 - snap.t) * cost, self._v[snap.segment]),
        ]

    def reach(self, snap: Snap, limit_m: float) -> dict[int, float]:
        """Koszt dojścia (m równoważne) do węzłów w zasięgu `limit_m` od przyklejonego punktu."""
        heap = self._start_entries(snap)
        heapq.heapify(heap)
        best: dict[int, float] = {}
        while heap:
            cost, node = heapq.heappop(heap)
            if node in best or cost > limit_m:
                continue
            best[node] = cost
            for slot in range(self._adj_start[node], self._adj_start[node + 1]):
                other = self._adj_to[slot]
                if other not in best:
                    heapq.heappush(heap, (cost + self._cost[self._adj_seg[slot]], other))
        return best

    def cost_to(self, reached: Mapping[int, float], origin: Snap, target: Snap) -> float | None:
        """Koszt dojścia do przyklejonego celu na podstawie wyniku `reach` z tego samego początku."""
        cost = self._cost[target.segment]
        options: list[float] = []
        u, v = self._u[target.segment], self._v[target.segment]
        if u in reached:
            options.append(reached[u] + target.distance + target.t * cost)
        if v in reached:
            options.append(reached[v] + target.distance + (1 - target.t) * cost)
        if origin.segment == target.segment:  # ten sam odcinek: idziemy po nim bezpośrednio
            options.append(origin.distance + target.distance + abs(origin.t - target.t) * cost)
        return min(options) if options else None

    def route(self, origin: Snap, target: Snap, limit_m: float) -> WalkRoute | None:
        """Najtańsza droga między przyklejonymi punktami z geometrią; `None`, gdy cel poza zasięgiem."""
        done = self._search(origin, limit_m)
        t_cost = self._cost[target.segment]
        t_u, t_v = self._u[target.segment], self._v[target.segment]
        ends: list[tuple[float, int]] = []
        if t_u in done:
            ends.append((done[t_u][0] + target.distance + target.t * t_cost, t_u))
        if t_v in done:
            ends.append((done[t_v][0] + target.distance + (1 - target.t) * t_cost, t_v))
        direct = None
        if origin.segment == target.segment:
            direct = origin.distance + target.distance + abs(origin.t - target.t) * t_cost
        if direct is not None and (not ends or direct <= min(ends)[0]):
            seg = origin.segment
            parts = [self._part(seg, abs(origin.t - target.t) * self._length[seg])]
            return WalkRoute(direct, [self.point_on(seg, origin.t), self.point_on(seg, target.t)], parts)
        if not ends:
            return None
        cost, end = min(ends)
        chain: list[tuple[int, int]] = []  # (węzeł, odcinek, którym do niego doszliśmy)
        node = end
        while node != -1:
            _, previous, via = done[node]
            chain.append((node, via))
            node = previous
        chain.reverse()
        first_node = chain[0][0]
        o_seg = origin.segment
        o_meters = (origin.t if first_node == self._u[o_seg] else 1 - origin.t) * self._length[o_seg]
        points = [self.point_on(o_seg, origin.t)]
        parts = [self._part(o_seg, o_meters)]
        for node, via in chain:
            points.append((self._lat[node], self._lon[node]))
            if node != first_node:
                parts.append(self._part(via, self._length[via]))
        t_seg = target.segment
        t_meters = (target.t if end == t_u else 1 - target.t) * self._length[t_seg]
        points.append(self.point_on(t_seg, target.t))
        parts.append(self._part(t_seg, t_meters))
        return WalkRoute(cost, points, parts)

    def _part(self, seg: int, meters: float) -> RoutePart:
        return RoutePart(self._class[seg], meters, bool(self._inner[seg]))

    def _search(self, origin: Snap, limit_m: float) -> dict[int, tuple[float, int, int]]:
        """Dijkstra z zapamiętaniem poprzednika: węzeł -> (koszt, poprzedni węzeł albo -1, odcinek)."""
        start = self._start_entries(origin)
        heap = [
            (start[0][0], start[0][1], -1, origin.segment),
            (start[1][0], start[1][1], -1, origin.segment),
        ]
        heapq.heapify(heap)
        done: dict[int, tuple[float, int, int]] = {}
        while heap:
            cost, node, previous, via = heapq.heappop(heap)
            if node in done or cost > limit_m:
                continue
            done[node] = (cost, previous, via)
            for slot in range(self._adj_start[node], self._adj_start[node + 1]):
                other = self._adj_to[slot]
                if other not in done:
                    seg = self._adj_seg[slot]
                    heapq.heappush(heap, (cost + self._cost[seg], other, node, seg))
        return done
