import io
import json
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.clients import ztm_live
from app.clients.ztm_live import LiveDeparture, LiveUnavailableError, ZtmLiveClient, parse_departures
from app.config import Settings
from app.main import create_app
from app.schemas.api import RideLegOut, StopRef, VariantOut, WalkLegOut
from app.services.live_overlay import apply_live
from tests.conftest import CLIENT_A

WARSAW_OFFSET = "+01:00"
NOW = datetime.fromisoformat("2026-11-13T10:00:00+01:00")


def departure_item(**overrides: Any) -> dict[str, Any]:
    """Odjazd w formacie API ZTM (czasy z „Z” są w UTC; 09:06Z to 10:06 w Warszawie)."""
    item = {
        "id": "T11R10",
        "delayInSeconds": 120,
        "estimatedTime": "2026-11-13T09:08:00Z",
        "headsign": "Politechnika",
        "routeId": 10,
        "routeShortName": "10",
        "scheduledTripStartTime": "2026-11-13T09:06:00Z",
        "tripId": 11,
        "status": "REALTIME",
        "theoreticalTime": "2026-11-13T09:06:00Z",
    }
    item.update(overrides)
    return item


def live_for(*items: dict[str, Any]) -> dict[str, Any]:
    return {"departures": list(items)}


# --- parsowanie i klient -------------------------------------------------------------------------


def test_parse_converts_utc_start_to_warsaw_time() -> None:
    [parsed] = parse_departures(live_for(departure_item()))

    assert parsed == LiveDeparture("10", 11, "20261113", 10 * 3600 + 6 * 60, 120, True)


def test_parse_handles_date_change_in_local_time() -> None:
    [parsed] = parse_departures(live_for(departure_item(scheduledTripStartTime="2026-11-13T23:30:00Z")))

    assert (parsed.start_date, parsed.start_sec) == ("20261114", 30 * 60)


def test_parse_marks_scheduled_entries_and_missing_delay() -> None:
    [parsed] = parse_departures(live_for(departure_item(status="SCHEDULED", delayInSeconds=None)))

    assert parsed.realtime is False
    assert parsed.delay_seconds == 0


def test_parse_skips_broken_entries_but_keeps_the_rest() -> None:
    broken = {"routeId": 10}
    bad_time = departure_item(scheduledTripStartTime="jutro")

    parsed = parse_departures(live_for(broken, bad_time, departure_item()))

    assert len(parsed) == 1


def test_parse_without_departures_gives_nothing() -> None:
    assert parse_departures({}) == []


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def test_client_caches_per_stop_until_ttl_expires() -> None:
    clock, calls = Clock(), []

    def fetch(stop_id: int) -> dict[str, Any]:
        calls.append(stop_id)
        return live_for(departure_item())

    client = ZtmLiveClient(fetch=fetch, ttl_s=15, clock=clock)
    client.departures(1)
    client.departures(1)
    client.departures(2)
    assert calls == [1, 2]

    clock.now = 16
    client.departures(1)
    assert calls == [1, 2, 1]


def test_client_wraps_unexpected_errors() -> None:
    def fetch(stop_id: int) -> dict[str, Any]:
        raise RuntimeError("boom")

    with pytest.raises(LiveUnavailableError, match="boom"):
        ZtmLiveClient(fetch=fetch).departures(1)


def test_client_remembers_failures_briefly_and_then_retries() -> None:
    attempts: list[int] = []
    now = [100.0]
    healthy = [False]

    def fetch(stop_id: int) -> dict[str, Any]:
        attempts.append(stop_id)
        if not healthy[0]:
            raise LiveUnavailableError("timeout")
        return {"departures": []}

    client = ZtmLiveClient(fetch=fetch, clock=lambda: now[0], failure_ttl_s=20)
    with pytest.raises(LiveUnavailableError, match="timeout"):
        client.departures(1)
    now[0] += 19  # w oknie awarii: bez kolejnego czekania na timeout
    with pytest.raises(LiveUnavailableError, match="niedawno"):
        client.departures(1)
    assert attempts == [1]

    healthy[0] = True
    now[0] += 2  # okno minęło: próbujemy ponownie i po sukcesie zapominamy o awarii
    assert client.departures(1) == []
    assert attempts == [1, 1]


