import pytest

from app.services.journey_search import (
    LABEL_BASELINE,
    LABEL_EARLIEST,
    LABEL_FEWEST_TRANSFERS,
    LABEL_LEAVE_LATER,
    NoStopsNearbyError,
    _collapse_transfer_points,
    merge_walks,
    pareto_front,
    search_variants,
    stops_within,
)
from app.services.raptor import Journey, RideLeg, WalkLeg
from tests.helpers import DESTINATION, ORIGIN, trip, world

H = 3600
COORDS = {1: ORIGIN, 3: DESTINATION, 2: (54.3600, 18.6250)}


def labels(result_variant) -> set[str]:
    return set(result_variant.labels)


def test_later_departure_with_the_same_arrival_is_offered_next_to_the_baseline() -> None:
    tt = world(
        [
            trip("slow", [1, 3], [8 * H, 9 * H], "A"),
            trip("fast", [1, 3], [8 * H + 1200, 9 * H], "B"),
            trip("outside-window", [1, 3], [8 * H + 3000, 9 * H + 1800], "C"),
        ],
        COORDS,
    )

    result = search_variants(tt, ORIGIN, DESTINATION, start=8 * H - 300)

    by_trip = {v.journey.legs[1].trip_id: v for v in result.variants}  # type: ignore[union-attr]
    assert set(by_trip) == {"slow", "fast"}
    assert LABEL_BASELINE in labels(by_trip["slow"])
    assert LABEL_LEAVE_LATER in labels(by_trip["fast"])
    assert LABEL_LEAVE_LATER not in labels(by_trip["slow"])
    assert by_trip["fast"].leave_time - by_trip["slow"].leave_time == 1200
    assert by_trip["fast"].arrival_time == by_trip["slow"].arrival_time == 9 * H


def test_dominated_baseline_is_still_listed_but_other_dominated_journeys_are_not() -> None:
    tt = world(
        [
            trip("early", [1, 3], [8 * H, 9 * H], "A"),
            trip("late-same-arrival", [1, 3], [8 * H + 600, 9 * H], "B"),
            trip("leaves-earlier-arrives-later", [1, 3], [8 * H - 120, 9 * H + 600], "C"),
        ],
        COORDS,
    )

    result = search_variants(tt, ORIGIN, DESTINATION, start=8 * H - 300)

    ids = [v.journey.legs[1].trip_id for v in result.variants]  # type: ignore[union-attr]
    assert "early" in ids  # bazowy, choć zdominowany przez późniejszy kurs o tym samym przyjeździe
    assert "late-same-arrival" in ids
    # Wyjście wcześniej i dojazd później niż inny kurs: gorszy w obu kryteriach, więc odpada.
    assert "leaves-earlier-arrives-later" not in ids


def test_pareto_keeps_a_direct_slow_option_next_to_a_fast_option_with_a_transfer() -> None:
    tt = world(
        [
            trip("direct", [1, 3], [8 * H + 300, 9 * H + 1800], "D"),
            trip("leg1", [1, 2], [8 * H + 300, 8 * H + 900], "X"),
            trip("leg2", [2, 3], [8 * H + 1200, 8 * H + 3000], "Y"),
        ],
        COORDS,
    )

    result = search_variants(tt, ORIGIN, DESTINATION, start=8 * H)

    by_transfers = {v.transfers: v for v in result.variants}
    assert set(by_transfers) == {0, 1}
    assert LABEL_FEWEST_TRANSFERS in labels(by_transfers[0])
    assert LABEL_EARLIEST in labels(by_transfers[1])
    assert by_transfers[1].arrival_time < by_transfers[0].arrival_time


def test_single_variant_gets_no_comparative_labels() -> None:
    tt = world([trip("only", [1, 3], [8 * H + 300, 9 * H], "A")], COORDS)

    [only] = search_variants(tt, ORIGIN, DESTINATION, start=8 * H).variants

    assert labels(only) == {LABEL_BASELINE}


def test_fewest_transfers_needs_a_different_number_of_transfers() -> None:
    tt = world(
        [
            trip("a", [1, 3], [8 * H, 9 * H], "A"),
            trip("b", [1, 3], [8 * H + 600, 9 * H + 600], "B"),
        ],
        COORDS,
    )

    result = search_variants(tt, ORIGIN, DESTINATION, start=8 * H - 60)

    assert len(result.variants) == 2  # żaden nie dominuje: późniejsze wyjście, ale późniejszy przyjazd
    assert not any(LABEL_FEWEST_TRANSFERS in labels(v) for v in result.variants)
    assert sum(LABEL_EARLIEST in labels(v) for v in result.variants) == 1


