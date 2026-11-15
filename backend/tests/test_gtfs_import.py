import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from app.services.gtfs_import import GtfsImportError, ImportStats, import_gtfs
from tests.conftest import CALENDAR_DATES, STOP_TIMES, write_gtfs_zip


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "out" / "timetable.sqlite"


@pytest.fixture
def stats(gtfs_zip: Path, db_path: Path) -> ImportStats:
    return import_gtfs(gtfs_zip, db_path, source="test")


def query(db_path: Path, sql: str, *params: object) -> list[tuple[object, ...]]:
    with closing(sqlite3.connect(db_path)) as db:
        return db.execute(sql, params).fetchall()


def test_reports_counts_and_skips_unknown_trips(stats: ImportStats) -> None:
    assert stats == ImportStats(
        stops=4,
        routes=2,
        trips=4,
        stop_times=9,
        footpaths=2,
        skipped_stop_times=1,
        first_date="20261113",
        last_date="20261114",
    )


def test_after_midnight_times_exceed_24_hours(stats: ImportStats, db_path: Path) -> None:
    rows = query(
        db_path,
        "SELECT stop_id, arrival_sec, departure_sec FROM stop_times st "
        "JOIN trips t USING (trip_idx) WHERE t.trip_id = ? ORDER BY stop_sequence",
        "10202611132350_12_10-01",
    )

    assert rows == [(1, 85_800, 85_800), (3, 86_700, 86_760), (4, 90_600, 90_600)]


def test_boarding_flags_follow_pickup_and_drop_off_types(stats: ImportStats, db_path: Path) -> None:
    rows = query(
        db_path,
        "SELECT stop_sequence, can_board, can_alight FROM stop_times st "
        "JOIN trips t USING (trip_idx) WHERE t.trip_id = ? ORDER BY stop_sequence",
        "10202611131006_11_10-01",
    )

    assert rows == [(0, 1, 0), (1, 1, 1), (2, 0, 1)]


def test_trip_direction_is_kept_or_empty(stats: ImportStats, db_path: Path) -> None:
    rows = {str(r[0]): r[1] for r in query(db_path, "SELECT trip_id, direction_id FROM trips")}

    assert rows["10202611131006_11_10-01"] == 0
    assert rows["nietypowy-kurs"] is None


def test_stops_keep_full_and_base_names(stats: ImportStats, db_path: Path) -> None:
    rows = query(db_path, "SELECT name, base_name FROM stops WHERE stop_id IN (1, 2, 4) ORDER BY 1")

    assert rows == [("Daleko", "Daleko"), ("Dworzec 01", "Dworzec"), ("Dworzec 02", "Dworzec")]


def test_only_added_service_dates_are_stored(stats: ImportStats, db_path: Path) -> None:
    rows = query(db_path, "SELECT service_id, service_date FROM service_dates ORDER BY 1, 2")

    assert rows == [("S1", "20261113"), ("S1", "20261114"), ("S2", "20261113")]


def test_footpaths_link_close_stops_only(stats: ImportStats, db_path: Path) -> None:
    rows = query(db_path, "SELECT from_stop, to_stop FROM footpaths ORDER BY 1")

    assert rows == [(1, 2), (2, 1)]


def test_meta_records_validity_and_source(stats: ImportStats, db_path: Path) -> None:
    meta = {str(k): v for k, v in query(db_path, "SELECT key, value FROM meta")}

    assert (meta["first_date"], meta["last_date"], meta["source"]) == (
        "20261113",
        "20261114",
        "test",
    )
    assert str(meta["built_at"]).startswith("20")


def test_missing_required_file_is_reported(tmp_path: Path, db_path: Path) -> None:
    archive = write_gtfs_zip(tmp_path / "bad.zip", stop_times__txt=None)

    with pytest.raises(GtfsImportError, match=r"stop_times\.txt"):
        import_gtfs(archive, db_path)


def test_calendar_without_added_days_is_rejected(tmp_path: Path, db_path: Path) -> None:
    archive = write_gtfs_zip(
        tmp_path / "bad.zip", calendar_dates__txt="service_id,date,exception_type\nS1,20261113,2\n"
    )

    with pytest.raises(GtfsImportError, match=r"calendar_dates"):
        import_gtfs(archive, db_path)


def test_failed_import_keeps_previous_database(gtfs_zip: Path, tmp_path: Path, db_path: Path) -> None:
    import_gtfs(gtfs_zip, db_path)
    before = db_path.read_bytes()
    broken = write_gtfs_zip(tmp_path / "broken.zip", stop_times__txt=STOP_TIMES.replace("10:06:00", "zły"))

    with pytest.raises(GtfsImportError):
        import_gtfs(broken, db_path)

    assert db_path.read_bytes() == before
    assert not list(db_path.parent.glob("*.tmp"))


def test_import_replaces_previous_database(gtfs_zip: Path, tmp_path: Path, db_path: Path) -> None:
    import_gtfs(gtfs_zip, db_path)
    smaller = write_gtfs_zip(
        tmp_path / "smaller.zip",
        calendar_dates__txt=CALENDAR_DATES.replace("S1,20261114,1\n", ""),
    )

    stats = import_gtfs(smaller, db_path)

    assert stats.last_date == "20261113"
    assert query(db_path, "SELECT value FROM meta WHERE key = 'last_date'") == [("20261113",)]


def test_file_with_bom_is_read(tmp_path: Path, db_path: Path) -> None:
    archive = write_gtfs_zip(tmp_path / "bom.zip", calendar_dates__txt="﻿" + CALENDAR_DATES)

    assert import_gtfs(archive, db_path).first_date == "20261113"


def test_only_type_1_forbids_boarding_and_alighting(tmp_path: Path, db_path: Path) -> None:
    # W danych ZTM wiele postojów ma typ 3 (na żądanie): wsiadanie i wysiadanie są wtedy dozwolone.
    on_request = STOP_TIMES.replace(
        "10202611131006_11_10-01,10:20:00,10:21:00,3,1,0,0,",
        "10202611131006_11_10-01,10:20:00,10:21:00,3,1,3,2,",
    )
    archive = write_gtfs_zip(tmp_path / "ondemand.zip", stop_times__txt=on_request)

    import_gtfs(archive, db_path)

    rows = query(
        db_path,
        "SELECT can_board, can_alight FROM stop_times st JOIN trips t USING (trip_idx) "
        "WHERE t.trip_id = ? AND stop_sequence = 1",
        "10202611131006_11_10-01",
    )
    assert rows == [(1, 1)]


def test_file_that_is_not_a_zip_is_reported(tmp_path: Path, db_path: Path) -> None:
    broken = tmp_path / "not-a-zip.zip"
    broken.write_text("to nie jest archiwum")

    with pytest.raises(GtfsImportError, match="ZIP"):
        import_gtfs(broken, db_path)


def test_missing_column_is_reported_as_import_error(tmp_path: Path, db_path: Path) -> None:
    archive = write_gtfs_zip(tmp_path / "bad.zip", stops__txt="stop_id,stop_name\n1,Dworzec 01\n")

    with pytest.raises(GtfsImportError, match="Uszkodzone"):
        import_gtfs(archive, db_path)
    assert not db_path.exists()
