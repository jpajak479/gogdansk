"""Regresje z drugiej recenzji: czas wokół północy i DST, zerwane przesiadki, kursy nocne w danych live."""

from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.clients.ztm_live import LiveDeparture, ZtmLiveClient
from app.config import Settings
from app.database import Database
from app.main import create_app
from app.schemas.api import RideLegOut, StopRef, VariantOut, WalkLegOut
from app.services import catalog as catalog_module
from app.services.catalog import TimetableCatalog
from app.services.gtfs_import import import_gtfs
from app.services.journey_search import MAX_WINDOW_S, search_variants
from app.services.journey_service import local_datetime, service_seconds
from app.services.live_overlay import _match, apply_live, has_missed_transfer
from tests.conftest import DEFAULT_FILES, write_gtfs_zip
from tests.helpers import DESTINATION, ORIGIN, trip, world
from tests.test_live import NOW, departure_item, live_for

PREFIX = "/api/v1"
H = 3600


# --- północ: czasy odcinków muszą zgadzać się z godziną wyjścia -----------------------------------


def make_client(tmp_path: Path, **overrides: str | None) -> TestClient:
    archive = write_gtfs_zip(tmp_path / "gtfs.zip", **overrides)
    db = tmp_path / "timetable.sqlite"
    import_gtfs(archive, db)
    settings = Settings(database_url=f"sqlite:///{tmp_path / 'u.sqlite'}", timetable_db_path=db)
    return TestClient(create_app(settings))


def test_trip_from_the_previous_day_keeps_the_calendar_day_of_the_query(api: TestClient) -> None:
    # Kurs 23:50 dnia 13.11 odjeżdża z przystanku 3 o 00:06 dnia 14.11 (24:06 w GTFS).
    params = {
        "from_lat": 54.37,
        "from_lon": 18.61,
        "to_lat": 54.40,
        "to_lon": 18.70,
        "depart_at": "2026-11-14T00:02:00",
    }

    [variant] = api.get(f"{PREFIX}/journeys", params=params).json()["variants"]

    ride = next(leg for leg in variant["legs"] if leg["type"] == "ride")
    assert ride["departs_at"] == "2026-11-14T00:06:00+01:00"
    assert ride["arrives_at"] == "2026-11-14T01:10:00+01:00"
    assert variant["leave_at"] == ride["departs_at"]
    assert ride["service_date"] == "20261113"  # dzień rozkładu kursu, to nie jest dzień kalendarzowy


def test_early_trip_of_the_next_day_is_dated_after_midnight_not_two_days_later(tmp_path: Path) -> None:
    trips = DEFAULT_FILES["trips.txt"] + "10,S1,10202611140010_13_10-01,Politechnika,,0,s9,1\n"
    times = (
        DEFAULT_FILES["stop_times.txt"]
        + "10202611140010_13_10-01,00:10:00,00:10:00,1,0,0,1,\n"
        + "10202611140010_13_10-01,00:30:00,00:30:00,3,1,0,0,\n"
    )
    api = make_client(tmp_path, trips__txt=trips, stop_times__txt=times)
    params = {
        "from_lat": 54.35,
        "from_lon": 18.64,
        "to_lat": 54.37,
        "to_lon": 18.61,
        "depart_at": "2026-11-13T23:55:00",
    }

    [variant] = api.get(f"{PREFIX}/journeys", params=params).json()["variants"]

    ride = next(leg for leg in variant["legs"] if leg["type"] == "ride")
    assert ride["departs_at"] == "2026-11-14T00:10:00+01:00"
    assert ride["arrives_at"] == "2026-11-14T00:30:00+01:00"
    assert variant["leave_at"] == "2026-11-14T00:10:00+01:00"
    assert ride["service_date"] == "20261114"
    api.app.state.db.dispose()  # type: ignore[attr-defined]