def test_variants_are_sorted_by_arrival_then_by_later_departure_first() -> None:
    tt = world(
        [
            trip("a", [1, 3], [8 * H, 9 * H + 600], "A"),
            trip("b", [1, 3], [8 * H + 600, 9 * H], "B"),
        ],
        COORDS,
    )

    result = search_variants(tt, ORIGIN, DESTINATION, start=8 * H - 60)

    arrivals = [v.arrival_time for v in result.variants]
    assert arrivals == sorted(arrivals)


def test_at_most_max_variants_are_returned_and_baseline_survives() -> None:
    # Każdy kurs to osobna linia: kursy jednego wzorca nie mogą się wyprzedzać (założenie RAPTOR).
    trips = [trip(f"t{i}", [1, 3], [8 * H + i * 120, 9 * H + i * 30], f"L{i}") for i in range(10)]
    tt = world(trips, COORDS)

    result = search_variants(tt, ORIGIN, DESTINATION, start=8 * H - 60, max_variants=2)

    assert len(result.variants) == 2
    assert any(LABEL_BASELINE in v.labels for v in result.variants)


def test_journeys_after_the_widest_window_are_not_returned() -> None:
    tt = world([trip("late", [1, 3], [14 * H, 15 * H])], COORDS)

    result = search_variants(tt, ORIGIN, DESTINATION, start=8 * H, window=1800)

    assert result.variants == []


def test_runs_are_bucketed_by_minute() -> None:
    tt = world([trip(f"t{i}", [1, 3], [8 * H + i * 10, 9 * H + i]) for i in range(30)], COORDS)

    result = search_variants(tt, ORIGIN, DESTINATION, start=8 * H - 60)

    assert result.runs <= 6  # 300 s odjazdów mieści się w kilku minutach, nie w 30 uruchomieniach


def test_walk_only_estimate_is_reported_for_short_distances_only() -> None:
    near = (54.3510, 18.6400)  # ok. 111 m od startu
    tt = world([trip("a", [1, 3], [8 * H, 9 * H])], {1: ORIGIN, 3: DESTINATION})

    close = search_variants(tt, ORIGIN, DESTINATION, start=8 * H - 60)
    assert close.walk_only_seconds is None  # trasa ok. 2,5 km, powyżej 40 min pieszo? sprawdzone niżej

    tt2 = world([trip("a", [1, 3], [8 * H, 8 * H + 300])], {1: ORIGIN, 3: near})
    short = search_variants(tt2, ORIGIN, near, start=8 * H - 60)
    assert short.walk_only_seconds is not None
    assert 100 <= short.walk_only_seconds <= 130


def test_no_stops_near_the_origin_or_destination_is_an_error() -> None:
    tt = world([trip("a", [1, 3], [8 * H, 9 * H])], COORDS)

    with pytest.raises(NoStopsNearbyError) as origin_error:
        search_variants(tt, (54.50, 18.90), DESTINATION, start=8 * H)
    with pytest.raises(NoStopsNearbyError) as destination_error:
        search_variants(tt, ORIGIN, (54.50, 18.90), start=8 * H)

    assert origin_error.value.which == "origin"
    assert destination_error.value.which == "destination"


def test_search_radius_widens_when_nothing_is_within_600_m() -> None:
    tt = world([trip("a", [1, 3], [8 * H, 9 * H])], COORDS)
    point = (54.3500, 18.6500)  # ok. 650 m od przystanku 1

    assert stops_within(tt, *point, 600) == {}
    result = search_variants(tt, point, DESTINATION, start=8 * H - 900)

    assert result.origin_stops == 1
    assert result.variants


def test_stops_without_service_are_ignored() -> None:
    tt = world([trip("a", [1, 3], [8 * H, 9 * H])], {**COORDS, 4: (54.3500, 18.6401)})

    assert set(stops_within(tt, *ORIGIN, 600)) == {1, 3} - {3} | {1}


def make_journey(leave: int, arrival: int, rides: int = 1) -> Journey:
    legs: list[WalkLeg | RideLeg] = [WalkLeg(None, 1, 0)]
    for index in range(rides):
        legs.append(RideLeg(f"t{leave}-{index}", "R", 1, 3, leave + index, arrival - (rides - 1 - index)))
    legs.append(WalkLeg(3, None, 0))
    return Journey(tuple(legs), arrival)


