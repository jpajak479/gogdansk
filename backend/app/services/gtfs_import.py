"""Import statycznego rozkładu GTFS do bazy SQLite używanej przez wyszukiwarkę połączeń.

Wejściem jest archiwum ZIP (czytane strumieniowo, bez rozpakowywania na dysk), wyjściem plik SQLite
z tabelami: `stops`, `routes`, `trips`, `stop_times`, `service_dates`, `footpaths`, `meta`.
Czasy są zapisywane jako sekundy od północy dnia kursu; kursy po północy mają wartości > 86400.
"""

import csv
import io
import math
import re
import sqlite3
import zipfile
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from app.services.geo import haversine_m

REQUIRED_FILES = (
    "stops.txt",
    "routes.txt",
    "trips.txt",
    "stop_times.txt",
    "calendar_dates.txt",
)
FOOTPATH_MAX_M = 300
# Najkrótszy stopień szerokości geograficznej (na równiku) ma ok. 110,57 km; bierzemy zapas.
METERS_PER_DEGREE = 110_000
BATCH_SIZE = 50_000
# Numer słupka doklejony do nazwy przystanku, np. „Wrzeszcz PKP 05”.
_POLE_SUFFIX = re.compile(r"\s+\d{2}$")
_TIME = re.compile(r"^\s*(\d+):([0-5]\d):([0-5]\d)\s*$")

SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE stops (
    stop_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    base_name TEXT NOT NULL,
    lat REAL NOT NULL,
    lon REAL NOT NULL
);
CREATE TABLE routes (
    route_id TEXT PRIMARY KEY,
    short_name TEXT NOT NULL,
    route_type INTEGER NOT NULL
);
CREATE TABLE trips (
    trip_idx INTEGER PRIMARY KEY,
    trip_id TEXT NOT NULL UNIQUE,
    route_id TEXT NOT NULL,
    service_id TEXT NOT NULL,
    headsign TEXT NOT NULL,
    direction_id INTEGER
);
CREATE TABLE stop_times (
    trip_idx INTEGER NOT NULL,
    stop_sequence INTEGER NOT NULL,
    stop_id INTEGER NOT NULL,
    arrival_sec INTEGER NOT NULL,
    departure_sec INTEGER NOT NULL,
    can_board INTEGER NOT NULL,
    can_alight INTEGER NOT NULL,
    PRIMARY KEY (trip_idx, stop_sequence)
) WITHOUT ROWID;
CREATE TABLE service_dates (service_id TEXT NOT NULL, service_date TEXT NOT NULL);
CREATE TABLE footpaths (
    from_stop INTEGER NOT NULL,
    to_stop INTEGER NOT NULL,
    meters INTEGER NOT NULL,
    PRIMARY KEY (from_stop, to_stop)
) WITHOUT ROWID;
"""

INDEXES = """
CREATE INDEX idx_stop_times_stop ON stop_times (stop_id);
CREATE INDEX idx_trips_route ON trips (route_id);
CREATE INDEX idx_service_dates ON service_dates (service_date, service_id);
CREATE INDEX idx_stops_base_name ON stops (base_name);
"""


class GtfsImportError(Exception):
    """Błąd w danych wejściowych GTFS (brak pliku, zły format czasu itp.)."""


@dataclass(frozen=True)
class ImportStats:
    stops: int
    routes: int
    trips: int
    stop_times: int
    footpaths: int
    skipped_stop_times: int
    first_date: str
    last_date: str


def parse_gtfs_time(value: str) -> int:
    """Zamienia `HH:MM:SS` (HH może być ≥ 24, bo kurs trwa po północy) na sekundy od północy."""
    match = _TIME.match(value)
    if match is None:
        raise GtfsImportError(f"Nieprawidłowy czas GTFS: {value!r}")
    hours, minutes, seconds = (int(part) for part in match.groups())
    return hours * 3600 + minutes * 60 + seconds


def base_stop_name(name: str) -> str:
    """Nazwa przystanku bez numeru słupka („Wrzeszcz PKP 05” → „Wrzeszcz PKP”)."""
    return _POLE_SUFFIX.sub("", name.strip())


def parse_trip_id_parts(trip_id: str, route_id: str) -> tuple[str, int, int] | None:
    """Wyciąga (data RRRRMMDD, godzina startu w sekundach, numer kursu) z `trip_id` ZTM Gdańsk.

    Format: `{route_id}{RRRRMMDD}{GGMM}_{numer_kursu}_{route_id}-{serwis}`. Zwraca None, gdy
    `trip_id` nie pasuje do wzorca (kurs działa, ale nie da się go powiązać z danymi live).
    """
    pattern = rf"^{re.escape(route_id)}(\d{{8}})(\d{{2}})(\d{{2}})_(\d+)_"
    match = re.match(pattern, trip_id)
    if match is None:
        return None
    date, hours, minutes, number = match.groups()
    return date, int(hours) * 3600 + int(minutes) * 60, int(number)


def _read_csv(archive: zipfile.ZipFile, name: str) -> Iterator[dict[str, str]]:
    """Wiersze pliku CSV z archiwum jako słowniki (strumieniowo, z obsługą BOM)."""
    with archive.open(name) as raw:
        yield from csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig", newline=""))


def _batches[T](rows: Iterator[T], size: int = BATCH_SIZE) -> Iterator[list[T]]:
    batch: list[T] = []
    for row in rows:
        batch.append(row)
        if len(batch) >= size:
            yield batch
            batch = []
    if batch:
        yield batch


def build_footpaths(
    stops: list[tuple[int, float, float]], max_meters: float = FOOTPATH_MAX_M
) -> list[tuple[int, int, int]]:
    """Pary przystanków oddalonych o najwyżej `max_meters` (w obie strony), z odległością w m.

    Przystanki trafiają do siatki, której komórki mają co najmniej `max_meters` w obu osiach, więc
    wystarczy przeszukać komórkę i jej 8 sąsiadek. Szerokość komórki w stopniach długości rośnie z
    szerokością geograficzną (stopień długości jest krótszy), dlatego liczymy ją osobno od wysokości.
    """
    if not stops:
        return []
    widest_lat = min(max(abs(lat) for _, lat, _ in stops), 85.0)
    lat_cell = max_meters / METERS_PER_DEGREE
    lon_cell = max_meters / (METERS_PER_DEGREE * math.cos(math.radians(widest_lat)))

    def cell_of(lat: float, lon: float) -> tuple[int, int]:
        return math.floor(lat / lat_cell), math.floor(lon / lon_cell)

    grid: dict[tuple[int, int], list[tuple[int, float, float]]] = defaultdict(list)
    for stop in stops:
        grid[cell_of(stop[1], stop[2])].append(stop)

    paths: list[tuple[int, int, int]] = []
    for stop_id, lat, lon in stops:
        gx, gy = cell_of(lat, lon)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for other_id, other_lat, other_lon in grid.get((gx + dx, gy + dy), ()):
                    if other_id == stop_id:
                        continue
                    meters = haversine_m(lat, lon, other_lat, other_lon)
                    if meters <= max_meters:
                        paths.append((stop_id, other_id, round(meters)))
    return paths


def _load_stops(archive: zipfile.ZipFile, db: sqlite3.Connection) -> list[tuple[int, float, float]]:
    rows = []
    coords = []
    for row in _read_csv(archive, "stops.txt"):
        stop_id, lat, lon = int(row["stop_id"]), float(row["stop_lat"]), float(row["stop_lon"])
        name = row["stop_name"].strip()
        rows.append((stop_id, name, base_stop_name(name), lat, lon))
        coords.append((stop_id, lat, lon))
    db.executemany("INSERT INTO stops VALUES (?,?,?,?,?)", rows)
    return coords


def _load_routes(archive: zipfile.ZipFile, db: sqlite3.Connection) -> int:
    rows = [
        (r["route_id"], r["route_short_name"], int(r["route_type"])) for r in _read_csv(archive, "routes.txt")
    ]
    db.executemany("INSERT INTO routes VALUES (?,?,?)", rows)
    return len(rows)


def _load_trips(archive: zipfile.ZipFile, db: sqlite3.Connection) -> dict[str, int]:
    index: dict[str, int] = {}
    rows = []
    for idx, row in enumerate(_read_csv(archive, "trips.txt"), start=1):
        trip_id = row["trip_id"]
        direction = row.get("direction_id", "")
        index[trip_id] = idx
        rows.append(
            (
                idx,
                trip_id,
                row["route_id"],
                row["service_id"],
                row["trip_headsign"],
                int(direction) if direction.isdigit() else None,
            )
        )
    db.executemany("INSERT INTO trips VALUES (?,?,?,?,?,?)", rows)
    return index


def _load_stop_times(
    archive: zipfile.ZipFile, db: sqlite3.Connection, trip_index: dict[str, int]
) -> tuple[int, int]:
    """Wczytuje czasy przejazdu; zwraca (zapisane, pominięte bo kurs nieznany)."""
    saved = skipped = 0

    def rows() -> Iterator[tuple[int, int, int, int, int, int, int]]:
        nonlocal skipped
        for row in _read_csv(archive, "stop_times.txt"):
            idx = trip_index.get(row["trip_id"])
            if idx is None:
                skipped += 1
                continue
            arrival = parse_gtfs_time(row["arrival_time"])
            departure = parse_gtfs_time(row["departure_time"])
            yield (
                idx,
                int(row["stop_sequence"]),
                int(row["stop_id"]),
                arrival,
                departure,
                int(row.get("pickup_type") != "1"),
                int(row.get("drop_off_type") != "1"),
            )

    for batch in _batches(rows()):
        db.executemany("INSERT INTO stop_times VALUES (?,?,?,?,?,?,?)", batch)
        saved += len(batch)
    return saved, skipped


def _load_service_dates(archive: zipfile.ZipFile, db: sqlite3.Connection) -> tuple[str, str]:
    """Dni kursowania (tylko `exception_type=1`, czyli dodane; ZTM nie publikuje `calendar.txt`)."""
    rows = [
        (r["service_id"], r["date"])
        for r in _read_csv(archive, "calendar_dates.txt")
        if r["exception_type"] == "1"
    ]
    if not rows:
        raise GtfsImportError("calendar_dates.txt nie zawiera żadnych aktywnych dni")
    db.executemany("INSERT INTO service_dates VALUES (?,?)", rows)
    dates = sorted(date for _, date in rows)
    return dates[0], dates[-1]


def import_gtfs(zip_path: Path, db_path: Path, source: str = "") -> ImportStats:
    """Buduje bazę rozkładu w `db_path` z archiwum GTFS (zapis atomowy, błąd nie psuje starej)."""
    try:
        archive_file = zipfile.ZipFile(zip_path)
    except zipfile.BadZipFile as error:
        raise GtfsImportError(f"{zip_path} nie jest poprawnym archiwum ZIP") from error
    with archive_file as archive:
        missing = [name for name in REQUIRED_FILES if name not in archive.namelist()]
        if missing:
            raise GtfsImportError(f"Brak plików w archiwum GTFS: {', '.join(missing)}")

        db_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = db_path.with_suffix(db_path.suffix + ".tmp")
        tmp_path.unlink(missing_ok=True)
        db = sqlite3.connect(tmp_path)
        try:
            # Baza jest artefaktem do odtworzenia: rezygnujemy z trwałości dla szybkości budowy.
            db.execute("PRAGMA journal_mode = OFF")
            db.execute("PRAGMA synchronous = OFF")
            db.executescript(SCHEMA)
            coords = _load_stops(archive, db)
            routes = _load_routes(archive, db)
            trip_index = _load_trips(archive, db)
            saved, skipped = _load_stop_times(archive, db, trip_index)
            first, last = _load_service_dates(archive, db)
            footpaths = build_footpaths(coords)
            db.executemany("INSERT INTO footpaths VALUES (?,?,?)", footpaths)
            db.executescript(INDEXES)
            db.executemany(
                "INSERT INTO meta VALUES (?,?)",
                [
                    ("first_date", first),
                    ("last_date", last),
                    ("built_at", datetime.now(UTC).isoformat(timespec="seconds")),
                    ("source", source),
                ],
            )
            db.commit()
        except (KeyError, ValueError) as error:
            db.close()
            tmp_path.unlink(missing_ok=True)
            raise GtfsImportError(f"Uszkodzone lub niepełne dane GTFS: {error!r}") from error
        except BaseException:
            db.close()
            tmp_path.unlink(missing_ok=True)
            raise
        db.close()
    tmp_path.replace(db_path)
    return ImportStats(
        stops=len(coords),
        routes=routes,
        trips=len(trip_index),
        stop_times=saved,
        footpaths=len(footpaths),
        skipped_stop_times=skipped,
        first_date=first,
        last_date=last,
    )