def test_walking_legs_report_minutes_and_exact_seconds(api: TestClient) -> None:
    params = {
        "from_lat": 54.3509,  # ok. 100 m od przystanku 1
        "from_lon": 18.6400,
        "to_lat": 54.37,
        "to_lon": 18.61,
        "depart_at": "2026-11-13T10:00:00",
    }

    [variant] = api.get(f"{PREFIX}/journeys", params=params).json()["variants"]

    walk = variant["legs"][0]
    assert walk["type"] == "walk"
    assert walk["from_name"] is None
    assert 95 <= walk["seconds"] <= 105
    assert walk["minutes"] == 2
    assert variant["walk_minutes"] >= 2


def test_identical_start_and_destination_is_rejected(api: TestClient) -> None:
    params = {"from_lat": 54.35, "from_lon": 18.64, "to_lat": 54.35, "to_lon": 18.64}

    response = api.get(f"{PREFIX}/journeys", params=params)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "same_place"


# --- DST: godziny według konwencji GTFS (południe minus 12 h) -------------------------------------


def test_service_day_starts_one_hour_after_midnight_on_the_day_summer_time_ends() -> None:
    assert local_datetime("20261025", 0).isoformat() == "2026-10-25T01:00:00+02:00"
    assert local_datetime("20261025", 3 * H).isoformat() == "2026-10-25T03:00:00+01:00"


def test_service_day_starts_at_23_00_the_evening_before_summer_time_begins() -> None:
    assert local_datetime("20260329", 0).isoformat() == "2026-03-28T23:00:00+01:00"
    assert local_datetime("20260329", 3 * H).isoformat() == "2026-03-29T03:00:00+02:00"


@pytest.mark.parametrize("date", ["20260329", "20261025", "20261113"])
def test_distinct_service_seconds_are_distinct_instants_and_round_trip(date: str) -> None:
    moments = [local_datetime(date, seconds) for seconds in (9000, 12600, 25 * H)]

    assert len({m.astimezone(tz=None).timestamp() for m in moments}) == 3
    assert [service_seconds(date, m) for m in moments] == [9000, 12600, 25 * H]


# --- dane live: zerwane przesiadki -----------------------------------------------------------------


def stop(stop_id: int) -> StopRef:
    return StopRef(id=stop_id, name=f"Przystanek {stop_id}", lat=54.0, lon=18.0)


def ride(trip_id: str, board: int, departs: str, arrives: str, route_id: str = "10") -> RideLegOut:
    return RideLegOut(
        line=route_id,
        route_id=route_id,
        kind="bus",
        headsign="Cel",
        board=stop(board),
        alight=stop(board + 1),
        departs_at=datetime.fromisoformat(departs + "+01:00"),
        arrives_at=datetime.fromisoformat(arrives + "+01:00"),
        trip_id=trip_id,
        service_date="20261113",
    )


def variant_of(*legs: RideLegOut | WalkLegOut) -> VariantOut:
    rides = [leg for leg in legs if isinstance(leg, RideLegOut)]
    return VariantOut(
        leave_at=rides[0].departs_at,
        arrive_at=rides[-1].arrives_at,
        duration_minutes=round((rides[-1].arrives_at - rides[0].departs_at).total_seconds() / 60),
        transfers=len(rides) - 1,
        walk_minutes=0,
        labels=[],
        legs=list(legs),
    )


def two_rides() -> tuple[RideLegOut, RideLegOut]:
    first = ride("10202611131000_11_10-01", 1, "2026-11-13T10:00:00", "2026-11-13T10:15:00")
    second = ride("10202611131020_12_10-01", 3, "2026-11-13T10:20:00", "2026-11-13T10:40:00")
    return first, second


def delayed_first(seconds: int) -> ZtmLiveClient:
    item = departure_item(tripId=11, scheduledTripStartTime="2026-11-13T09:00:00Z", delayInSeconds=seconds)
    return ZtmLiveClient(fetch=lambda _: live_for(item))


def test_broken_transfer_is_flagged_and_does_not_shorten_the_trip() -> None:
    first, second = two_rides()

    [result], outcome = apply_live([variant_of(first, second)], delayed_first(900), NOW)

    assert has_missed_transfer(result)
    assert result.legs[1].transfer_missed is True  # type: ignore[union-attr]
    assert result.legs[1].transfer_at_risk is False  # type: ignore[union-attr]
    assert "zrywają przesiadki we wszystkich" in outcome.note


