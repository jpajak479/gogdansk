"""Przebieg tras po ulicach: import z GTFS, przycinanie do odcinka przejazdu, odwrót bez pliku."""

import zipfile
from contextlib import closing
from pathlib import Path

import pytest

from app.cli.build_shapes import main as build_main
from app.services.catalog import TimetableCatalog
from app.services.shapes import ShapesError, ShapeStore, build_shapes, clip_shape

LINE = [(54.0, 18.0), (54.0, 18.001), (54.001, 18.001), (54.001, 18.002), (54.001, 18.003)]


def make_zip(path: Path, shapes: bool = True) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        if shapes:
            rows = ["shape_id,shape_pt_lat,shape_pt_lon,shape_pt_sequence"]
            # kolejność wierszy zamieniona celowo: sortujemy po `shape_pt_sequence`
            for seq, (lat, lon) in reversed(list(enumerate(LINE))):
                rows.append(f"S1,{lat},{lon},{seq}")
            archive.writestr("shapes.txt", "\n".join(rows))
        archive.writestr(
            "trips.txt",
            "route_id,service_id,trip_id,shape_id\n1,a,T1,S1\n1,a,T2,\n1,a,T3,NIEMA\n",
        )
    return path


def test_build_keeps_order_and_links_only_known_shapes(tmp_path: Path) -> None:
    db = tmp_path / "shapes.sqlite"
    assert build_shapes(make_zip(tmp_path / "g.zip"), db) == (1, 1)
    with closing(ShapeStore(db)) as store:
        assert store.shape_for_trip("T1") == LINE
        assert store.shape_for_trip("T2") is None  # kurs bez kształtu
        assert store.shape_for_trip("T3") is None  # kształt spoza paczki


def test_ride_path_is_clipped_between_stops_with_exact_ends(tmp_path: Path) -> None:
    db = tmp_path / "shapes.sqlite"
    build_shapes(make_zip(tmp_path / "g.zip"), db)
    board, alight = (54.00002, 18.00101), (54.00101, 18.0021)
    with closing(ShapeStore(db)) as store:
        path = store.ride_path("T1", board, alight)
    assert path == [board, LINE[1], LINE[2], LINE[3], alight]


def test_clip_rejects_stop_far_from_shape_and_reversed_direction() -> None:
    assert clip_shape(LINE, (55.0, 18.0), LINE[3]) is None
    assert clip_shape(LINE, LINE[3], LINE[0]) is None  # wysiadanie przed wsiadaniem
    assert clip_shape([LINE[0]], LINE[0], LINE[0]) is None
    # Dwa przystanki przy tym samym wierzchołku (< 150 m od siebie), ale w odwrotnym kierunku: odrzucamy.
    short = [(54.0, 18.0), (54.0, 18.001), (54.0, 18.002)]
    assert clip_shape(short, (54.0, 18.0012), (54.0, 18.0008)) is None
    # Nawrót w tym samym punkcie (wektor styczny zero): nie odrzucamy fałszywie przy tym samym wierzchołku.
    assert clip_shape([(54.0, 18.0), (54.0, 18.001), (54.0, 18.0)], (54.0, 18.0012), (54.0, 18.0008)) == [
        (54.0, 18.0012),
        (54.0, 18.001),
        (54.0, 18.0008),
    ]


def test_missing_file_means_no_shape(tmp_path: Path) -> None:
    store = ShapeStore(tmp_path / "brak.sqlite")
    assert not store.available()
    assert store.ride_path("T1", LINE[0], LINE[3]) is None
    assert TimetableCatalog(tmp_path / "t.sqlite").ride_path("T1", LINE[0], LINE[3]) is None
    assert (
        TimetableCatalog(tmp_path / "t.sqlite", tmp_path / "brak.sqlite").ride_path("T1", LINE[0], LINE[3])
        is None
    )


def test_corrupt_file_means_no_shape(tmp_path: Path) -> None:
    bad = tmp_path / "shapes.sqlite"
    bad.write_text("to nie jest baza")
    assert ShapeStore(bad).shape_for_trip("T1") is None


def test_build_without_shapes_file_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(ShapesError):
        build_shapes(make_zip(tmp_path / "g.zip", shapes=False), tmp_path / "s.sqlite")


def test_cli_reports_success_and_failure(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ok = make_zip(tmp_path / "g.zip")
    assert build_main(["--zip", str(ok), "--db", str(tmp_path / "s.sqlite")]) == 0
    assert "1 kształtów dla 1 kursów" in capsys.readouterr().out
    assert build_main(["--zip", str(tmp_path / "brak.zip"), "--db", str(tmp_path / "s2.sqlite")]) == 1
    assert "Błąd" in capsys.readouterr().err


def test_api_ride_leg_follows_street_shape_and_falls_back_without_file(
    tmp_path: Path, gtfs_zip: Path, timetable_db: Path
) -> None:
    from fastapi.testclient import TestClient

    from app.config import Settings
    from app.main import create_app
    from tests.conftest import write_gtfs_zip

    with_shapes = write_gtfs_zip(
        tmp_path / "s.zip",
        shapes__txt=(
            "shape_id,shape_pt_lat,shape_pt_lon,shape_pt_sequence\n"
            "s1,54.3500,18.6400,0\ns1,54.3600,18.6500,1\ns1,54.3700,18.6100,2\n"
        ),
    )
    shapes_db = tmp_path / "shapes.sqlite"
    build_shapes(with_shapes, shapes_db)
    params = {
        "from_lat": 54.35,
        "from_lon": 18.64,
        "to_lat": 54.37,
        "to_lon": 18.61,
        "depart_at": "2026-11-13T10:00:00",
    }

    def ride_shape(shapes_path: Path) -> list[list[float]]:
        settings = Settings(
            database_url=f"sqlite:///{tmp_path / 'u.sqlite'}",
            timetable_db_path=timetable_db,
            shapes_db_path=shapes_path,
        )
        client = TestClient(create_app(settings))
        try:
            body = client.get("/api/v1/journeys", params=params).json()
        finally:
            client.app.state.catalog.close()  # type: ignore[attr-defined]
            client.app.state.db.dispose()  # type: ignore[attr-defined]
        [ride] = [leg for leg in body["variants"][0]["legs"] if leg["type"] == "ride"]
        return ride["shape"]  # type: ignore[no-any-return]

    shape = ride_shape(shapes_db)
    assert [54.36, 18.65] in shape  # punkt pośredni, którego nie ma wśród przystanków
    assert shape[0] == [54.35, 18.64]
    assert shape[-1] == [54.37, 18.61]
    assert ride_shape(tmp_path / "brak.sqlite") == []


def test_shape_store_reuses_one_connection_and_closes_cleanly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import sqlite3

    db = tmp_path / "shapes.sqlite"
    build_shapes(make_zip(tmp_path / "g.zip"), db)
    opens = 0
    real_connect = sqlite3.connect

    def counting_connect(*args, **kwargs):  # type: ignore[no-untyped-def]
        nonlocal opens
        opens += 1
        return real_connect(*args, **kwargs)

    monkeypatch.setattr(sqlite3, "connect", counting_connect)
    store = ShapeStore(db)
    store.close()  # zamknięcie przed pierwszym użyciem jest bezpieczne
    assert store.shape_for_trip("T1") == LINE
    assert store.shape_for_trip("T2") is None
    assert opens == 1  # drugie zapytanie używa tego samego połączenia
    store.close()
    store.close()  # ponowne zamknięcie jest bezpieczne
