from pathlib import Path

import pytest

from app.services.geo import walk_seconds
from app.services.gtfs_import import import_gtfs
from app.services.raptor import RideLeg, find_journeys
from app.services.timetable import DAY_SECONDS, Timetable, load_timetable
from tests.helpers import timetable, trip


@pytest.fixture
def db_path(gtfs_zip: Path, tmp_path: Path) -> Path:
    path = tmp_path / "timetable.sqlite"
    import_gtfs(gtfs_zip, path)
    return path


def test_trips_with_the_same_stops_form_one_pattern_sorted_by_departure() -> None:
    tt = timetable(
        [
            trip("late", [1, 2], [2000, 2300]),
            trip("early", [1, 2], [1000, 1300]),
            trip("x", [2, 3], [1, 2]),
        ]
    )

    assert len(tt.patterns) == 2
    pattern = next(p for p in tt.patterns if p.stops == (1, 2))
    assert [t.trip_id for t in pattern.trips] == ["early", "late"]
    assert pattern.departures_at == [[1000, 2000], [1300, 2300]]


def test_trips_with_different_boarding_rules_are_separate_patterns() -> None:
    tt = timetable([trip("a", [1, 2], [1000, 1300]), trip("b", [1, 2], [2000, 2300], board=[False, True])])

    assert len(tt.patterns) == 2


def test_stop_index_lists_every_visit_of_a_stop() -> None:
    tt = timetable([trip("loop", [1, 2, 1], [1000, 1100, 1200])])

    assert tt.stop_patterns[1] == [(0, 0), (0, 2)]
    assert tt.stop_patterns[2] == [(0, 1)]


def times_at_stop(tt: Timetable, stop: int) -> dict[tuple[str, str], int]:
    """Przyjazd na przystanek dla każdego kursu, kluczowany (trip_id, dzień rozkładu)."""
    return {
        (t.trip_id, t.service_date): t.arrivals[p.stops.index(stop)]
        for p in tt.patterns
        for t in p.trips
        if stop in p.stops
    }


def test_load_includes_previous_current_and_next_day(db_path: Path) -> None:
    tt = load_timetable(db_path, "20261113")

    keys = {(t.trip_id, t.service_date) for p in tt.patterns for t in p.trips}
    assert ("10202611131006_11_10-01", "20261113") in keys
    assert ("10202611131006_11_10-01", "20261114") in keys  # kurs dnia następnego, przesunięty o +24 h
    assert not any(date == "20261112" for _, date in keys)  # brak serwisu poprzedniego dnia
    assert tt.service_date == "20261113"


def test_trip_ids_stay_plain_so_they_can_be_matched_with_live_data(db_path: Path) -> None:
    tt = load_timetable(db_path, "20261113")

    assert all("@" not in t.trip_id for p in tt.patterns for t in p.trips)


def test_next_day_trips_are_shifted_by_24_hours(db_path: Path) -> None:
    tt = load_timetable(db_path, "20261113")

    times = times_at_stop(tt, 1)

    assert times[("10202611131006_11_10-01", "20261113")] == 36_360
    assert times[("10202611131006_11_10-01", "20261114")] == 36_360 + DAY_SECONDS


def test_trip_from_the_previous_day_that_runs_past_midnight_is_included(db_path: Path) -> None:
    tt = load_timetable(db_path, "20261114")

    times = times_at_stop(tt, 4)

    # Kurs 23:50 z 13.11 dojeżdża na przystanek 4 o 25:10, czyli 01:10 dnia 14.11 (4200 s od północy).
    assert times[("10202611132350_12_10-01", "20261113")] == 4_200


def test_footpaths_are_converted_to_walking_seconds(db_path: Path) -> None:
    tt = load_timetable(db_path, "20261113")

    [(other, seconds)] = tt.footpaths[1]

    assert other == 2
    assert 0 < seconds == walk_seconds(seconds)  # ok. 1 s na metr (4,5 km/h z narzutem 1,25)


def test_stop_names_are_available(db_path: Path) -> None:
    tt = load_timetable(db_path, "20261113")

    assert tt.stops[1].name == "Dworzec 01"


