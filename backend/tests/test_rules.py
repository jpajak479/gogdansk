from datetime import datetime, time
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.services.journey_search import LABEL_PREFERRED, SearchResult, search_variants
from app.services.raptor import Journey, RideLeg, WalkLeg
from app.services.rules import Rule, RuleSet
from app.services.timetable import Timetable, Trip
from tests.conftest import CLIENT_A, CLIENT_B
from tests.helpers import DESTINATION, ORIGIN, trip, world

H = 3600
WARSAW = ZoneInfo("Europe/Warsaw")
PREFIX = "/api/v1"
HEADERS_A = {"X-Client-Id": CLIENT_A}
HEADERS_B = {"X-Client-Id": CLIENT_B}


def at(sec: int) -> datetime:
    """Poniedziałek 2026-11-16, godzina z `sec` od północy."""
    return datetime(2026, 11, 16, tzinfo=WARSAW).replace(hour=sec // 3600 % 24, minute=sec // 60 % 60)


def ruleset(*rules: Rule) -> RuleSet:
    return RuleSet(list(rules), line_of=lambda route_id: route_id, local_time=at)


# --- Rule.applies ---------------------------------------------------------------------------------


def test_rule_without_window_or_days_always_applies() -> None:
    assert Rule("penalty", "122", 5).applies(datetime(2026, 11, 16, 3, 0))


def test_rule_respects_days_of_the_week() -> None:
    weekdays = Rule("penalty", "122", 5, days=frozenset({1, 2, 3, 4, 5}))

    assert weekdays.applies(datetime(2026, 11, 16, 8, 0))  # poniedziałek
    assert not weekdays.applies(datetime(2026, 11, 14, 8, 0))  # sobota


def test_rule_respects_the_time_window_inclusively() -> None:
    morning = Rule("penalty", "122", 5, from_time=time(7), to_time=time(9))

    assert morning.applies(datetime(2026, 11, 16, 7, 0))
    assert morning.applies(datetime(2026, 11, 16, 9, 0))
    assert not morning.applies(datetime(2026, 11, 16, 9, 1))
    assert not morning.applies(datetime(2026, 11, 16, 6, 59))


def test_rule_window_can_cross_midnight() -> None:
    night = Rule("avoid", "N1", from_time=time(22), to_time=time(5))

    assert night.applies(datetime(2026, 11, 16, 23, 30))
    assert night.applies(datetime(2026, 11, 16, 4, 59))
    assert not night.applies(datetime(2026, 11, 16, 12, 0))


# --- RuleSet: przekształcenie rozkładu ----------------------------------------------------------------


COORDS = {1: ORIGIN, 3: DESTINATION}


def trips_of(tt: Timetable, route: str) -> list[Trip]:
    return [t for p in tt.patterns if p.route_id == route for t in p.trips]


def base_world() -> Timetable:
    return world(
        [
            trip("fast-1", [1, 3], [8 * H + 300, 8 * H + 2100], "122"),
            trip("fast-2", [1, 3], [18 * H + 300, 18 * H + 2100], "122"),
            trip("slow", [1, 3], [8 * H + 300, 8 * H + 2700], "6"),
        ],
        COORDS,
    )


def test_penalty_delays_arrivals_of_matching_trips_and_leaves_departures_alone() -> None:
    tt = base_world()

    changed = ruleset(Rule("penalty", "122", 10, note="korek")).timetable(tt)

    first = next(t for t in trips_of(changed, "122") if t.trip_id == "fast-1")
    assert first.arrivals == (8 * H + 300 + 600, 8 * H + 2100 + 600)
    assert first.departures == (8 * H + 300, 8 * H + 2100)
    assert (first.rule_seconds, first.rule_notes) == (600, ("Linia 122: +10 min wg Twojej reguły (korek)",))
    assert trips_of(changed, "6") == trips_of(tt, "6")  # inne linie bez zmian
    assert trips_of(tt, "122")[0].rule_seconds == 0  # oryginalny rozkład nietknięty


def test_penalty_follows_the_window_of_the_first_departure() -> None:
    rule = Rule("penalty", "122", 10, from_time=time(7), to_time=time(9))

    changed = ruleset(rule).timetable(base_world())

    seconds = {t.trip_id: t.rule_seconds for t in trips_of(changed, "122")}
    assert seconds == {"fast-1": 600, "fast-2": 0}


def test_avoid_removes_trips_unless_asked_to_keep_them() -> None:
    tt = base_world()
    avoid = ruleset(Rule("avoid", "122"))

    assert trips_of(avoid.timetable(tt), "122") == []
    assert len(trips_of(avoid.timetable(tt, include_avoid=False), "122")) == 2
    assert len(avoid.timetable(tt).patterns) == len(tt.patterns)  # indeksy wzorców się nie zmieniają
    assert avoid.has_avoid
    assert not ruleset(Rule("penalty", "122", 5)).has_avoid


def test_avoid_inside_a_window_removes_only_trips_in_that_window() -> None:
    rule = Rule("avoid", "122", from_time=time(7), to_time=time(9))

    changed = ruleset(rule).timetable(base_world())

    assert [t.trip_id for t in trips_of(changed, "122")] == ["fast-2"]


def test_preference_bonus_sums_matching_rides_and_describes_the_rule() -> None:
    leg = RideLeg("t", "6", 1, 3, 8 * H, 8 * H + 1800)
    journey = Journey((WalkLeg(None, 1, 0), leg, WalkLeg(3, None, 0)), 8 * H + 1800)

    bonus = ruleset(Rule("prefer", "6", 5), Rule("prefer", "6", 3, note="lubię")).preference_bonus(journey)

    assert bonus == (
        300,
        ("Linia 6: preferowana wg Twojej reguły", "Linia 6: preferowana wg Twojej reguły (lubię)"),
    )
    assert ruleset(Rule("prefer", "122", 5)).preference_bonus(journey) == (0, ())
    assert ruleset().preference_bonus(journey) == (0, ())


def test_empty_ruleset_is_falsy() -> None:
    assert not ruleset()
    assert ruleset(Rule("avoid", "1"))


# --- wyszukiwanie z regułami -----------------------------------------------------------------------


def two_lines() -> Timetable:
    return world(
        [
            trip("fast", [1, 3], [8 * H + 600, 8 * H + 2100], "122"),
            trip("slow", [1, 3], [8 * H + 300, 8 * H + 2700], "6"),
        ],
        COORDS,
    )


def search(tt: Timetable, *rules: Rule) -> SearchResult:
    return search_variants(tt, ORIGIN, DESTINATION, start=8 * H, rules=ruleset(*rules))


def lines_of(result: SearchResult) -> list[str]:
    return [v.journey.legs[1].route_id for v in result.variants]  # type: ignore[union-attr]


def test_penalty_can_make_a_slower_line_the_earliest_one() -> None:
    plain = search(two_lines())
    penalised = search(two_lines(), Rule("penalty", "122", 20))

    assert lines_of(plain)[0] == "122"
    first = penalised.variants[0]
    assert first.journey.legs[1].route_id == "6"  # type: ignore[union-attr]
    assert "earliest_arrival" in first.labels
    penalised_rides = [leg for leg in penalised.variants[-1].journey.legs if isinstance(leg, RideLeg)]
    assert [leg.rule_seconds for leg in penalised_rides] == [1200]
    assert any("122" in note for v in penalised.variants for note in v.notes)


def test_penalty_moves_the_reported_arrival_of_the_line() -> None:
    result = search(two_lines(), Rule("penalty", "122", 20))

    arrivals = {v.journey.legs[1].route_id: v.arrival_time for v in result.variants}  # type: ignore[union-attr]
    assert arrivals["122"] == 8 * H + 2100 + 1200


def test_avoid_removes_variants_with_that_line() -> None:
    result = search(two_lines(), Rule("avoid", "122"))

    assert lines_of(result) == ["6"]
    assert result.avoid_conflict is False


def test_avoid_falls_back_to_the_timetable_when_nothing_else_exists() -> None:
    tt = world([trip("only", [1, 3], [8 * H + 300, 8 * H + 2100], "122")], COORDS)

    result = search(tt, Rule("avoid", "122"))

    assert lines_of(result) == ["122"]
    assert result.avoid_conflict is True


def test_baseline_follows_the_penalised_timetable() -> None:
    result = search(two_lines(), Rule("penalty", "122", 20))

    baseline = [v for v in result.variants if "baseline" in v.labels]
    assert [v.journey.legs[1].route_id for v in baseline] == ["6"]  # type: ignore[union-attr]


def test_prefer_orders_a_slightly_slower_line_first_and_labels_it() -> None:
    tt = world(
        [
            trip("a", [1, 3], [8 * H + 300, 8 * H + 2100], "122"),
            trip(
                "b", [1, 3], [8 * H + 600, 8 * H + 2280], "6"
            ),  # później wyjście i późniejszy przyjazd (o 3 min)
        ],
        COORDS,
    )

    plain = search(tt)
    preferred = search(tt, Rule("prefer", "6", 5, note="wygodna"))

    assert lines_of(plain) == ["122", "6"]
    assert lines_of(preferred) == ["6", "122"]
    first = preferred.variants[0]
    assert LABEL_PREFERRED in first.labels
    assert "earliest_arrival" in first.labels
    assert first.arrival_time == 8 * H + 2280  # czas nadal prawdziwy, bonus tylko porządkuje
    assert first.notes == ("Linia 6: preferowana wg Twojej reguły (wygodna)",)


def test_prefer_does_not_invent_a_variant_that_was_not_found() -> None:
    result = search(two_lines(), Rule("prefer", "999", 30))

    assert LABEL_PREFERRED not in {label for v in result.variants for label in v.labels}


def test_a_penalty_that_breaks_every_connection_leaves_no_variant() -> None:
    tt = world(
        [
            trip("leg1", [1, 2], [8 * H + 300, 8 * H + 900], "122"),
            trip("leg2", [2, 3], [8 * H + 1100, 8 * H + 1800], "6"),
        ],
        {**COORDS, 2: (54.3600, 18.6250)},
    )

    assert search(tt, Rule("penalty", "122", 10)).variants == []


# --- API --------------------------------------------------------------------------------------------

ROUTE = {
    "name": "Dom → Politechnika",
    "origin": {"label": "Dworzec", "lat": 54.35, "lon": 18.64},
    "destination": {"label": "Politechnika", "lat": 54.37, "lon": 18.61},
}
RULE = {"kind": "penalty", "line": "10", "minutes": 10, "note": "korek"}
SEARCH = {"depart_at": "2026-11-13T10:00:00"}


def new_route(api: TestClient, headers: dict[str, str] = HEADERS_A) -> int:
    return int(api.post(f"{PREFIX}/routes", json=ROUTE, headers=headers).json()["id"])


def test_rule_crud_flow(api: TestClient) -> None:
    route_id = new_route(api)
    url = f"{PREFIX}/routes/{route_id}/rules"

    created = api.post(
        url, json={**RULE, "days": [5, 1], "from_time": "07:00", "to_time": "09:00"}, headers=HEADERS_A
    )
    assert created.status_code == 201
    body = created.json()
    assert (body["line"], body["days"], body["from_time"]) == ("10", [1, 5], "07:00")
    rule_id = body["id"]

    assert [r["id"] for r in api.get(url, headers=HEADERS_A).json()] == [rule_id]
    updated = api.put(f"{url}/{rule_id}", json={"kind": "avoid", "line": "t1"}, headers=HEADERS_A)
    assert updated.status_code == 200
    assert (updated.json()["kind"], updated.json()["line"], updated.json()["minutes"]) == ("avoid", "T1", 0)
    assert api.delete(f"{url}/{rule_id}", headers=HEADERS_A).status_code == 204
    assert api.get(url, headers=HEADERS_A).json() == []


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"minutes": 0}, "co najmniej 1 minuty"),
        ({"minutes": 61}, "less than or equal to 60"),
        ({"line": "za-dluga-linia"}, "pattern"),
        ({"from_time": "07:00"}, "obie godziny"),
        ({"from_time": "25:00", "to_time": "26:00"}, "pattern"),
        ({"days": [0]}, "Dni tygodnia"),
        ({"days": [1, 1]}, "Dni tygodnia"),
        ({"kind": "boost"}, "penalty"),
        ({"note": "x" * 121}, "120"),
    ],
)
def test_invalid_rules_are_rejected(api: TestClient, changes: dict[str, object], message: str) -> None:
    route_id = new_route(api)

    response = api.post(f"{PREFIX}/routes/{route_id}/rules", json={**RULE, **changes}, headers=HEADERS_A)

    assert response.status_code == 422
    assert message in response.text