def test_pareto_front_drops_only_strictly_dominated_journeys() -> None:
    best = make_journey(leave=1000, arrival=2000, rides=2)
    same_arrival_earlier_leave = make_journey(leave=900, arrival=2000, rides=2)
    later_arrival = make_journey(leave=1000, arrival=2100, rides=2)
    fewer_transfers_but_slower = make_journey(leave=800, arrival=2500, rides=1)
    more_transfers_faster = make_journey(leave=1100, arrival=1900, rides=3)

    front = pareto_front(
        [best, same_arrival_earlier_leave, later_arrival, fewer_transfers_but_slower, more_transfers_faster]
    )

    assert set(front) == {best, fewer_transfers_but_slower, more_transfers_faster}


def test_journey_equal_in_every_criterion_is_not_dominated() -> None:
    a = make_journey(1000, 2000)
    b = make_journey(1000, 2000)

    assert len(pareto_front([a, b])) == 2


def test_variant_reports_duration_from_leaving_home_to_arrival() -> None:
    tt = world([trip("a", [1, 3], [8 * H, 9 * H])], COORDS)

    [variant] = search_variants(tt, ORIGIN, DESTINATION, start=8 * H - 60).variants

    assert variant.duration == variant.arrival_time - variant.leave_time == H


def test_pattern_that_forbids_boarding_at_the_start_gives_nothing() -> None:
    tt = world([trip("a", [1, 3], [8 * H, 9 * H], board=[False, True])], COORDS)

    assert search_variants(tt, ORIGIN, DESTINATION, start=8 * H - 60).variants == []


def test_no_baseline_label_when_the_best_option_leaves_after_the_window() -> None:
    tt = world(
        [
            trip("direct-slow", [1, 3], [8 * H, 9 * H + 1800], "A"),
            trip("first-leg", [1, 2], [8 * H + 1800, 8 * H + 3000], "X"),
            trip("second-leg", [2, 3], [8 * H + 3300, 9 * H], "Y"),
        ],
        COORDS,
    )

    result = search_variants(tt, ORIGIN, DESTINATION, start=8 * H - 300, window=1800)

    [variant] = result.variants
    assert variant.journey.legs[1].trip_id == "direct-slow"  # type: ignore[union-attr]
    assert LABEL_BASELINE not in variant.labels
    assert result.window == 1800


def test_window_is_widened_when_nothing_leaves_inside_it() -> None:
    tt = world([trip("later", [1, 3], [8 * H + 3000, 9 * H + 3000])], COORDS)

    result = search_variants(tt, ORIGIN, DESTINATION, start=8 * H - 300, window=1800)

    assert [v.journey.legs[1].trip_id for v in result.variants] == ["later"]  # type: ignore[union-attr]
    assert result.window == 3600


def test_nothing_at_all_gives_empty_result_with_the_widest_window() -> None:
    tt = world([trip("much-later", [1, 3], [20 * H, 21 * H])], COORDS)

    result = search_variants(tt, ORIGIN, DESTINATION, start=8 * H, window=1800)

    assert result.variants == []
    assert result.window == 1800 * 4


def test_consecutive_walks_are_merged_so_the_same_ride_is_one_variant() -> None:
    ride = RideLeg("t", "R", 1, 2, 8 * H, 8 * H + 600)
    via_neighbour = Journey(
        (WalkLeg(None, 1, 60), ride, WalkLeg(2, 5, 282), WalkLeg(5, None, 10)), 8 * H + 892
    )
    direct = Journey((WalkLeg(None, 1, 60), ride, WalkLeg(2, None, 292)), 8 * H + 892)

    merged = merge_walks(via_neighbour)

    assert merged.legs == direct.legs  # ten sam przejazd, ten sam łączny czas pieszo: jeden wariant
    assert merged.leave_time == direct.leave_time
    assert merge_walks(direct) is direct  # nic do scalenia: bez kopiowania


def test_walks_before_the_first_ride_are_merged_and_keep_the_leave_time() -> None:
    ride = RideLeg("t", "R", 4, 3, 8 * H, 8 * H + 600)
    journey = Journey((WalkLeg(None, 1, 120), WalkLeg(1, 4, 90), ride), 8 * H + 600)

    merged = merge_walks(journey)

    assert merged.legs[0] == WalkLeg(None, 4, 210)
    assert merged.leave_time == 8 * H - 210


