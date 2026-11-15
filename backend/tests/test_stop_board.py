from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.clients.ztm_live import (
    LiveUnavailableError,
    VehiclePosition,
    ZtmLiveClient,
    parse_vehicles,
)
from app.config import Settings
from app.main import create_app
from app.schemas.api import RideLegOut, StopRef, VariantOut, WalkLegOut
from app.services.explain import explain
from app.services.stop_board import lines_at, upcoming
from tests.helpers import trip, world
from tests.test_live import NOW, departure_item, live_for

PREFIX = "/api/v1"
AT = {"depart_at": "2026-11-13T10:00:00"}
H = 3600


# --- upcoming / lines_at -----------------------------------------------------------------------------


def test_upcoming_lists_boardable_departures_in_time_order_within_the_horizon() -> None:
    tt = world(
        [
            trip("late", [1, 2], [8 * H + 1800, 9 * H], "B"),
            trip("early", [1, 2], [8 * H + 600, 8 * H + 1200], "A"),
            trip("far", [1, 2], [12 * H, 13 * H], "C"),
            trip("no-board", [1, 2], [8 * H + 900, 9 * H], "D", board=[False, True]),
        ],
        {1: (54.35, 18.64), 2: (54.37, 18.61)},
    )

    result = upcoming(tt, 1, 8 * H)

    assert [(d.route_id, d.seconds) for d in result] == [("A", 8 * H + 600), ("B", 8 * H + 1800)]
    assert upcoming(tt, 999, 8 * H) == []


def test_lines_are_sorted_by_length_then_name() -> None:
    from app.services.catalog import TimetableCatalog

    class Fake(TimetableCatalog):
        def route_info(self, route_id: str):
            from app.services.catalog import RouteInfo

            return RouteInfo(route_id, "bus")

    tt = world(
        [trip(f"t{r}", [1, 2], [8 * H, 9 * H], r) for r in ("122", "6", "10", "N5")],
        {1: (54.35, 18.64), 2: (54.37, 18.61)},
    )

    assert lines_at(tt, Fake(Path("unused")), 1) == ["6", "10", "N5", "122"]


def test_lines_at_a_stop_are_sorted_naturally_and_skip_arrival_only_patterns(timetable_db: Path) -> None:
    from app.services.catalog import TimetableCatalog

    catalog = TimetableCatalog(timetable_db)
    tt = catalog.timetable("20261113")

    assert lines_at(tt, catalog, 1) == ["10"]
    assert lines_at(tt, catalog, 2) == ["T1"]
    assert lines_at(tt, catalog, 3) == ["10"]  # tramwaj T1 kończy tu kurs: wsiadanie niedozwolone


# --- API: najbliższe przystanki i tablica -----------------------------------------------------------


def test_nearby_stops_are_sorted_by_distance_with_lines_and_next_departures(api: TestClient) -> None:
    body = api.get(f"{PREFIX}/stops/nearby", params={"lat": 54.35, "lon": 18.64, "radius": 200, **AT}).json()

    assert [s["id"] for s in body] == [1, 2]
    first = body[0]
    assert (first["name"], first["lines"], first["distance_m"]) == ("Dworzec 01", ["10"], 0)
    assert first["walk_seconds"] == 0
    [departure] = first["departures"]
    assert (departure["line"], departure["kind"], departure["headsign"]) == ("10", "bus", "Politechnika")
    assert departure["scheduled_at"] == "2026-11-13T10:06:00+01:00"
    assert (departure["minutes_until"], departure["source"], departure["delay_seconds"]) == (
        6,
        "scheduled",
        None,
    )
    second = body[1]
    assert 30 <= second["distance_m"] <= 50
    assert second["walk_minutes"] == 1
    assert second["departures"] == []  # tramwaj T1 odjechał o 7:00


def test_nearby_respects_radius_and_limit(api: TestClient) -> None:
    near = api.get(f"{PREFIX}/stops/nearby", params={"lat": 54.35, "lon": 18.64, "radius": 50, **AT}).json()
    none = api.get(f"{PREFIX}/stops/nearby", params={"lat": 52.0, "lon": 21.0, **AT}).json()
    one = api.get(f"{PREFIX}/stops/nearby", params={"lat": 54.35, "lon": 18.64, "limit": 1, **AT}).json()

    assert [s["id"] for s in near] == [1, 2]  # oba słupki w promieniu 50 m
    assert none == []
    assert len(one) == 1


