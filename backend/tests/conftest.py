"""Wspólne dane testowe: mały, sztuczny rozkład GTFS w formacie ZTM Gdańsk."""

import zipfile
from pathlib import Path

import pytest

STOPS = """stop_id,stop_name,stop_lat,stop_lon,stop_code
1,Dworzec 01,54.3500,18.6400,1
2,Dworzec 02,54.3502,18.6405,2
3,Politechnika 01,54.3700,18.6100,3
4,Daleko,54.4000,18.7000,4
"""

ROUTES = """route_id,agency_id,route_short_name,route_long_name,route_desc,route_type,route_color,route_text_color
10,0,10,,,700,0000ff,ffffff
20,0,T1,,,900,ff0000,ffffff
"""

TRIPS = """route_id,service_id,trip_id,trip_headsign,trip_short_name,direction_id,shape_id,wheelchair_accessible
10,S1,10202611131006_11_10-01,Politechnika,,0,s1,1
10,S1,10202611132350_12_10-01,Daleko,,1,s2,1
20,S2,20202611130700_5_20-01,Politechnika,,0,s3,1
20,S2,nietypowy-kurs,Dworzec,,,s4,1
"""

STOP_TIMES = """trip_id,arrival_time,departure_time,stop_id,stop_sequence,pickup_type,drop_off_type,stop_headsign
10202611131006_11_10-01,10:06:00,10:06:00,1,0,0,1,
10202611131006_11_10-01,10:20:00,10:21:00,3,1,0,0,
10202611131006_11_10-01,10:40:00,10:40:00,4,2,1,0,
10202611132350_12_10-01,23:50:00,23:50:00,1,0,0,1,
10202611132350_12_10-01,24:05:00,24:06:00,3,1,0,0,
10202611132350_12_10-01,25:10:00,25:10:00,4,2,1,0,
20202611130700_5_20-01,07:00:00,07:00:00,2,0,0,1,
20202611130700_5_20-01,07:15:00,07:15:00,3,1,1,0,
nietypowy-kurs,08:00:00,08:00:00,4,0,0,0,
nieznany-kurs,09:00:00,09:00:00,1,0,0,0,
"""

CALENDAR_DATES = """service_id,date,exception_type
S1,20261113,1
S1,20261114,1
S1,20261115,2
S2,20261113,1
"""

DEFAULT_FILES = {
    "stops.txt": STOPS,
    "routes.txt": ROUTES,
    "trips.txt": TRIPS,
    "stop_times.txt": STOP_TIMES,
    "calendar_dates.txt": CALENDAR_DATES,
}


def write_gtfs_zip(path: Path, **overrides: str | None) -> Path:
    """Zapisuje archiwum GTFS; `overrides` podmienia pliki (None = pomiń plik)."""
    files = {**DEFAULT_FILES}
    for key, value in overrides.items():
        name = key.replace("__", ".") if "__" in key else key
        files[name] = value  # type: ignore[assignment]
    with zipfile.ZipFile(path, "w") as archive:
        for name, content in files.items():
            if content is not None:
                archive.writestr(name, content)
    return path


@pytest.fixture(autouse=True)
def _no_local_env_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Lokalny `backend/.env` programisty nie może wpływać na wynik testów."""
    monkeypatch.setattr("app.config.DEFAULT_ENV_FILE", tmp_path / "brak.env")


@pytest.fixture(autouse=True)
def _no_real_walk_graph(monkeypatch: pytest.MonkeyPatch) -> None:
    """Testy nie czytają prawdziwych `backend/data/{walk,shapes}.sqlite` (domyślnych ścieżek)."""
    from app import main
    from app.config import DEFAULT_SHAPES_DB, DEFAULT_WALK_DB
    from app.services.catalog import TimetableCatalog

    def catalog(db, shapes=None, walk=None, penalty=2.0):  # type: ignore[no-untyped-def]
        return TimetableCatalog(
            db,
            None if shapes == DEFAULT_SHAPES_DB else shapes,
            None if walk == DEFAULT_WALK_DB else walk,
            penalty,
        )

    monkeypatch.setattr(main, "TimetableCatalog", catalog)


@pytest.fixture
def gtfs_zip(tmp_path: Path) -> Path:
    return write_gtfs_zip(tmp_path / "gtfs.zip")


CLIENT_A = "11111111-1111-4111-8111-111111111111"
CLIENT_B = "22222222-2222-4222-8222-222222222222"


@pytest.fixture
def timetable_db(gtfs_zip: Path, tmp_path: Path) -> Path:
    from app.services.gtfs_import import import_gtfs

    path = tmp_path / "timetable.sqlite"
    import_gtfs(gtfs_zip, path)
    return path


@pytest.fixture
def api(tmp_path: Path, timetable_db: Path):
    """Klient HTTP do aplikacji z rozkładem testowym i czystą bazą użytkownika."""
    from fastapi.testclient import TestClient

    from app.config import Settings
    from app.main import create_app

    settings = Settings(
        cors_origins=("http://localhost:5173",),
        database_url=f"sqlite:///{tmp_path / 'user.sqlite'}",
        timetable_db_path=timetable_db,
    )
    client = TestClient(create_app(settings))
    yield client
    client.app.state.catalog.close()  # type: ignore[attr-defined]
    client.app.state.db.dispose()  # type: ignore[attr-defined]


@pytest.fixture
def api_at(tmp_path: Path, timetable_db: Path):
    """Fabryka klientów HTTP ze stałym zegarem aplikacji (ISO z strefą)."""
    from datetime import datetime

    from fastapi.testclient import TestClient

    from app.config import Settings
    from app.main import create_app

    created: list[TestClient] = []

    def make(now_iso: str) -> TestClient:
        settings = Settings(
            database_url=f"sqlite:///{tmp_path / 'user-at.sqlite'}", timetable_db_path=timetable_db
        )
        client = TestClient(create_app(settings, clock=lambda: datetime.fromisoformat(now_iso)))
        created.append(client)
        return client

    yield make
    for client in created:
        client.app.state.catalog.close()  # type: ignore[attr-defined]
        client.app.state.db.dispose()  # type: ignore[attr-defined]