def test_vehicle_failures_are_remembered_briefly() -> None:
    calls: list[int] = []
    now = [0.0]

    def fetch_vehicles() -> dict[str, Any]:
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("timeout")
        return {"vehicles": []}

    client = ZtmLiveClient(
        fetch=lambda _: {}, fetch_vehicles=fetch_vehicles, clock=lambda: now[0], failure_ttl_s=20
    )
    with pytest.raises(LiveUnavailableError, match="timeout"):
        client.vehicles()
    with pytest.raises(LiveUnavailableError, match="niedawno"):
        client.vehicles()
    now[0] = 25
    assert client.vehicles() == []
    assert len(calls) == 2


def test_many_isolates_failures_per_stop() -> None:
    def fetch(stop_id: int) -> dict[str, Any]:
        if stop_id == 2:
            raise LiveUnavailableError("x")
        return live_for(departure_item())

    result = ZtmLiveClient(fetch=fetch).many([1, 2, 1])

    assert set(result) == {1, 2}
    assert result[1]
    assert result[2] is None


def test_many_with_no_stops_is_empty() -> None:
    assert ZtmLiveClient(fetch=lambda _: {}).many([]) == {}


def test_http_fetch_reads_json_and_sends_user_agent(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Any] = {}

    def fake_urlopen(request: urllib.request.Request, timeout: int) -> io.BytesIO:
        seen["url"] = request.full_url
        seen["agent"] = request.get_header("User-agent")
        seen["timeout"] = timeout
        return io.BytesIO(json.dumps(live_for(departure_item())).encode())

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    payload = ztm_live._http_fetch(116)

    assert payload["departures"][0]["routeId"] == 10
    assert seen == {
        "url": "https://ckan2.multimediagdansk.pl/departures?stopId=116",
        "agent": ztm_live.USER_AGENT,
        "timeout": ztm_live.TIMEOUT_S,
    }


@pytest.mark.parametrize(
    "failure",
    [urllib.error.URLError("brak sieci"), TimeoutError("za długo"), ValueError("zły JSON")],
)
def test_http_fetch_reports_network_and_json_failures(
    monkeypatch: pytest.MonkeyPatch, failure: Exception
) -> None:
    def failing(request: urllib.request.Request, timeout: int) -> io.BytesIO:
        raise failure

    monkeypatch.setattr(urllib.request, "urlopen", failing)

    with pytest.raises(LiveUnavailableError):
        ztm_live._http_fetch(1)