@pytest.mark.parametrize("params", [{"radius": 10}, {"radius": 5000}, {"limit": 0}, {"lat": 120}])
def test_nearby_validates_parameters(api: TestClient, params: dict[str, Any]) -> None:
    query = {"lat": 54.35, "lon": 18.64, **params}

    assert api.get(f"{PREFIX}/stops/nearby", params=query).status_code == 422


def test_stop_departures_for_one_stop(api: TestClient) -> None:
    body = api.get(f"{PREFIX}/stops/1/departures", params=AT).json()

    assert body["stop"]["name"] == "Dworzec 01"
    assert body["live"] is False
    assert "wyłączone" in body["live_note"]
    assert [d["line"] for d in body["departures"]] == ["10"]
    assert body["at"] == "2026-11-13T10:00:00+01:00"


def test_stop_departures_errors(api: TestClient, tmp_path: Path) -> None:
    unknown = api.get(f"{PREFIX}/stops/999/departures", params=AT)
    outside = api.get(f"{PREFIX}/stops/1/departures", params={"depart_at": "2027-01-01T10:00:00"})
    too_many = api.get(f"{PREFIX}/stops/1/departures", params={"limit": 50, **AT})
    offline = TestClient(create_app(Settings(timetable_db_path=tmp_path / "none.sqlite")))

    assert (unknown.status_code, unknown.json()["error"]["code"]) == (404, "stop_not_found")
    assert (outside.status_code, outside.json()["error"]["code"]) == (422, "outside_timetable")
    assert too_many.status_code == 422
    assert offline.get(f"{PREFIX}/stops/1/departures", params=AT).status_code == 503
    assert offline.get(f"{PREFIX}/stops/nearby", params={"lat": 54.35, "lon": 18.64}).status_code == 503


def test_nearby_outside_the_timetable_is_reported(api: TestClient) -> None:
    response = api.get(
        f"{PREFIX}/stops/nearby", params={"lat": 54.35, "lon": 18.64, "depart_at": "2027-01-01T10:00:00"}
    )

    assert response.status_code == 422


# --- z danymi na żywo --------------------------------------------------------------------------------


@pytest.fixture
def live_api(tmp_path: Path, timetable_db: Path):
    created: list[TestClient] = []

    def make(fetch: Any = lambda _: live_for(), vehicles: Any = lambda: {"vehicles": []}) -> TestClient:
        settings = Settings(database_url=f"sqlite:///{tmp_path / 'u.sqlite'}", timetable_db_path=timetable_db)
        client = ZtmLiveClient(fetch=fetch, fetch_vehicles=vehicles)
        app = create_app(settings, clock=lambda: NOW, live_client=client)
        created.append(TestClient(app))
        return created[-1]

    yield make
    for client in created:
        client.app.state.db.dispose()  # type: ignore[attr-defined]


def test_departures_get_delay_and_expected_time_from_live_data(live_api) -> None:
    api = live_api(lambda stop_id: live_for(departure_item()))

    body = api.get(f"{PREFIX}/stops/1/departures", params=AT).json()

    [departure] = body["departures"]
    assert body["live"] is True
    assert departure["scheduled_at"] == "2026-11-13T10:06:00+01:00"
    assert departure["expected_at"] == "2026-11-13T10:08:00+01:00"
    assert (departure["delay_seconds"], departure["source"], departure["minutes_until"]) == (
        120,
        "realtime",
        8,
    )


def test_nearby_uses_live_data_too_and_scheduled_only_entries_stay_scheduled(live_api) -> None:
    api = live_api(lambda stop_id: live_for(departure_item(status="SCHEDULED")))

    [stop] = api.get(
        f"{PREFIX}/stops/nearby", params={"lat": 54.35, "lon": 18.64, "radius": 50, "limit": 1, **AT}
    ).json()

    assert stop["departures"][0]["source"] == "scheduled"
    assert stop["departures"][0]["delay_seconds"] is None
    assert stop["live"] is True  # dane na żywo przyszły, choć ten kurs nie ma pomiaru