def test_same_trips_with_different_transfer_stops_are_one_variant_with_the_shortest_walk() -> None:
    first = RideLeg("a", "R1", 1, 2, 8 * H, 8 * H + 300)
    first_early = RideLeg("a", "R1", 1, 5, 8 * H, 8 * H + 360)  # wysiadka o przystanek dalej
    second = RideLeg("b", "R2", 3, 4, 8 * H + 600, 9 * H)
    second_from_5 = RideLeg("b", "R2", 6, 4, 8 * H + 600, 9 * H)
    near = Journey(
        (WalkLeg(None, 1, 60), first, WalkLeg(2, 3, 300), second, WalkLeg(4, None, 100)), 9 * H + 100
    )
    far = Journey(
        (WalkLeg(None, 1, 60), first_early, WalkLeg(5, 6, 20), second_from_5, WalkLeg(4, None, 100)),
        9 * H + 100,
    )
    other_trip = Journey(
        (WalkLeg(None, 1, 60), RideLeg("c", "R1", 1, 2, 8 * H, 9 * H), WalkLeg(2, None, 100)), 9 * H + 100
    )

    kept = _collapse_transfer_points([near, far, other_trip])

    assert kept == [far, other_trip]  # `far` ma krótsze dojście (20 s zamiast 300 s), a inny kurs zostaje


def test_search_variants_via_intermediate_point_connects_stages_through_via() -> None:
    tt = world(
        [
            trip("direct", [1, 3], [8 * H + 60, 8 * H + 600], "D"),
            trip("leg1", [1, 2], [8 * H + 120, 8 * H + 600], "X"),
            trip("leg2", [2, 3], [8 * H + 900, 8 * H + 1500], "Y"),
        ],
        COORDS,
    )

    result = search_variants(tt, ORIGIN, DESTINATION, start=8 * H, via=COORDS[2])

    assert len(result.variants) == 1
    rides = [leg for leg in result.variants[0].journey.legs if isinstance(leg, RideLeg)]
    assert [r.trip_id for r in rides] == ["leg1", "leg2"]

    offset_via = (COORDS[2][0] + 0.0005, COORDS[2][1])
    result_walk = search_variants(tt, ORIGIN, DESTINATION, start=8 * H, via=offset_via)
    assert len(result_walk.variants) == 1
    assert any(
        isinstance(leg, WalkLeg) and leg.from_stop == 2 and leg.to_stop == 2 and leg.seconds > 0
        for leg in result_walk.variants[0].journey.legs
    )

    with pytest.raises(NoStopsNearbyError) as via_error:
        search_variants(tt, ORIGIN, DESTINATION, start=8 * H, via=(54.50, 18.90))
    assert via_error.value.which == "via"


def test_via_next_to_the_start_is_reached_on_foot_before_the_ride() -> None:
    tt = world([trip("direct", [1, 3], [8 * H + 300, 8 * H + 1500], "D")], COORDS)
    via_by_origin = (ORIGIN[0] + 0.0005, ORIGIN[1])  # ok. 55 m od przystanku startowego

    result = search_variants(tt, ORIGIN, DESTINATION, start=8 * H, via=via_by_origin)

    assert len(result.variants) == 1
    journey = result.variants[0].journey
    assert [leg.trip_id for leg in journey.legs if isinstance(leg, RideLeg)] == ["direct"]
    first = journey.legs[0]
    assert isinstance(first, WalkLeg)
    assert first.seconds > 0  # dojście przez punkt pośredni


def test_via_next_to_the_destination_is_reached_on_foot_after_the_ride() -> None:
    tt = world([trip("direct", [1, 3], [8 * H + 300, 8 * H + 1500], "D")], COORDS)
    via_by_target = (DESTINATION[0] + 0.0005, DESTINATION[1])

    result = search_variants(tt, ORIGIN, DESTINATION, start=8 * H, via=via_by_target)

    assert len(result.variants) == 1
    journey = result.variants[0].journey
    assert [leg.trip_id for leg in journey.legs if isinstance(leg, RideLeg)] == ["direct"]
    last = journey.legs[-1]
    assert isinstance(last, WalkLeg)
    assert last.seconds > 0
    assert journey.arrival_time > 8 * H + 1500  # dojście do C i dalej do celu wydłuża przyjazd


def test_via_far_from_both_ends_is_not_offered_as_a_pure_walk() -> None:
    tt = world(
        [
            trip("direct", [1, 3], [8 * H + 300, 8 * H + 1500], "D"),
            trip("elsewhere", [2, 3], [8 * H + 600, 8 * H + 1500], "E"),
        ],
        COORDS,
    )

    result = search_variants(tt, ORIGIN, DESTINATION, start=8 * H, via=COORDS[2])

    assert result.variants == []  # brak przejazdów przez C, a C jest za daleko, by dojść pieszo