def test_http_fetch_rejects_non_object_json(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(urllib.request, "urlopen", lambda request, timeout: io.BytesIO(b"[1, 2]"))

    with pytest.raises(LiveUnavailableError, match="Nieoczekiwana"):
        ztm_live._http_fetch(1)


def test_http_fetch_rejects_invalid_json(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(urllib.request, "urlopen", lambda request, timeout: io.BytesIO(b"<html>"))

    with pytest.raises(LiveUnavailableError):
        ztm_live._http_fetch(1)


# --- nakładka na warianty ------------------------------------------------------------------------


def stop(stop_id: int) -> StopRef:
    return StopRef(id=stop_id, name=f"Przystanek {stop_id}", lat=54.0, lon=18.0)


def ride(
    trip_id: str = "10202611131006_11_10-01",
    route_id: str = "10",
    board: int = 1,
    departs: str = "2026-11-13T10:06:00",
    arrives: str = "2026-11-13T10:20:00",
) -> RideLegOut:
    return RideLegOut(
        line=route_id,
        route_id=route_id,
        kind="bus",
        headsign="Politechnika",
        board=stop(board),
        alight=stop(board + 1),
        departs_at=datetime.fromisoformat(departs + WARSAW_OFFSET),
        arrives_at=datetime.fromisoformat(arrives + WARSAW_OFFSET),
        trip_id=trip_id,
        service_date="20261113",
    )


def variant(*legs: RideLegOut | WalkLegOut) -> VariantOut:
    rides = [leg for leg in legs if isinstance(leg, RideLegOut)]
    leave = rides[0].departs_at
    arrive = rides[-1].arrives_at
    return VariantOut(
        leave_at=leave,
        arrive_at=arrive,
        duration_minutes=round((arrive - leave).total_seconds() / 60),
        transfers=len(rides) - 1,
        walk_minutes=0,
        labels=[],
        legs=list(legs),
    )


def client_with(*items: dict[str, Any]) -> ZtmLiveClient:
    return ZtmLiveClient(fetch=lambda _: live_for(*items))


def test_delay_moves_departure_and_marks_arrival_as_an_estimate() -> None:
    [shifted], result = apply_live([variant(ride())], client_with(departure_item()), NOW)

    leg = shifted.legs[0]
    assert isinstance(leg, RideLegOut)
    assert leg.departs_at.isoformat() == "2026-11-13T10:08:00+01:00"
    assert leg.arrives_at.isoformat() == "2026-11-13T10:22:00+01:00"
    assert (leg.source, leg.arrival_source, leg.delay_seconds) == ("realtime", "estimated", 120)
    assert shifted.leave_at.isoformat() == "2026-11-13T10:08:00+01:00"
    assert shifted.arrive_at.isoformat() == "2026-11-13T10:22:00+01:00"
    assert shifted.duration_minutes == 14
    assert shifted.source == "realtime"
    assert result.used is True
    assert "Dane na żywo dla 1 odcinka (pomiar z pojazdu)" in result.note
    assert "prognoza" in result.note


def test_duration_after_live_delays_is_rounded_up_like_the_timetable() -> None:
    second = ride(
        "20202611131030_5_20-01", "20", board=5, departs="2026-11-13T10:30:00", arrives="2026-11-13T10:50:00"
    )
    second_live = departure_item(
        routeId=20, tripId=5, scheduledTripStartTime="2026-11-13T09:30:00Z", delayInSeconds=150
    )

    [shifted], _ = apply_live([variant(ride(), second)], client_with(departure_item(), second_live), NOW)

    # Wyjście 10:08, przyjazd 10:52:30: zegary pokazują 10:08 → 10:52, więc czas to 44 min (nie 45).
    assert shifted.duration_minutes == 44


def test_zero_delay_is_a_measurement_not_an_estimate() -> None:
    [same], result = apply_live([variant(ride())], client_with(departure_item(delayInSeconds=0)), NOW)

    leg = same.legs[0]
    assert isinstance(leg, RideLegOut)
    assert (leg.source, leg.arrival_source, leg.delay_seconds) == ("realtime", "scheduled", 0)
    assert result.used


def test_scheduled_only_entries_are_not_treated_as_measurements() -> None:
    original = variant(ride())

    [unchanged], result = apply_live([original], client_with(departure_item(status="SCHEDULED")), NOW)

    assert unchanged == original
    assert result.used is False
    assert "brak pomiaru" in result.note


def test_no_matching_trip_leaves_the_variant_untouched() -> None:
    original = variant(ride())
    other_trip = departure_item(tripId=99)

    [unchanged], result = apply_live([original], client_with(other_trip), NOW)

    assert unchanged == original
    assert result.used is False


def test_trip_ids_in_unknown_format_are_never_matched() -> None:
    original = variant(ride(trip_id="nietypowy-kurs"))

    [unchanged], result = apply_live([original], client_with(departure_item()), NOW)

    assert unchanged == original
    assert result.used is False


def test_trip_must_match_line_number_date_and_start_time() -> None:
    original = variant(ride())
    wrong_line = departure_item(routeId=20)
    wrong_start = departure_item(scheduledTripStartTime="2026-11-13T09:07:00Z")
    wrong_day = departure_item(scheduledTripStartTime="2026-11-14T09:06:00Z")

    for item in (wrong_line, wrong_start, wrong_day):
        [unchanged], result = apply_live([original], client_with(item), NOW)
        assert unchanged == original
        assert result.used is False


def test_unavailable_live_data_is_reported_and_times_stay_scheduled() -> None:
    def failing(stop_id: int) -> dict[str, Any]:
        raise LiveUnavailableError("timeout")

    original = variant(ride())

    [unchanged], result = apply_live([original], ZtmLiveClient(fetch=failing), NOW)

    assert unchanged == original
    assert result.used is False
    assert "niedostępne" in result.note


def test_partial_failure_still_uses_what_is_available() -> None:
    def fetch(stop_id: int) -> dict[str, Any]:
        if stop_id == 3:
            raise LiveUnavailableError("x")
        return live_for(departure_item())

    first = ride()
    second = ride(
        trip_id="10202611131100_12_10-01",
        board=3,
        departs="2026-11-13T11:05:00",
        arrives="2026-11-13T11:30:00",
    )

    [result_variant], result = apply_live([variant(first, second)], ZtmLiveClient(fetch=fetch), NOW)

    assert result.used
    assert [leg.source for leg in result_variant.legs if isinstance(leg, RideLegOut)] == [
        "realtime",
        "scheduled",
    ]


def test_far_away_departures_skip_live_data_without_calling_the_api() -> None:
    calls: list[int] = []

    def fetch(stop_id: int) -> dict[str, Any]:
        calls.append(stop_id)
        return live_for()

    original = variant(ride(departs="2026-11-16T08:00:00", arrives="2026-11-16T08:30:00"))

    [unchanged], result = apply_live([original], ZtmLiveClient(fetch=fetch), NOW)

    assert unchanged == original
    assert calls == []
    assert "najbliższych 1,5 godziny" in result.note


def test_no_variants_means_no_live_request() -> None:
    result_variants, result = apply_live(
        [], ZtmLiveClient(fetch=lambda _: pytest.fail("nie powinno wołać")), NOW
    )

    assert result_variants == []
    assert result.used is False


def test_delayed_first_vehicle_flags_a_tight_transfer() -> None:
    first = ride(board=1, departs="2026-11-13T10:06:00", arrives="2026-11-13T10:20:00")
    second = ride(
        trip_id="10202611131023_12_10-01",
        board=3,
        departs="2026-11-13T10:23:00",
        arrives="2026-11-13T10:40:00",
    )

    [result_variant], _ = apply_live(
        [variant(first, second)], client_with(departure_item(delayInSeconds=180)), NOW
    )

    late, connection = result_variant.legs
    assert isinstance(late, RideLegOut)
    assert isinstance(connection, RideLegOut)
    assert late.arrives_at.isoformat() == "2026-11-13T10:23:00+01:00"
    assert connection.transfer_at_risk is True
    assert late.transfer_at_risk is False


def test_comfortable_transfer_is_not_flagged_and_walking_time_counts() -> None:
    first = ride(board=1, departs="2026-11-13T10:06:00", arrives="2026-11-13T10:20:00")
    second = ride(
        trip_id="10202611131030_12_10-01",
        board=3,
        departs="2026-11-13T10:30:00",
        arrives="2026-11-13T10:50:00",
    )
    walk = WalkLegOut(from_name="A", to_name="B", minutes=2, seconds=120)

    [roomy], _ = apply_live(
        [variant(first, walk, second)], client_with(departure_item(delayInSeconds=60)), NOW
    )
    assert [getattr(leg, "transfer_at_risk", False) for leg in roomy.legs] == [False, False, False]

    far_walk = WalkLegOut(from_name="A", to_name="B", minutes=9, seconds=540)
    [tight], _ = apply_live(
        [variant(first, far_walk, second)], client_with(departure_item(delayInSeconds=60)), NOW
    )
    assert tight.legs[2].transfer_at_risk is True  # type: ignore[union-attr]


# --- API z danymi na żywo ------------------------------------------------------------------------

SEARCH = {
    "from_lat": 54.35,
    "from_lon": 18.64,
    "to_lat": 54.37,
    "to_lon": 18.61,
    "depart_at": "2026-11-13T10:00:00",
}


@pytest.fixture
def live_api(tmp_path: Path, timetable_db: Path):
    created: list[TestClient] = []

    def make(fetch: Any) -> TestClient:
        settings = Settings(database_url=f"sqlite:///{tmp_path / 'u.sqlite'}", timetable_db_path=timetable_db)
        app = create_app(settings, clock=lambda: NOW, live_client=ZtmLiveClient(fetch=fetch))
        created.append(TestClient(app))
        return created[-1]

    yield make
    for client in created:
        client.app.state.db.dispose()  # type: ignore[attr-defined]


def test_api_applies_live_delay_to_the_variant(live_api) -> None:
    api = live_api(lambda stop_id: live_for(departure_item()) if stop_id == 1 else live_for())

    body = api.get("/api/v1/journeys", params=SEARCH).json()

    assert body["live"] is True
    assert "Dane na żywo dla 1 odcinka" in body["live_note"]
    [variant] = body["variants"]
    assert variant["leave_at"] == "2026-11-13T10:08:00+01:00"
    assert variant["source"] == "realtime"
    ride = next(leg for leg in variant["legs"] if leg["type"] == "ride")
    assert (ride["source"], ride["arrival_source"], ride["delay_seconds"]) == ("realtime", "estimated", 120)


def test_api_falls_back_to_the_timetable_when_live_data_fails(live_api) -> None:
    def failing(stop_id: int) -> dict[str, Any]:
        raise LiveUnavailableError("timeout")

    body = live_api(failing).get("/api/v1/journeys", params=SEARCH).json()

    assert body["live"] is False
    assert "niedostępne" in body["live_note"]
    assert body["variants"][0]["leave_at"] == "2026-11-13T10:06:00+01:00"


def test_api_applies_live_data_to_saved_routes_too(live_api) -> None:
    api = live_api(lambda stop_id: live_for(departure_item()))
    headers = {"X-Client-Id": CLIENT_A}
    route = {
        "name": "Trasa",
        "origin": {"label": "Dworzec", "lat": 54.35, "lon": 18.64},
        "destination": {"label": "Politechnika", "lat": 54.37, "lon": 18.61},
    }
    route_id = api.post("/api/v1/routes", json=route, headers=headers).json()["id"]

    body = api.get(f"/api/v1/routes/{route_id}/journeys", headers=headers).json()

    assert body["live"] is True


def test_live_data_is_off_without_a_client_and_in_plain_settings(api: TestClient) -> None:
    body = api.get("/api/v1/journeys", params=SEARCH).json()

    assert body["live"] is False
    assert "wyłączone" in body["live_note"]


@pytest.mark.parametrize(("value", "expected"), [("0", False), ("off", False), ("1", True), ("tak", True)])
def test_live_data_can_be_switched_off_by_environment(
    monkeypatch: pytest.MonkeyPatch, value: str, expected: bool
) -> None:
    monkeypatch.setenv("LIVE_DATA", value)

    assert Settings.from_env().live_enabled is expected


def test_live_data_is_on_by_default_in_the_environment_config(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LIVE_DATA", raising=False)

    assert Settings.from_env().live_enabled is True
    assert Settings().live_enabled is False


def test_live_overlay_and_explain_handle_dst_spring_forward() -> None:
    from zoneinfo import ZoneInfo

    from app.services.explain import explain

    warsaw = ZoneInfo("Europe/Warsaw")
    # Zmiana czasu 29.03.2026: po 01:59+01:00 od razu jest 03:00+02:00.
    # Odjazd o 01:55+01:00 opóźniony o 10 min musi wylądować o 03:05+02:00 (03:09 przyjazd).
    leg1 = RideLegOut(
        line="N1",
        route_id="10",
        kind="bus",
        headsign="Osowa",
        board=stop(1),
        alight=stop(2),
        departs_at=datetime(2026, 3, 29, 1, 55, tzinfo=warsaw),
        arrives_at=datetime(2026, 3, 29, 1, 59, tzinfo=warsaw),
        trip_id="10202603290155_11_10-01",
        service_date="20260329",
    )
    # Drugi kurs o 03:08+02:00 (minutę PRZED 03:09+02:00 po opóźnieniu!) musi zostać oznaczony jako zerwany.
    leg2 = RideLegOut(
        line="N2",
        route_id="20",
        kind="bus",
        headsign="Wrzeszcz",
        board=stop(2),
        alight=stop(3),
        departs_at=datetime(2026, 3, 29, 3, 8, tzinfo=warsaw),
        arrives_at=datetime(2026, 3, 29, 3, 20, tzinfo=warsaw),
        trip_id="20202603290308_12_20-01",
        service_date="20260329",
    )
    v_transfer = VariantOut(
        leave_at=leg1.departs_at,
        arrive_at=leg2.arrives_at,
        duration_minutes=25,
        transfers=1,
        walk_minutes=0,
        labels=[],
        legs=[leg1, leg2],
    )
    # `now` = 01:30+01:00; odjazd 03:10+02:00 jest 40 min później (w horyzoncie 90 min).
    leg_after_dst = RideLegOut(
        line="N1",
        route_id="10",
        kind="bus",
        headsign="Osowa",
        board=stop(4),
        alight=stop(5),
        departs_at=datetime(2026, 3, 29, 3, 10, tzinfo=warsaw),
        arrives_at=datetime(2026, 3, 29, 3, 25, tzinfo=warsaw),
        trip_id="10202603290310_13_10-01",
        service_date="20260329",
    )
    v_later = VariantOut(
        leave_at=datetime(2026, 3, 29, 3, 10, tzinfo=warsaw),
        arrive_at=datetime(2026, 3, 29, 3, 25, tzinfo=warsaw),
        duration_minutes=15,
        transfers=0,
        walk_minutes=0,
        labels=["leave_later"],
        legs=[leg_after_dst],
    )

    dst_live_item = departure_item(
        routeId=10,
        tripId=11,
        delayInSeconds=600,
        scheduledTripStartTime="2026-03-29T00:55:00Z",  # 01:55+01:00
    )
    dst_later_item = departure_item(
        routeId=10,
        tripId=13,
        delayInSeconds=60,
        scheduledTripStartTime="2026-03-29T01:10:00Z",  # 03:10+02:00 (40 min po 01:30+01!)
    )
    [out_transfer], _ = apply_live(
        [v_transfer],
        client_with(dst_live_item),
        datetime(2026, 3, 29, 1, 50, tzinfo=warsaw),
    )
    shifted_leg1 = out_transfer.legs[0]
    shifted_leg2 = out_transfer.legs[1]
    assert isinstance(shifted_leg1, RideLegOut)
    assert isinstance(shifted_leg2, RideLegOut)
    assert shifted_leg1.departs_at.isoformat() == "2026-03-29T03:05:00+02:00"
    assert shifted_leg1.arrives_at.isoformat() == "2026-03-29T03:09:00+02:00"
    assert shifted_leg2.transfer_missed is True

    # 01:30+01:00 -> 03:10+02:00 to 40 min rzeczywistego czasu (w horyzoncie 90 min).
    [out_later], result_later = apply_live(
        [v_later],
        client_with(dst_later_item),
        datetime(2026, 3, 29, 1, 30, tzinfo=warsaw),
    )
    assert result_later.used is True
    assert out_later.leave_at.isoformat() == "2026-03-29T03:11:00+02:00"

    # explain(): różnica między 01:50+01:00 a 03:10+02:00 to 20 min, nie 80 min.
    base = v_transfer.model_copy(update={"leave_at": datetime(2026, 3, 29, 1, 50, tzinfo=warsaw)})
    lines = explain(v_later, base)
    assert any("o 20 min później" in line for line in lines)
