"""Przebieg tras pojazdów po ulicach (`shapes.txt` z GTFS), ADR 0009.

Osobny plik `shapes.sqlite` (`make data-shapes`, z już pobranej paczki GTFS), żeby rdzeń rozkładu nie zależał
od danych graficznych: gdy go brak, trasa jest rysowana liniami prostymi między przystankami.
"""

import csv
import io
import math
import sqlite3
import threading
import zipfile
from array import array
from contextlib import closing
from pathlib import Path

from app.services.geo import EARTH_RADIUS_M, haversine_m

Point = tuple[float, float]
SCHEMA = """
CREATE TABLE shapes (shape_id TEXT PRIMARY KEY, pts BLOB NOT NULL);
CREATE TABLE trip_shape (trip_id TEXT PRIMARY KEY, shape_id TEXT NOT NULL) WITHOUT ROWID;
"""
MAX_SNAP_M = 150.0  # przystanek dalej od przebiegu nie jest do niego przyklejany (dane niespójne)


class ShapesError(Exception):
    """Paczka GTFS bez kształtów tras albo uszkodzona."""


def _rows(archive: zipfile.ZipFile, name: str) -> list[dict[str, str]]:
    try:
        with archive.open(name) as raw:
            return list(csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig", newline="")))
    except KeyError as error:
        raise ShapesError(f"Brak pliku {name} w paczce GTFS") from error


def build_shapes(zip_path: Path, db_path: Path) -> tuple[int, int]:
    """Zapisuje kształty i powiązanie kursów z kształtami; zwraca (liczba kształtów, liczba kursów)."""
    try:
        with zipfile.ZipFile(zip_path) as archive:
            points: dict[str, list[tuple[int, float, float]]] = {}
            for row in _rows(archive, "shapes.txt"):
                points.setdefault(row["shape_id"], []).append(
                    (int(row["shape_pt_sequence"]), float(row["shape_pt_lat"]), float(row["shape_pt_lon"]))
                )
            trips = [
                (row["trip_id"], row["shape_id"])
                for row in _rows(archive, "trips.txt")
                if row.get("shape_id") and row["shape_id"] in points
            ]
    except (zipfile.BadZipFile, ValueError, KeyError, csv.Error) as error:
        raise ShapesError(f"Uszkodzona paczka GTFS ({type(error).__name__}: {error})") from error
    if not points:
        raise ShapesError("Paczka GTFS nie zawiera kształtów tras")
    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = db_path.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    with closing(sqlite3.connect(tmp)) as db:
        db.executescript(SCHEMA)
        for shape_id, pts in points.items():
            flat = array("d")
            for _, lat, lon in sorted(pts):
                flat.extend((lat, lon))
            db.execute("INSERT INTO shapes VALUES (?, ?)", (shape_id, flat.tobytes()))
        db.executemany("INSERT INTO trip_shape VALUES (?, ?)", trips)
        db.commit()
    tmp.replace(db_path)
    return len(points), len(trips)


def _reversed_at_vertex(shape: list[Point], index: int, board: Point, alight: Point) -> bool:
    """Czy przy tym samym najbliższym wierzchołku wysiadanie leży wyraźnie przed wsiadaniem."""
    before = shape[max(0, index - 1)]
    after = shape[min(len(shape) - 1, index + 1)]
    lat_scale = math.radians(1) * EARTH_RADIUS_M
    lon_scale = lat_scale * math.cos(math.radians(shape[index][0]))
    tx = (after[1] - before[1]) * lon_scale
    ty = (after[0] - before[0]) * lat_scale
    tangent_len = math.hypot(tx, ty)
    if tangent_len == 0:
        return False
    dx = (alight[1] - board[1]) * lon_scale
    dy = (alight[0] - board[0]) * lat_scale
    return (dx * tx + dy * ty) / tangent_len < -5.0


def clip_shape(shape: list[Point], board: Point, alight: Point) -> list[Point] | None:
    """Fragment przebiegu między przystankami wsiadania i wysiadania (przystanki dokładnie na końcach).

    Zwraca `None`, gdy przystanek leży dalej niż `MAX_SNAP_M` od przebiegu albo kształt ma mniej niż 2 punkty.
    """
    if len(shape) < 2:
        return None
    d_board = [haversine_m(*board, *point) for point in shape]
    d_alight = [haversine_m(*alight, *point) for point in shape]
    # Najlepsza para w kolejności przejazdu (wsiadanie nie później niż wysiadanie): dla każdego `first`
    # najlepszy `last >= first` bierzemy z minimów sufiksowych, więc pętle i nawroty nie mylą przystanków.
    best_last = [len(shape) - 1] * len(shape)
    for i in range(len(shape) - 2, -1, -1):
        best_last[i] = i if d_alight[i] <= d_alight[best_last[i + 1]] else best_last[i + 1]
    pair = min(
        ((i, best_last[i]) for i in range(len(shape))),
        key=lambda p: (round(d_board[p[0]] + d_alight[p[1]]), p[1] - p[0]),
    )
    first, last = pair
    if d_board[first] > MAX_SNAP_M or d_alight[last] > MAX_SNAP_M:
        return None
    if first == last and _reversed_at_vertex(shape, first, board, alight):
        return None
    return [board, *shape[first : last + 1], alight]


class ShapeStore:
    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._lock = threading.Lock()
        self._con: sqlite3.Connection | None = None

    def available(self) -> bool:
        return self._db_path.exists()

    def _close_locked(self) -> None:
        if self._con is not None:
            self._con.close()
            self._con = None

    def close(self) -> None:
        """Zamyka współdzielone połączenie z `shapes.sqlite`."""
        with self._lock:
            self._close_locked()

    def _query(self, trip_id: str) -> bytes | None:
        with self._lock:
            if not self.available():
                return None
            try:
                if self._con is None:
                    self._con = sqlite3.connect(
                        f"file:{self._db_path}?mode=ro", uri=True, check_same_thread=False
                    )
                row = self._con.execute(
                    "SELECT s.pts FROM trip_shape t JOIN shapes s USING (shape_id) WHERE t.trip_id = ?",
                    (trip_id,),
                ).fetchone()
            except sqlite3.Error:
                self._close_locked()
                return None
        return None if row is None else bytes(row[0])

    def shape_for_trip(self, trip_id: str) -> list[Point] | None:
        blob = self._query(trip_id)
        if blob is None or len(blob) % (2 * array("d").itemsize) != 0:
            return None  # brak kształtu albo uszkodzony wpis
        flat = array("d")
        flat.frombytes(blob)
        return [(flat[i], flat[i + 1]) for i in range(0, len(flat), 2)]

    def ride_path(self, trip_id: str, board: Point, alight: Point) -> list[Point] | None:
        shape = self.shape_for_trip(trip_id)
        return None if shape is None else clip_shape(shape, board, alight)
