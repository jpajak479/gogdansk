"""Import kształtów tras: `python -m app.cli.build_shapes` (lub `make data-shapes`); wymaga pobranego GTFS."""

import argparse
import sys
from pathlib import Path

from app.config import DATA_DIR, DEFAULT_SHAPES_DB
from app.services.shapes import ShapesError, build_shapes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Buduje plik kształtów tras z paczki GTFS ZTM Gdańsk.")
    parser.add_argument("--zip", type=Path, default=DATA_DIR / "gtfs.zip")
    parser.add_argument("--db", type=Path, default=DEFAULT_SHAPES_DB)
    args = parser.parse_args(argv)
    try:
        shapes, trips = build_shapes(args.zip, args.db)
    except (ShapesError, OSError) as error:
        print(f"Błąd: {error}", file=sys.stderr)
        return 1
    print(f"Zapisano {shapes} kształtów dla {trips} kursów -> {args.db}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
