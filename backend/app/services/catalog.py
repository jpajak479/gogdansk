"""Katalog rozkładu: metadane, wyszukiwanie przystanków, nazwy linii i kierunków, cache dni."""

import math
import sqlite3
import threading
import unicodedata
from collections import OrderedDict
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from app.services.shapes import ShapeStore
from app.services.timetable import Timetable, load_timetable
from app.services.walk import WalkGraph
from app.services.walk_store import WalkGraphError, read_graph
from app.services.walker import StreetWalker, Walker, street_footpaths

_POLISH = str.maketrans({"ł": "l", "Ł": "l"})
TIMETABLE_CACHE_SIZE = 3
TRAM_ROUTE_TYPE = 900
HEADSIGN_CACHE_SIZE = 20_000


class TimetableUnavailableError(Exception):
    """Nie ma bazy rozkładu (nie uruchomiono `make data`) albo jest uszkodzona."""


class OutsideTimetableError(Exception):
    """Data poza zakresem ważności rozkładu."""

    def __init__(self, first_date: str, last_date: str) -> None:
        super().__init__(f"{first_date}-{last_date}")
        self.first_date = first_date
        self.last_date = last_date


@dataclass(frozen=True)
class RouteInfo:
    short_name: str
    kind: str  # "bus" albo "tram"


@dataclass(frozen=True)
class StopGroup:
    """Przystanek w sensie pasażera: wszystkie słupki o tej samej nazwie."""

    name: str
    lat: float
    lon: float
    stop_ids: tuple[int, ...]
    _key: str

    @property
    def stop_count(self) -> int:
        return len(self.stop_ids)


@dataclass(frozen=True)
class TimetableMeta:
    first_date: str
    last_date: str
    built_at: str
    stops: int
    routes: int


def normalize(text: str) -> str:
    """Małe litery bez polskich znaków diakrytycznych, do wyszukiwania."""
    stripped = unicodedata.normalize("NFKD", text.translate(_POLISH).lower())
    return "".join(ch for ch in stripped if not unicodedata.combining(ch)).strip()


