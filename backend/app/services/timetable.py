"""Rozkład jazdy w pamięci, w postaci wygodnej dla algorytmu RAPTOR.

Kursy o tej samej kolejności przystanków (i zasadach wsiadania/wysiadania) tworzą *wzorzec*
(`Pattern`). Zakładamy, że kursy jednego wzorca się nie wyprzedzają, więc posortowane po odjeździe
z pierwszego przystanku są posortowane po odjeździe z każdego przystanku (to klasyczne założenie RAPTOR).

Czasy to sekundy od północy dnia `service_date`. Kursy z poprzedniego dnia (po północy) mają wartości
ujemne lub małe, a kursy następnego dnia są przesunięte o +86 400, dzięki czemu wyszukiwanie w pobliżu
północy działa bez specjalnych przypadków.
"""

import sqlite3
from collections import defaultdict
from collections.abc import Iterable, Iterator, Sequence
from contextlib import closing
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from itertools import groupby
from pathlib import Path
from zoneinfo import ZoneInfo

from app.services.geo import walk_seconds

DAY_SECONDS = 86_400
WARSAW = ZoneInfo("Europe/Warsaw")


def _parse_service_date(service_date: str) -> datetime:
    try:
        return datetime.strptime(service_date, "%Y%m%d")
    except ValueError as error:
        raise ValueError(f"Nieprawidłowa data rozkładu {service_date!r}, oczekiwano RRRRMMDD") from error


def service_day_start(service_date: str) -> datetime:
    """Początek dnia rozkładu w UTC wg konwencji GTFS: południe czasu lokalnego minus 12 godzin.

    W dni zmiany czasu to nie jest północ ścienna, a właśnie od tego momentu liczone są czasy rozkładu.
    """
    noon = _parse_service_date(service_date).replace(hour=12, tzinfo=WARSAW)
    return noon.astimezone(UTC) - timedelta(hours=12)


@dataclass(frozen=True)
class StopInfo:
    stop_id: int
    name: str
    lat: float
    lon: float


@dataclass(frozen=True)
class TripSpec:
    """Kurs w formie wejściowej (czasy już przesunięte o odpowiedni dzień)."""

    trip_id: str
    route_id: str
    stops: tuple[int, ...]
    arrivals: tuple[int, ...]
    departures: tuple[int, ...]
    can_board: tuple[bool, ...]
    can_alight: tuple[bool, ...]
    service_date: str = ""  # dzień rozkładu, z którego pochodzi kurs (RRRRMMDD)


@dataclass(frozen=True)
class Trip:
    trip_id: str
    arrivals: tuple[int, ...]
    departures: tuple[int, ...]
    service_date: str = ""
    rule_seconds: int = 0  # czas doliczony przez regułę użytkownika (już wliczony w `arrivals`)
    rule_notes: tuple[str, ...] = ()


@dataclass
class Pattern:
    route_id: str
    stops: tuple[int, ...]
    can_board: tuple[bool, ...]
    can_alight: tuple[bool, ...]
    trips: list[Trip] = field(default_factory=list)
    # departures_at[pozycja][numer kursu]: kolumny do wyszukiwania binarnego pierwszego kursu.
    departures_at: list[list[int]] = field(default_factory=list)

    def finalize(self) -> None:
        self.trips.sort(key=lambda trip: trip.departures[0])
        self.departures_at = [[trip.departures[pos] for trip in self.trips] for pos in range(len(self.stops))]


@dataclass
class Timetable:
    patterns: list[Pattern]
    # przystanek -> lista (indeks wzorca, pozycja na wzorcu); przystanek może wystąpić wielokrotnie
    stop_patterns: dict[int, list[tuple[int, int]]]
    # przystanek -> lista (przystanek docelowy, czas dojścia w sekundach)
    footpaths: dict[int, list[tuple[int, int]]]
    stops: dict[int, StopInfo] = field(default_factory=dict)
    service_date: str = ""


def build_timetable(
    trips: Iterable[TripSpec],
    footpaths: dict[int, list[tuple[int, int]]] | None = None,
    stops: dict[int, StopInfo] | None = None,
    service_date: str = "",
) -> Timetable:
    """Grupuje kursy we wzorce i buduje indeksy potrzebne wyszukiwarce."""
    by_key: dict[tuple[str, tuple[int, ...], tuple[bool, ...], tuple[bool, ...]], Pattern] = {}
    for spec in trips:
        key = (spec.route_id, spec.stops, spec.can_board, spec.can_alight)
        pattern = by_key.get(key)
        if pattern is None:
            pattern = Pattern(spec.route_id, spec.stops, spec.can_board, spec.can_alight)
            by_key[key] = pattern
        pattern.trips.append(Trip(spec.trip_id, spec.arrivals, spec.departures, spec.service_date))

    patterns = list(by_key.values())
    stop_patterns: dict[int, list[tuple[int, int]]] = defaultdict(list)
    for index, pattern in enumerate(patterns):
        pattern.finalize()
        for pos, stop in enumerate(pattern.stops):
            stop_patterns[stop].append((index, pos))
    return Timetable(patterns, dict(stop_patterns), footpaths or {}, stops or {}, service_date)


def _shift_date(service_date: str, days: int) -> str:
    return (_parse_service_date(service_date) + timedelta(days=days)).strftime("%Y%m%d")


def _trips_for_date(db: sqlite3.Connection, date: str, offset: int) -> Iterator[TripSpec]:
    rows = db.execute(
        """
        SELECT t.trip_idx, t.trip_id, t.route_id, st.stop_id,
               st.arrival_sec, st.departure_sec, st.can_board, st.can_alight
        FROM trips t JOIN stop_times st ON st.trip_idx = t.trip_idx
        WHERE t.service_id IN (SELECT service_id FROM service_dates WHERE service_date = ?)
        ORDER BY t.trip_idx, st.stop_sequence
        """,
        (date,),
    )
    for _, group in groupby(rows, key=lambda row: row[0]):
        stop_rows: Sequence[tuple[int, str, str, int, int, int, int, int]] = list(group)
        first = stop_rows[0]
        yield TripSpec(
            trip_id=first[1],
            route_id=first[2],
            stops=tuple(r[3] for r in stop_rows),
            arrivals=tuple(r[4] + offset for r in stop_rows),
            departures=tuple(r[5] + offset for r in stop_rows),
            can_board=tuple(bool(r[6]) for r in stop_rows),
            can_alight=tuple(bool(r[7]) for r in stop_rows),
            service_date=date,
        )


def load_timetable(db_path: Path, service_date: str) -> Timetable:
    """Wczytuje z bazy kursy dnia `service_date` oraz dnia poprzedniego i następnego.

    `service_date` ma format `RRRRMMDD`. Dzień poprzedni jest potrzebny dla kursów, które zaczęły się
    przed północą, a dzień następny dla zapytań tuż przed północą.
    """
    base_start = service_day_start(service_date)
    with closing(sqlite3.connect(db_path)) as db:
        specs = [
            spec
            for date in (_shift_date(service_date, -1), service_date, _shift_date(service_date, 1))
            for spec in _trips_for_date(
                db, date, round((service_day_start(date) - base_start).total_seconds())
            )
        ]
        stops = {row[0]: StopInfo(*row) for row in db.execute("SELECT stop_id, name, lat, lon FROM stops")}
        footpaths: dict[int, list[tuple[int, int]]] = defaultdict(list)
        for from_stop, to_stop, meters in db.execute("SELECT from_stop, to_stop, meters FROM footpaths"):
            footpaths[from_stop].append((to_stop, walk_seconds(meters)))
    return build_timetable(specs, dict(footpaths), stops, service_date)