def test_rules_are_isolated_per_client_and_per_route(api: TestClient) -> None:
    route_id = new_route(api)
    other_route = new_route(api)
    rule_id = api.post(f"{PREFIX}/routes/{route_id}/rules", json=RULE, headers=HEADERS_A).json()["id"]

    assert api.get(f"{PREFIX}/routes/{route_id}/rules", headers=HEADERS_B).status_code == 404
    assert (
        api.put(f"{PREFIX}/routes/{route_id}/rules/{rule_id}", json=RULE, headers=HEADERS_B).status_code
        == 404
    )
    assert api.delete(f"{PREFIX}/routes/{route_id}/rules/{rule_id}", headers=HEADERS_B).status_code == 404
    wrong_route = api.delete(f"{PREFIX}/routes/{other_route}/rules/{rule_id}", headers=HEADERS_A)
    assert wrong_route.status_code == 404
    assert wrong_route.json()["error"]["code"] == "rule_not_found"
    assert len(api.get(f"{PREFIX}/routes/{route_id}/rules", headers=HEADERS_A).json()) == 1


def test_number_of_rules_per_route_is_limited(api: TestClient) -> None:
    route_id = new_route(api)
    url = f"{PREFIX}/routes/{route_id}/rules"
    for _ in range(20):
        assert api.post(url, json=RULE, headers=HEADERS_A).status_code == 201

    response = api.post(url, json=RULE, headers=HEADERS_A)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "rule_limit"