def test_variants_with_a_broken_transfer_are_dropped_when_another_one_works() -> None:
    first, second = two_rides()
    direct = ride("10202611131030_13_10-01", 5, "2026-11-13T10:30:00", "2026-11-13T11:00:00", "20")

    result, outcome = apply_live([variant_of(first, second), variant_of(direct)], delayed_first(900), NOW)

    assert [v.legs[0].trip_id for v in result] == [direct.trip_id]  # type: ignore[union-attr]
    assert "Pominięto 1 wariant z zerwaną przesiadką" in outcome.note
    assert outcome.used


def test_a_transfer_with_less_than_a_minute_to_spare_is_at_risk_not_broken() -> None:
    first, second = two_rides()
    second = second.model_copy(update={"departs_at": datetime.fromisoformat("2026-11-13T10:16:30+01:00")})
    walk = WalkLegOut(from_name="A", to_name="B", minutes=2, seconds=61)

    [result], _ = apply_live([variant_of(first, walk, second)], delayed_first(0), NOW)

    connection = result.legs[2]
    assert isinstance(connection, RideLegOut)
    assert connection.transfer_at_risk is True  # zapas 29 s po dokładnym czasie dojścia (61 s, nie 120 s)
    assert connection.transfer_missed is False


def test_live_data_skips_departures_far_in_the_past_as_well_as_in_the_future() -> None:
    calls: list[int] = []

    def fetch(stop_id: int) -> dict[str, Any]:
        calls.append(stop_id)
        return live_for()

    long_ago = ride("10202611130600_11_10-01", 1, "2026-11-13T06:00:00", "2026-11-13T06:20:00")

    _, outcome = apply_live([variant_of(long_ago)], ZtmLiveClient(fetch=fetch), NOW)

    assert calls == []
    assert outcome.used is False


# --- dane live: kursy nocne -------------------------------------------------------------------------


NIGHT_TRIP = "401202611140427_322_401-32"  # dzień rozkładu 14.11, start 04:27 już 15.11


def live_item(route_id: str, number: int, date: str, start_sec: int) -> LiveDeparture:
    return LiveDeparture(route_id, number, date, start_sec, 60, True)


def test_night_trip_matches_the_next_calendar_day_reported_by_the_live_api() -> None:
    leg = ride(NIGHT_TRIP, 1, "2026-11-15T04:30:00", "2026-11-15T04:50:00", "401")

    assert _match(leg, [live_item("401", 322, "20261115", 4 * H + 27 * 60)]) is not None
    assert _match(leg, [live_item("401", 322, "20261114", 4 * H + 27 * 60)]) is not None  # ten sam dzień też


def test_daytime_trip_never_matches_the_next_day() -> None:
    leg = ride("10202611131006_11_10-01", 1, "2026-11-13T10:06:00", "2026-11-13T10:20:00")

    assert _match(leg, [live_item("10", 11, "20261114", 10 * H + 6 * 60)]) is None


def test_match_requires_the_same_line_number_and_start_time() -> None:
    leg = ride(NIGHT_TRIP, 1, "2026-11-15T04:30:00", "2026-11-15T04:50:00", "401")

    assert _match(leg, [live_item("402", 322, "20261115", 4 * H + 27 * 60)]) is None
    assert _match(leg, [live_item("401", 323, "20261115", 4 * H + 27 * 60)]) is None
    assert _match(leg, [live_item("401", 322, "20261115", 4 * H + 28 * 60)]) is None


# --- wyszukiwanie: kubełki, etykieta „później”, poszerzanie -----------------------------------------


