"""Budowa bazy rozkładu: `python -m app.cli.build_timetable` (lub `make data`)."""

import argparse
import sys
from pathlib import Path

from app.clients.gtfs_source import GtfsDownloadError, download_gtfs
from app.config import DATA_DIR, DEFAULT_TIMETABLE_DB
from app.services.gtfs_import import GtfsImportError, import_gtfs

DEFAULT_DB = DEFAULT_TIMETABLE_DB
DEFAULT_ZIP = DATA_DIR / "gtfs.zip"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Buduje bazę rozkładu z paczki GTFS ZTM Gdańsk.")
    parser.add_argument("--zip", type=Path, default=DEFAULT_ZIP, help="plik GTFS (lokalny)")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="wynikowa baza SQLite")
    parser.add_argument("--download", action="store_true", help="pobierz świeżą paczkę GTFS do pliku --zip")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    source = str(args.zip)
    try:
        if args.download or not args.zip.exists():
            print("Pobieranie paczki GTFS...", flush=True)
            source = download_gtfs(args.zip)
        print(f"Import {args.zip} -> {args.db} ...", flush=True)
        stats = import_gtfs(args.zip, args.db, source=source)
    except (GtfsDownloadError, GtfsImportError, OSError) as error:
        print(f"Błąd: {error}", file=sys.stderr)
        return 1
    print(
        f"Gotowe: {stats.stops} przystanków, {stats.routes} linii, {stats.trips} kursów, "
        f"{stats.stop_times} czasów przejazdu, {stats.footpaths} przejść pieszych; "
        f"rozkład {stats.first_date} do {stats.last_date}."
    )
    if stats.skipped_stop_times:
        print(f"Uwaga: pominięto {stats.skipped_stop_times} wpisów dla nieznanych kursów.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