def test_deleting_a_route_deletes_its_rules(api: TestClient) -> None:
    route_id = new_route(api)
    api.post(f"{PREFIX}/routes/{route_id}/rules", json=RULE, headers=HEADERS_A)

    assert api.delete(f"{PREFIX}/routes/{route_id}", headers=HEADERS_A).status_code == 204
    assert api.get(f"{PREFIX}/routes/{route_id}/rules", headers=HEADERS_A).status_code == 404


def test_penalty_rule_changes_the_saved_route_journeys(api: TestClient) -> None:
    route_id = new_route(api)
    api.post(f"{PREFIX}/routes/{route_id}/rules", json=RULE, headers=HEADERS_A)

    body = api.get(f"{PREFIX}/routes/{route_id}/journeys", params=SEARCH, headers=HEADERS_A).json()

    assert body["rules_applied"] == 1
    [variant] = body["variants"]
    assert variant["arrive_at"] == "2026-11-13T10:30:00+01:00"  # 10:20 z rozkładu + 10 min z reguły
    assert variant["source"] == "user_rule"
    assert variant["notes"] == ["Linia 10: +10 min wg Twojej reguły (korek)"]
    ride = next(leg for leg in variant["legs"] if leg["type"] == "ride")
    assert (ride["rule_minutes"], ride["arrival_source"], ride["source"]) == (10, "user_rule", "scheduled")


