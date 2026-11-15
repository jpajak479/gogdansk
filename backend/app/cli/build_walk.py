"""Budowa grafu pieszego z OSM: `python -m app.cli.build_walk` (lub `make data-walk`), ADR 0008."""

import argparse
import hashlib
import json
import sqlite3
import sys
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

from app.clients.overpass import BBox, OverpassError, fetch_ways, split_bbox
from app.config import DATA_DIR, DEFAULT_TIMETABLE_DB, DEFAULT_WALK_DB
from app.services.walk_graph import build_graph
from app.services.walk_store import write_graph

DEFAULT_CACHE_DIR = DATA_DIR / "osm"
# Margines wokół przystanków: 15 minut marszu to ok. 1,1 km (0,010° szerokości, 0,017° długości).
MARGIN_LAT = 0.012
MARGIN_LON = 0.020
Fetch = Callable[[BBox], list[dict[str, Any]]]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Buduje graf pieszy z danych OpenStreetMap (Overpass API).")
    parser.add_argument("--db", type=Path, default=DEFAULT_WALK_DB, help="wynikowy plik grafu (SQLite)")
    parser.add_argument(
        "--timetable-db", type=Path, default=DEFAULT_TIMETABLE_DB, help="baza rozkładu (obszar z przystanków)"
    )
    parser.add_argument(
        "--cache-dir", type=Path, default=DEFAULT_CACHE_DIR, help="katalog surowych danych z Overpass"
    )
    parser.add_argument("--bbox", help="obszar ręcznie: południe,zachód,północ,wschód (zamiast przystanków)")
    parser.add_argument("--tiles", default="3x3", help="podział obszaru na kafelki KOLUMNYxWIERSZE")
    parser.add_argument("--refresh", action="store_true", help="pobierz dane ponownie (bez cache)")
    return parser


def stops_bbox(timetable_db: Path) -> BBox:
    """Obwiednia przystanków z marginesem na 15 minut marszu."""
    if not timetable_db.is_file():
        raise ValueError(f"Brak bazy rozkładu {timetable_db.name}: uruchom `make data` albo podaj --bbox")
    con = sqlite3.connect(f"file:{timetable_db}?mode=ro", uri=True)
    try:
        row = con.execute("SELECT MIN(lat), MIN(lon), MAX(lat), MAX(lon) FROM stops").fetchone()
    finally:
        con.close()
    if row[0] is None:
        raise ValueError("Baza rozkładu nie ma przystanków")
    south, west, north, east = row
    return south - MARGIN_LAT, west - MARGIN_LON, north + MARGIN_LAT, east + MARGIN_LON


def parse_bbox(text: str) -> BBox:
    try:
        south, west, north, east = (float(part) for part in text.split(","))
    except ValueError as error:
        raise ValueError("--bbox: podaj cztery liczby: południe,zachód,północ,wschód") from error
    if south >= north or west >= east:
        raise ValueError("--bbox: południe musi być mniejsze od północy, a zachód od wschodu")
    return south, west, north, east


def parse_tiles(text: str) -> tuple[int, int]:
    try:
        columns, rows = (int(part) for part in text.lower().split("x"))
    except ValueError as error:
        raise ValueError("--tiles: podaj KOLUMNYxWIERSZE, np. 3x3") from error
    if columns < 1 or rows < 1:
        raise ValueError("--tiles: liczby muszą być dodatnie")
    return columns, rows


def tile_ways(tile: BBox, cache_dir: Path, refresh: bool, fetch: Fetch) -> list[dict[str, Any]]:
    """Drogi kafelka: z zapisanego pliku albo z Overpass (i zapisane na później)."""
    key = hashlib.sha1(",".join(f"{v:.5f}" for v in tile).encode()).hexdigest()[:12]
    path = cache_dir / f"tile_{key}.json"
    if path.is_file() and not refresh:
        return json.loads(path.read_text(encoding="utf-8"))  # type: ignore[no-any-return]
    ways = fetch(tile)
    cache_dir.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")  # zapis atomowy: przerwane pobieranie nie zostawia ułamka pliku w cache
    tmp.write_text(json.dumps(ways), encoding="utf-8")
    tmp.replace(path)
    return ways


def main(argv: list[str] | None = None, fetch: Fetch = fetch_ways) -> int:
    args = build_parser().parse_args(argv)
    try:
        bbox = parse_bbox(args.bbox) if args.bbox else stops_bbox(args.timetable_db)
        columns, rows = parse_tiles(args.tiles)
        tiles = split_bbox(bbox, columns, rows)
        started = time.time()
        seen: set[int] = set()

        def ways() -> Iterator[dict[str, Any]]:
            for number, tile in enumerate(tiles, 1):
                print(f"Kafelek {number}/{len(tiles)} ...", flush=True)
                for way in tile_ways(tile, args.cache_dir, args.refresh, fetch):
                    way_id = way.get("id")
                    if way_id is None or way_id not in seen:  # droga na styku kafelków występuje w obu
                        if way_id is not None:
                            seen.add(way_id)
                        yield way

        print(f"Obszar {', '.join(f'{v:.4f}' for v in bbox)}; pobieranie i budowa grafu ...", flush=True)
        data = build_graph(ways())
        if not data.seg_u:
            raise ValueError("Nie znaleziono dróg pieszych w tym obszarze")
        write_graph(args.db, data, source="OpenStreetMap (Overpass API)", bbox=bbox)
    except (OverpassError, ValueError, OSError, sqlite3.Error) as error:
        print(f"Błąd: {error}", file=sys.stderr)
        return 1
    inner = sum(data.seg_inner)
    print(
        f"Gotowe w {time.time() - started:.0f} s: {len(data.lat)} węzłów, {len(data.seg_u)} odcinków "
        f"({inner} ścieżek wewnątrz kwartału), plik {args.db.stat().st_size / 1e6:.1f} MB. "
        "Dane © współtwórcy OpenStreetMap (ODbL)."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