def test_end_to_end_search_on_loaded_timetable(db_path: Path) -> None:
    tt = load_timetable(db_path, "20261113")

    [journey] = find_journeys(tt, {1: 0}, {3: 0}, depart_time=10 * 3600)

    [ride] = [leg for leg in journey.legs if isinstance(leg, RideLeg)]
    assert (ride.route_id, ride.board_stop, ride.alight_stop) == ("10", 1, 3)
    assert ride.departure == 36_360
    assert journey.arrival_time == 37_200


def test_search_just_before_midnight_uses_the_next_day(db_path: Path) -> None:
    tt = load_timetable(db_path, "20261113")

    [journey] = find_journeys(tt, {1: 0}, {3: 0}, depart_time=86_000)

    # Najbliższy kurs to 23:50 tego dnia (85 800 s) już odjechał, więc jedzie pierwszy poranny z 14.11.
    [ride] = [leg for leg in journey.legs if isinstance(leg, RideLeg)]
    assert ride.service_date == "20261114"
    assert ride.departure == 36_360 + DAY_SECONDS


@pytest.mark.parametrize("bad", ["", "2026-11-13", "20261340", "abc"])
def test_load_rejects_invalid_service_date(db_path: Path, bad: str) -> None:
    with pytest.raises(ValueError, match="Nieprawidłowa data"):
        load_timetable(db_path, bad)


def _create_dst_db(path: Path, service_date: str, departure_sec: int) -> None:
    import sqlite3
    from contextlib import closing

    with closing(sqlite3.connect(path)) as db:
        db.executescript(
            """
            CREATE TABLE stops (stop_id INTEGER PRIMARY KEY, name TEXT, lat REAL, lon REAL);
            CREATE TABLE trips (trip_idx INTEGER PRIMARY KEY, trip_id TEXT, route_id TEXT, service_id TEXT);
            CREATE TABLE stop_times (
                trip_idx INTEGER, stop_id INTEGER, stop_sequence INTEGER,
                arrival_sec INTEGER, departure_sec INTEGER, can_board INTEGER, can_alight INTEGER
            );
            CREATE TABLE service_dates (service_id TEXT, service_date TEXT);
            CREATE TABLE footpaths (from_stop INTEGER, to_stop INTEGER, meters REAL);
            INSERT INTO stops VALUES (1, 'Start', 54.35, 18.64), (2, 'Meta', 54.36, 18.65);
            INSERT INTO trips VALUES (1, 'T_DST', 'R1', 'SVC');
            """
        )
        db.execute("INSERT INTO service_dates VALUES ('SVC', ?)", (service_date,))
        db.execute(
            "INSERT INTO stop_times VALUES (1, 1, 1, ?, ?, 1, 1), (1, 2, 2, ?, ?, 1, 1)",
            (departure_sec, departure_sec, departure_sec + 600, departure_sec + 600),
        )
        db.commit()


def test_load_timetable_accounts_for_dst_adjacent_days(tmp_path: Path) -> None:
    # Noc z 28 na 29 marca 2026 ma 23 godziny (82 800 s): kurs 26:10 dnia 28.03 to 03:10 CEST = 11 400 s.
    spring_prev = tmp_path / "spring_prev.sqlite"
    _create_dst_db(spring_prev, "20260328", 26 * 3600 + 600)
    tt_spring = load_timetable(spring_prev, "20260329")
    assert tt_spring.patterns[0].trips[0].departures[0] == (26 * 3600 + 600) - 82_800

    # Poranny kurs 06:00 dnia 29.03 oglądany z dnia 28.03 ma przesunięcie +82 800 s.
    spring_next = tmp_path / "spring_next.sqlite"
    _create_dst_db(spring_next, "20260329", 6 * 3600)
    tt_spring_next = load_timetable(spring_next, "20260328")
    assert tt_spring_next.patterns[0].trips[0].departures[0] == 6 * 3600 + 82_800

    # Noc z 24 na 25 października 2026: doba rozkładowa 24.10 -> 25.10 ma 25 godzin (90 000 s).
    # Kurs 25:10 dnia 24.10 (00:10+01:00 dnia 25.10) to +600 s od startu dnia 25.10 (23:00Z), nie +4 200 s.
    fall_prev = tmp_path / "fall_prev.sqlite"
    _create_dst_db(fall_prev, "20261024", 25 * 3600 + 600)
    tt_fall = load_timetable(fall_prev, "20261025")
    assert tt_fall.patterns[0].trips[0].departures[0] == (25 * 3600 + 600) - 90_000