def test_every_departure_in_a_minute_is_reachable_after_an_earlier_better_one() -> None:
    tt = world(
        [
            trip("early-fast", [1, 3], [7 * H + 59 * 60, 8 * H + 58 * 60], "Y"),
            trip("a", [1, 3], [8 * H + 10, 9 * H], "A"),
            trip("b", [1, 3], [8 * H + 50, 9 * H + 30], "B"),
        ],
        {1: ORIGIN, 3: DESTINATION},
    )

    result = search_variants(tt, ORIGIN, DESTINATION, start=7 * H + 50 * 60, max_variants=4)

    ids = {v.journey.legs[1].trip_id for v in result.variants}  # type: ignore[union-attr]
    assert "a" in ids  # odjazd 8:00:10 nie może zniknąć, bo w tej samej minucie jest odjazd o 8:00:50


@pytest.mark.parametrize(("later_by", "expected"), [(300, True), (59, False)])
def test_leave_later_needs_at_least_a_minute(later_by: int, expected: bool) -> None:
    tt = world(
        [
            trip("base", [1, 3], [8 * H, 9 * H], "A"),
            trip("later", [1, 3], [8 * H + later_by, 9 * H], "B"),
        ],
        {1: ORIGIN, 3: DESTINATION},
    )

    result = search_variants(tt, ORIGIN, DESTINATION, start=8 * H - 120)

    labelled = {v.journey.legs[1].trip_id: v.labels for v in result.variants}  # type: ignore[union-attr]
    assert ("leave_later" in labelled.get("later", ())) is expected


def test_window_widening_stops_at_the_cap() -> None:
    tt = world([trip("much-later", [1, 3], [23 * H, 23 * H + 1800])], {1: ORIGIN, 3: DESTINATION})

    result = search_variants(tt, ORIGIN, DESTINATION, start=6 * H, window=2 * H)

    assert result.variants == []
    assert result.window == MAX_WINDOW_S  # 2 h, potem 4 h; kolejne poszerzenie (8 h) już nie


# --- baza użytkownika i cache nazw kierunków ---------------------------------------------------------


def test_database_creates_the_directory_for_a_new_sqlite_file(tmp_path: Path) -> None:
    target = tmp_path / "nowy" / "katalog" / "app.sqlite"
    database = Database(f"sqlite:///{target}")

    database.engine  # noqa: B018  (leniwe utworzenie silnika i tabel)

    assert target.exists()
    database.dispose()
    database.dispose()  # ponowne zamknięcie jest bezpieczne


def test_database_adds_via_columns_to_legacy_saved_route_table(tmp_path: Path) -> None:
    import sqlite3

    target = tmp_path / "legacy.sqlite"
    with closing(sqlite3.connect(target)) as conn, conn:
        conn.execute(
            "CREATE TABLE saved_route ("
            "id INTEGER PRIMARY KEY, client_id VARCHAR(36), name VARCHAR(80), "
            "origin_label VARCHAR(100), origin_lat FLOAT, origin_lon FLOAT, "
            "destination_label VARCHAR(100), destination_lat FLOAT, destination_lon FLOAT, "
            "created_at DATETIME, updated_at DATETIME)"
        )
    database = Database(f"sqlite:///{target}")
    database.engine  # noqa: B018
    database.dispose()

    with closing(sqlite3.connect(target)) as conn:
        cols = {row[1] for row in conn.execute("PRAGMA table_info(saved_route)").fetchall()}
    assert {"via_label", "via_lat", "via_lon"} <= cols


def test_headsigns_are_remembered_and_the_cache_is_bounded(
    timetable_db: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    catalog = TimetableCatalog(timetable_db)
    assert catalog.headsign("10202611131006_11_10-01") == "Politechnika"

    monkeypatch.setattr(catalog, "_connect", lambda: pytest.fail("powinno wziąć z cache"))
    assert catalog.headsign("10202611131006_11_10-01") == "Politechnika"

    monkeypatch.undo()
    monkeypatch.setattr(catalog_module, "HEADSIGN_CACHE_SIZE", 1)
    catalog.headsign("10202611132350_12_10-01")  # cache pełny: czyszczony i wypełniany od nowa
    assert catalog.headsign("10202611132350_12_10-01") == "Daleko"