def test_nearby_says_when_live_data_is_missing(live_api, api: TestClient) -> None:
    def failing(stop_id: int) -> dict[str, Any]:
        raise LiveUnavailableError("timeout")

    params = {"lat": 54.35, "lon": 18.64, "radius": 50, "limit": 1, **AT}
    [down] = live_api(failing).get(f"{PREFIX}/stops/nearby", params=params).json()
    [disabled] = api.get(f"{PREFIX}/stops/nearby", params=params).json()

    assert down["live"] is False
    assert disabled["live"] is False


def test_live_failure_is_reported_and_times_stay_scheduled(live_api) -> None:
    def failing(stop_id: int) -> dict[str, Any]:
        raise LiveUnavailableError("timeout")

    body = live_api(failing).get(f"{PREFIX}/stops/1/departures", params=AT).json()

    assert body["live"] is False
    assert "niedostępne" in body["live_note"]
    assert body["departures"][0]["source"] == "scheduled"


def test_live_data_is_skipped_for_times_far_from_now(live_api) -> None:
    calls: list[int] = []

    def fetch(stop_id: int) -> dict[str, Any]:
        calls.append(stop_id)
        return live_for()

    body = (
        live_api(fetch)
        .get(f"{PREFIX}/stops/1/departures", params={"depart_at": "2026-11-13T20:00:00"})
        .json()
    )

    assert calls == []
    assert "1,5 godziny" in body["live_note"]


# --- pojazdy -------------------------------------------------------------------------------------------

VEHICLES = {
    "vehicles": [
        {
            "generated": "2026-11-13T19:53:57Z",
            "routeShortName": "122",
            "headsign": "Jasień PKM",
            "vehicleId": 146023,
            "speed": 31,
            "direction": 180,
            "delay": 45,
            "lat": 54.3527,
            "lon": 18.5498,
        },
        {
            "routeShortName": "6",
            "vehicleId": 1,
            "lat": 54.3,
            "lon": 18.6,
            "generated": "2026-11-13T19:53:57Z",
        },
        {"routeShortName": "12"},  # uszkodzony wpis
    ]
}


def test_parse_vehicles_skips_broken_entries_and_defaults_missing_fields() -> None:
    parsed = parse_vehicles(VEHICLES)

    assert [v.line for v in parsed] == ["122", "6"]
    assert parsed[0] == VehiclePosition(
        146023,
        "122",
        "Jasień PKM",
        54.3527,
        18.5498,
        45,
        31,
        180,
        datetime.fromisoformat("2026-11-13T19:53:57+00:00"),
    )
    assert (parsed[1].headsign, parsed[1].delay_seconds, parsed[1].speed_kmh) == ("", 0, 0)
    assert parse_vehicles({}) == []


def test_vehicles_endpoint_filters_by_line_ignoring_case_and_spaces(live_api) -> None:
    api = live_api(vehicles=lambda: VEHICLES)

    body = api.get(f"{PREFIX}/vehicles", params={"lines": " 122 , x9"}).json()

    assert [(v["line"], v["vehicle_id"], v["delay_seconds"]) for v in body] == [("122", 146023, 45)]
    assert body[0]["updated_at"] == "2026-11-13T19:53:57Z"
    assert api.get(f"{PREFIX}/vehicles", params={"lines": "6,122"}).json()[1]["line"] == "6"


def test_vehicles_endpoint_errors(live_api, api: TestClient) -> None:
    def failing() -> dict[str, Any]:
        raise LiveUnavailableError("timeout")

    broken = live_api(vehicles=failing)

    assert api.get(f"{PREFIX}/vehicles", params={"lines": "122"}).json()["error"]["code"] == "live_disabled"
    assert (
        broken.get(f"{PREFIX}/vehicles", params={"lines": "122"}).json()["error"]["code"]
        == "live_unavailable"
    )
    assert (
        broken.get(f"{PREFIX}/vehicles", params={"lines": ",,,"}).json()["error"]["code"] == "invalid_lines"
    )
    many = ",".join(str(n) for n in range(11))
    assert broken.get(f"{PREFIX}/vehicles", params={"lines": many}).json()["error"]["code"] == "invalid_lines"
    assert broken.get(f"{PREFIX}/vehicles").status_code == 422