def test_rule_outside_its_window_changes_nothing(api: TestClient) -> None:
    route_id = new_route(api)
    morning = {**RULE, "from_time": "06:00", "to_time": "08:00"}
    api.post(f"{PREFIX}/routes/{route_id}/rules", json=morning, headers=HEADERS_A)

    [variant] = api.get(f"{PREFIX}/routes/{route_id}/journeys", params=SEARCH, headers=HEADERS_A).json()[
        "variants"
    ]

    assert variant["arrive_at"] == "2026-11-13T10:20:00+01:00"
    assert variant["notes"] == []
    assert variant["source"] == "scheduled"


def test_avoiding_the_only_line_keeps_the_variant_with_a_note(api: TestClient) -> None:
    route_id = new_route(api)
    api.post(f"{PREFIX}/routes/{route_id}/rules", json={"kind": "avoid", "line": "10"}, headers=HEADERS_A)

    body = api.get(f"{PREFIX}/routes/{route_id}/journeys", params=SEARCH, headers=HEADERS_A).json()

    assert len(body["variants"]) == 1
    assert "unikasz" in body["rules_note"]


def test_rides_expose_the_stops_along_the_way(api: TestClient) -> None:
    body = api.get(
        f"{PREFIX}/journeys",
        params={"from_lat": 54.35, "from_lon": 18.64, "to_lat": 54.37, "to_lon": 18.61, **SEARCH},
    ).json()

    ride = next(leg for leg in body["variants"][0]["legs"] if leg["type"] == "ride")
    assert [s["name"] for s in ride["path"]] == ["Dworzec 01", "Politechnika 01"]
    assert ride["path"][0]["at"] == "2026-11-13T10:06:00+01:00"
    assert ride["path"][-1]["at"] == "2026-11-13T10:20:00+01:00"
    assert {"lat", "lon", "id"} <= set(ride["path"][0])