class TimetableCatalog:
    def __init__(
        self,
        db_path: Path,
        shapes_path: Path | None = None,
        walk_path: Path | None = None,
        walk_penalty: float = 2.0,
    ) -> None:
        self._db_path = db_path
        self._walk_path = walk_path
        self._walk_penalty = walk_penalty
        self._walker: StreetWalker | None = None
        self._walker_loaded = False
        self._walker_lock = threading.Lock()
        self._footpaths_lock = threading.Lock()
        self._footpaths: dict[int, list[tuple[int, int]]] | None = None
        self._shapes = ShapeStore(shapes_path) if shapes_path else None
        self._lock = threading.Lock()
        self._cache: OrderedDict[str, Timetable] = OrderedDict()
        self._routes: dict[str, RouteInfo] | None = None
        self._groups: list[StopGroup] | None = None
        self._meta: TimetableMeta | None = None
        self._headsigns: dict[str, str] = {}

    def _connect(self) -> sqlite3.Connection:
        if not self._db_path.exists():
            raise TimetableUnavailableError(f"Brak bazy rozkładu: {self._db_path}. Uruchom `make data`.")
        return sqlite3.connect(f"file:{self._db_path}?mode=ro", uri=True)

    def meta(self) -> TimetableMeta:
        with self._lock:
            if self._meta is None:
                with closing(self._connect()) as db:
                    values = dict(db.execute("SELECT key, value FROM meta").fetchall())
                    stops = db.execute("SELECT COUNT(*) FROM stops").fetchone()[0]
                    routes = db.execute("SELECT COUNT(*) FROM routes").fetchone()[0]
                self._meta = TimetableMeta(
                    values["first_date"], values["last_date"], values.get("built_at", ""), stops, routes
                )
            return self._meta

    def walker(self) -> Walker | None:
        """Router po ulicach (graf OSM, leniwie); `None`, gdy brak `walk.sqlite` albo jest uszkodzony."""
        with self._walker_lock:  # osobna blokada: wczytanie grafu (ok. 1 s) nie wstrzymuje reszty katalogu
            if not self._walker_loaded:
                self._walker_loaded = True
                if self._walk_path is not None and self._walk_path.exists():
                    try:
                        self._walker = StreetWalker(
                            WalkGraph(read_graph(self._walk_path), self._walk_penalty)
                        )
                    except (WalkGraphError, sqlite3.Error, ValueError, KeyError, IndexError, OverflowError):
                        self._walker = None
            return self._walker

    def warm_up(self, service_date: str) -> None:
        """Wczytuje graf i przejścia po ulicach z góry, by pierwsze wyszukiwanie nie czekało kilka sekund."""
        if self.walker() is None:
            return
        try:
            self.timetable(service_date)
        except (OutsideTimetableError, TimetableUnavailableError, sqlite3.Error, ValueError):
            return

    def has_street_walker(self) -> bool:
        return self._walk_path is not None and self._walk_path.exists()

    def _with_street_footpaths(self, tt: Timetable) -> Timetable:
        walker = self.walker()
        if not isinstance(walker, StreetWalker):
            return tt
        with self._footpaths_lock:  # liczone raz (ok. 1 s), inne żądania nie czekają na `self._lock`
            if self._footpaths is None:
                points = {stop_id: (stop.lat, stop.lon) for stop_id, stop in tt.stops.items()}
                self._footpaths = street_footpaths(walker, tt.footpaths, points)
            tt.footpaths = self._footpaths
        return tt

    def timetable(self, service_date: str) -> Timetable:
        """Rozkład dla dnia `service_date` (RRRRMMDD); ostatnie dni są trzymane w pamięci."""
        meta = self.meta()
        if not meta.first_date <= service_date <= meta.last_date:
            raise OutsideTimetableError(meta.first_date, meta.last_date)
        with self._lock:
            cached = self._cache.get(service_date)
            if cached is not None:
                self._cache.move_to_end(service_date)
                return cached
        # Wczytanie dnia trwa ok. 0,4 s, więc robimy je poza blokadą: inne żądania (nazwy linii, kierunki,
        # dni już w pamięci) nie czekają. Dwa równoległe żądania o nowy dzień mogą wczytać go podwójnie.
        loaded = self._with_street_footpaths(load_timetable(self._db_path, service_date))
        with self._lock:
            self._cache[service_date] = loaded
            self._cache.move_to_end(service_date)
            while len(self._cache) > TIMETABLE_CACHE_SIZE:
                self._cache.popitem(last=False)
        return loaded

    def _route_table(self) -> dict[str, RouteInfo]:
        with self._lock:
            if self._routes is None:
                with closing(self._connect()) as db:
                    rows = db.execute("SELECT route_id, short_name, route_type FROM routes").fetchall()
                self._routes = {
                    rid: RouteInfo(name, "tram" if kind == TRAM_ROUTE_TYPE else "bus")
                    for rid, name, kind in rows
                }
            return self._routes

    def route_info(self, route_id: str) -> RouteInfo:
        return self._route_table().get(route_id, RouteInfo(route_id, "bus"))

    def vehicle_kind(self, line: str, route_id: str = "") -> Literal["bus", "tram"] | None:
        """Rodzaj pojazdu z rozkładu: najpierw po numerze linii, potem po `route_id`; `None`, gdy nie wiadomo.

        Identyfikatory linii w danych na żywo ZTM nie zawsze zgadzają się z GTFS (np. `routeId` 10171 dla
        linii 171), więc numer linii jest pierwszym kluczem, a wynik niejednoznaczny lub nieznany to `None`.
        """
        routes = self._route_table()
        kinds = {info.kind for info in routes.values() if info.short_name.upper() == line.upper()}
        if len(kinds) == 1:
            return "tram" if kinds.pop() == "tram" else "bus"
        info = routes.get(route_id)
        if not kinds and info is not None:
            return "tram" if info.kind == "tram" else "bus"
        return None

    def ride_path(
        self, trip_id: str, board: tuple[float, float], alight: tuple[float, float]
    ) -> list[tuple[float, float]] | None:
        """Przebieg kursu po ulicach; `None`, gdy brak `shapes.sqlite` (rysujemy proste)."""
        return None if self._shapes is None else self._shapes.ride_path(trip_id, board, alight)

    def close(self) -> None:
        """Zamyka otwarte połączenia pomocnicze katalogu (`shapes.sqlite`)."""
        if self._shapes is not None:
            self._shapes.close()

    def headsign(self, trip_id: str) -> str:
        """Kierunek kursu; wyniki są pamiętane, bo te same kursy wracają przy kolejnych wyszukiwaniach."""
        with self._lock:
            known = self._headsigns.get(trip_id)
        if known is not None:
            return known
        with closing(self._connect()) as db:
            row = db.execute("SELECT headsign FROM trips WHERE trip_id = ?", (trip_id,)).fetchone()
        value = str(row[0]) if row else ""
        with self._lock:
            if len(self._headsigns) >= HEADSIGN_CACHE_SIZE:
                self._headsigns.clear()
            self._headsigns[trip_id] = value
        return value

    def _stop_groups(self) -> list[StopGroup]:
        with self._lock:
            if self._groups is None:
                with closing(self._connect()) as db:
                    rows = db.execute(
                        "SELECT base_name, AVG(lat), AVG(lon), GROUP_CONCAT(stop_id) FROM stops "
                        "GROUP BY base_name ORDER BY base_name"
                    ).fetchall()
                self._groups = [
                    StopGroup(name, lat, lon, tuple(int(i) for i in ids.split(",")), normalize(name))
                    for name, lat, lon, ids in rows
                ]
            return self._groups

    def all_stops(self) -> list[StopGroup]:
        """Wszystkie przystanki (grupy słupków), np. do losowania w kontrolach jakości."""
        return self._stop_groups()

    def search_stops(self, query: str, limit: int = 10) -> list[StopGroup]:
        """Przystanki pasujące do zapytania: najpierw zaczynające się od niego, potem zawierające."""
        needle = normalize(query)
        if not needle:
            return []
        starts: list[StopGroup] = []
        word_starts: list[StopGroup] = []
        contains: list[StopGroup] = []
        for group in self._stop_groups():
            key = group._key
            if key.startswith(needle):
                starts.append(group)
            elif f" {needle}" in key:
                word_starts.append(group)
            elif needle in key:
                contains.append(group)
        ordered = sorted(starts, key=lambda g: len(g.name)) + word_starts + contains
        return ordered[:limit]

    def stops_in_bounds(
        self, south: float, west: float, north: float, east: float, limit: int
    ) -> list[StopGroup]:
        """Przystanki (grupy słupków) leżące w prostokącie widocznym na mapie.

        Gdy jest ich więcej niż `limit`, zostają najbliższe środka widoku (tam patrzy użytkownik),
        a nie pierwsze alfabetycznie. Poniżej limitu kolejność jest alfabetyczna.
        """
        found = [g for g in self._stop_groups() if south <= g.lat <= north and west <= g.lon <= east]
        if len(found) <= limit:
            return found
        mid_lat, mid_lon = (south + north) / 2, (west + east) / 2
        lon_scale = math.cos(math.radians(mid_lat))  # stopień długości jest krótszy niż szerokości
        found.sort(key=lambda g: (g.lat - mid_lat) ** 2 + ((g.lon - mid_lon) * lon_scale) ** 2)
        return found[:limit]