def test_vehicle_positions_are_cached_for_a_few_seconds_and_errors_wrapped() -> None:
    now = [0.0]
    calls: list[int] = []

    def fetch() -> dict[str, Any]:
        calls.append(1)
        return VEHICLES

    client = ZtmLiveClient(fetch_vehicles=fetch, clock=lambda: now[0])
    client.vehicles()
    client.vehicles()
    assert len(calls) == 1
    now[0] = 5
    client.vehicles()
    assert len(calls) == 2

    def boom() -> dict[str, Any]:
        raise RuntimeError("boom")

    with pytest.raises(LiveUnavailableError, match="boom"):
        ZtmLiveClient(fetch_vehicles=boom).vehicles()

    def unavailable() -> dict[str, Any]:
        raise LiveUnavailableError("x")

    with pytest.raises(LiveUnavailableError):
        ZtmLiveClient(fetch_vehicles=unavailable).vehicles()


# --- wyjaśnienia --------------------------------------------------------------------------------------


def stop(i: int) -> StopRef:
    return StopRef(id=i, name=f"P{i}", lat=54.0, lon=18.0)


def variant(leave: str, arrive: str, labels: list[str], **leg: Any) -> VariantOut:
    ride = RideLegOut(
        line="122",
        route_id="122",
        kind="bus",
        headsign="X",
        board=stop(1),
        alight=stop(2),
        departs_at=datetime.fromisoformat(leave + "+01:00"),
        arrives_at=datetime.fromisoformat(arrive + "+01:00"),
        trip_id="t",
        service_date="20261113",
        **leg,
    )
    return VariantOut(
        leave_at=ride.departs_at,
        arrive_at=ride.arrives_at,
        duration_minutes=30,
        transfers=0,
        walk_minutes=0,
        labels=labels,
        legs=[WalkLegOut(from_name=None, to_name="P1", minutes=1, seconds=60), ride],
        notes=["Linia 122: +5 min wg Twojej reguły"],
    )


def test_explanations_describe_labels_delays_risks_and_rules() -> None:
    base = variant("2026-11-13T07:42:00", "2026-11-13T08:21:00", ["baseline"])
    later = variant(
        "2026-11-13T07:55:00",
        "2026-11-13T08:21:00",
        ["leave_later", "earliest_arrival", "fewest_transfers", "preferred"],
    )

    assert explain(base, base)[0] == "Najbliższy odjazd: wyjście o 07:42."
    lines = explain(later, base)
    assert "13 min później" in lines[0]
    assert "08:21" in lines[0]
    assert "Najwcześniejszy przyjazd spośród wariantów: 08:21." in lines
    assert "Bez przesiadek." in lines
    assert "Zawiera linię, którą preferujesz." in lines
    assert lines[-1] == "Linia 122: +5 min wg Twojej reguły"


def test_explanations_mention_delay_and_transfer_problems() -> None:
    delayed = variant(
        "2026-11-13T07:42:00", "2026-11-13T08:21:00", [], delay_seconds=300, transfer_at_risk=True
    )
    broken = variant("2026-11-13T07:42:00", "2026-11-13T08:21:00", [], transfer_missed=True)
    transfers = variant("2026-11-13T07:42:00", "2026-11-13T08:21:00", ["fewest_transfers"]).model_copy(
        update={"transfers": 2}
    )

    assert "opóźnienie +5 min (pomiar z pojazdu); przyjazd to prognoza" in " ".join(explain(delayed, None))
    assert "zagrożona" in " ".join(explain(delayed, None))
    assert "zerwana" in " ".join(explain(broken, None))
    assert "Najmniej przesiadek: 2." in explain(transfers, None)


def test_api_returns_explanations(api: TestClient) -> None:
    params = {"from_lat": 54.35, "from_lon": 18.64, "to_lat": 54.37, "to_lon": 18.61, **AT}

    [variant_out] = api.get(f"{PREFIX}/journeys", params=params).json()["variants"]

    assert "Najbliższy odjazd: wyjście o 10:06." in variant_out["explanation"]
    # Jedyny wariant: „najwcześniejszy spośród wariantów” nie ma sensu, więc go nie ma.
    assert not any("Najwcześniejszy przyjazd" in line for line in variant_out["explanation"])
