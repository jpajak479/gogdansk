"""Plik grafu pieszego (SQLite): zapis po budowie i odczyt przy starcie aplikacji (ADR 0008)."""

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from app.services.walk_graph import GraphData

SCHEMA_VERSION = 1
SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE nodes (idx INTEGER PRIMARY KEY, lat REAL NOT NULL, lon REAL NOT NULL);
CREATE TABLE segments (
    idx INTEGER PRIMARY KEY, u INTEGER NOT NULL, v INTEGER NOT NULL, length REAL NOT NULL,
    class INTEGER NOT NULL, factor REAL NOT NULL, inner INTEGER NOT NULL
);
"""


class WalkGraphError(Exception):
    """Plik grafu jest uszkodzony, ma inną wersję albo go nie ma."""


def write_graph(path: Path, data: GraphData, source: str, bbox: tuple[float, float, float, float]) -> None:
    """Zapisuje graf w nowym pliku (istniejący jest zastępowany)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")  # zapis atomowy: błąd w trakcie nie psuje starego pliku
    tmp.unlink(missing_ok=True)
    con = sqlite3.connect(tmp)
    try:
        con.executescript(SCHEMA)
        meta = {
            "schema_version": str(SCHEMA_VERSION),
            "built_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "source": source,
            "bbox": ",".join(f"{value:.5f}" for value in bbox),
        }
        con.executemany("INSERT INTO meta VALUES (?, ?)", meta.items())
        con.executemany(
            "INSERT INTO nodes VALUES (?, ?, ?)",
            ((i, la, lo) for i, (la, lo) in enumerate(zip(data.lat, data.lon, strict=True))),
        )
        con.executemany(
            "INSERT INTO segments VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                (i, *row)
                for i, row in enumerate(
                    zip(
                        data.seg_u,
                        data.seg_v,
                        data.seg_length,
                        data.seg_class,
                        data.seg_factor,
                        data.seg_inner,
                        strict=True,
                    )
                )
            ),
        )
        con.commit()
    except BaseException:
        con.close()
        tmp.unlink(missing_ok=True)
        raise
    con.close()
    tmp.replace(path)


def read_meta(path: Path) -> dict[str, str]:
    """Metadane pliku grafu (wersja, data budowy, źródło, obwiednia)."""
    if not path.is_file():
        raise WalkGraphError(f"Brak pliku grafu pieszego: {path.name} (uruchom `make data-walk`)")
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            meta = dict(con.execute("SELECT key, value FROM meta").fetchall())
        finally:
            con.close()
    except sqlite3.Error as error:
        raise WalkGraphError(f"Nie można odczytać grafu pieszego: {error}") from error
    if meta.get("schema_version") != str(SCHEMA_VERSION):
        raise WalkGraphError("Graf pieszy ma inną wersję schematu (uruchom `make data-walk` ponownie)")
    return meta


def read_graph(path: Path) -> GraphData:
    """Wczytuje cały graf do list równoległych."""
    read_meta(path)
    data = GraphData()
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        for _, lat, lon in con.execute("SELECT idx, lat, lon FROM nodes ORDER BY idx"):
            data.lat.append(lat)
            data.lon.append(lon)
        for _, u, v, length, road_class, factor, inner in con.execute(
            "SELECT idx, u, v, length, class, factor, inner FROM segments ORDER BY idx"
        ):
            data.seg_u.append(u)
            data.seg_v.append(v)
            data.seg_length.append(length)
            data.seg_class.append(road_class)
            data.seg_factor.append(factor)
            data.seg_inner.append(inner)
    except sqlite3.Error as error:
        raise WalkGraphError(f"Nie można odczytać grafu pieszego: {error}") from error
    finally:
        con.close()
    return data
