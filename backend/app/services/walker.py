"""Czas dojścia pieszo: po ulicach (graf OSM) albo szacunek z linii prostej (ADR 0008).

`StreetWalker` nigdy nie rzuca błędu przez brak danych: gdy punkt leży poza grafem, `nearby` zwraca `None`
(wołający wraca do szacunku z linii prostej), a `between` liczy wtedy szacunek z linii prostej sam.
"""

import threading
from collections.abc import Mapping
from typing import Protocol

from app.services.geo import haversine_m, walk_seconds
from app.services.walk import SPEED_MS, Snap, WalkGraph, seconds_for_cost

Point = tuple[float, float]
NEARBY_MAX_S = 15 * 60  # limit marszu do przystanku (decyzja Jana, ADR 0008)
NEARBY_CANDIDATE_M = 1100  # kandydaci w linii prostej; droga po ulicach nie bywa krótsza
MAX_SOURCES = 40  # tyle najbliższych (po czasie) przystanków trafia do RAPTOR
BETWEEN_MAX_M = 3000  # „idź pieszo” A→B po ulicach do ok. 3 km (koszt równoważny, ADR 0008)
BETWEEN_MAX_S = round(BETWEEN_MAX_M / SPEED_MS)
# Para przystanków z tabeli `footpaths` zostaje, gdy koszt równoważny drogi (kara ×2 za ścieżki w kwartale
# i schody ×2) wynosi najwyżej tyle metrów.
FOOTPATH_MAX_COST_M = 500
SNAP_CACHE_MAX = 20_000  # słupki przystanków (ok. 1,6 tys.) mieszczą się z zapasem


class Walker(Protocol):
    def nearby(self, lat: float, lon: float, candidates: Mapping[int, Point]) -> dict[int, int] | None:
        """Czas dojścia do kandydatów (sekundy) albo `None`, gdy punktu nie da się policzyć po ulicach."""

    def between(self, a: Point, b: Point) -> tuple[int, bool]:
        """Czas dojścia A→B oraz czy policzono go po ulicach (`False` = szacunek z linii prostej)."""

    def path(self, a: Point, b: Point) -> list[Point] | None:
        """Punkty drogi po ulicach od A do B (z A i B na końcach) albo `None`, gdy nie ma drogi po sieci."""


def _straight(a: Point, b: Point) -> int:
    return walk_seconds(haversine_m(a[0], a[1], b[0], b[1]))


class StreetWalker:
    def __init__(self, graph: WalkGraph) -> None:
        self._graph = graph
        self._stop_snaps: dict[Point, Snap | None] = {}
        self._snap_lock = threading.Lock()

    def _snap_stop(self, point: Point) -> Snap | None:
        with self._snap_lock:
            if point in self._stop_snaps:
                return self._stop_snaps[point]
        snap = self._graph.snap(*point)
        with self._snap_lock:
            if len(self._stop_snaps) >= SNAP_CACHE_MAX:
                self._stop_snaps.clear()
            self._stop_snaps[point] = snap
        return snap

    def nearby(self, lat: float, lon: float, candidates: Mapping[int, Point]) -> dict[int, int] | None:
        origin = self._graph.snap(lat, lon)
        if origin is None:
            return None
        reached = self._graph.reach(origin, NEARBY_MAX_S * SPEED_MS)
        found: dict[int, int] = {}
        for stop_id, point in candidates.items():
            if haversine_m(lat, lon, *point) > NEARBY_CANDIDATE_M:
                continue
            snap = self._snap_stop(point)
            if snap is None:  # słupek poza siecią ulic: szacunek z linii prostej dla tego przystanku
                seconds = _straight((lat, lon), point)
            else:
                cost = self._graph.cost_to(reached, origin, snap)
                if cost is None:
                    continue
                seconds = seconds_for_cost(cost)
            if seconds <= NEARBY_MAX_S:  # koniec ostatniego odcinka mógł wyjść poza limit Dijkstry
                found[stop_id] = seconds
        nearest = sorted(found.items(), key=lambda item: item[1])[:MAX_SOURCES]
        return dict(nearest)

    def between(self, a: Point, b: Point) -> tuple[int, bool]:
        origin, target = self._graph.snap(*a), self._graph.snap(*b)
        if origin is None or target is None:
            return _straight(a, b), False
        cost = self._graph.cost_to(self._graph.reach(origin, BETWEEN_MAX_M), origin, target)
        if cost is not None and cost <= BETWEEN_MAX_M:
            return seconds_for_cost(cost), True
        # Oba końce są w sieci, ale droga jest dłuższa niż limit: szacunek z linii prostej byłby zaniżony,
        # więc zwracamy czas ponad limitem (wołający odrzuca „idź pieszo” i dojście do punktu „Przez”).
        return max(_straight(a, b), BETWEEN_MAX_S + 1), False

    def path(self, a: Point, b: Point) -> list[Point] | None:
        origin, target = self._graph.snap(*a), self._graph.snap(*b)
        if origin is None or target is None:
            return None
        route = self._graph.route(origin, target, BETWEEN_MAX_M)
        if route is None or route.cost_m > BETWEEN_MAX_M:
            return None
        return [a, *route.points, b]

    def footpaths(
        self,
        footpaths: Mapping[int, list[tuple[int, int]]],
        stops: Mapping[int, Point],
    ) -> dict[int, list[tuple[int, int]]]:
        """Przejścia między przystankami z czasem po ulicach (zamiast linii prostej z narzutem).

        Para bez drogi o koszcie do `FOOTPATH_MAX_COST_M` znika (np. dwa brzegi kanału); przystanek poza
        siecią zostaje z dawnym szacunkiem.
        """
        result: dict[int, list[tuple[int, int]]] = {}
        for stop_id, pairs in footpaths.items():
            point = stops.get(stop_id)
            origin = self._snap_stop(point) if point else None
            if origin is None:
                result[stop_id] = list(pairs)
                continue
            reached = self._graph.reach(origin, FOOTPATH_MAX_COST_M)
            refined: list[tuple[int, int]] = []
            for other, straight_seconds in pairs:
                other_point = stops.get(other)
                target = self._snap_stop(other_point) if other_point else None
                if target is None:
                    refined.append((other, straight_seconds))
                    continue
                cost = self._graph.cost_to(reached, origin, target)
                if cost is not None and cost <= FOOTPATH_MAX_COST_M:
                    refined.append((other, seconds_for_cost(cost)))
            result[stop_id] = refined
        return result


def street_footpaths(
    walker: StreetWalker,
    footpaths: Mapping[int, list[tuple[int, int]]],
    stops: Mapping[int, Point],
) -> dict[int, list[tuple[int, int]]]:
    return walker.footpaths(footpaths, stops)
