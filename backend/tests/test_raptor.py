from app.services.raptor import (
    Journey,
    RideLeg,
    WalkLeg,
    find_journeys,
    run_raptor,
)
from tests.helpers import timetable, trip


def rides(journey: Journey) -> list[RideLeg]:
    return [leg for leg in journey.legs if isinstance(leg, RideLeg)]


def test_direct_ride_with_walks_at_both_ends() -> None:
    tt = timetable([trip("a", [1, 2, 3], [1000, 1300, 1600], "R1")])

    [journey] = find_journeys(tt, {1: 300}, {3: 120}, depart_time=600)

    assert journey.arrival_time == 1720
    assert journey.leave_time == 700
    assert journey.rides == 1
    assert journey.transfers == 0
    assert journey.legs == (
        WalkLeg(None, 1, 300),
        RideLeg("a", "R1", 1, 3, 1000, 1600, path=((1, 1000), (2, 1300), (3, 1600))),
        WalkLeg(3, None, 120),
    )


def test_missing_the_first_vehicle_takes_the_next_one() -> None:
    tt = timetable([trip("a", [1, 3], [1000, 1600]), trip("b", [1, 3], [2000, 2600])])

    [journey] = find_journeys(tt, {1: 300}, {3: 0}, depart_time=800)

    assert rides(journey)[0].trip_id == "b"
    assert journey.arrival_time == 2600


def test_transfer_needs_the_buffer_and_otherwise_waits_for_the_next_vehicle() -> None:
    tt = timetable(
        [
            trip("first", [1, 2], [1000, 1300], "R1"),
            trip("tight", [2, 3], [1350, 1600], "R2"),
            trip("later", [2, 3], [1500, 1800], "R2"),
        ]
    )

    [with_buffer] = find_journeys(tt, {1: 0}, {3: 0}, depart_time=900)
    [no_buffer] = find_journeys(tt, {1: 0}, {3: 0}, depart_time=900, transfer_buffer=0)

    assert [leg.trip_id for leg in rides(with_buffer)] == ["first", "later"]
    assert with_buffer.arrival_time == 1800
    assert [leg.trip_id for leg in rides(no_buffer)] == ["first", "tight"]
    assert no_buffer.arrival_time == 1600
    assert with_buffer.transfers == 1


def test_buffer_boundary_is_inclusive() -> None:
    tt = timetable([trip("first", [1, 2], [1000, 1300]), trip("next", [2, 3], [1420, 1700])])

    [journey] = find_journeys(tt, {1: 0}, {3: 0}, depart_time=900)

    assert journey.arrival_time == 1700


def test_pareto_result_trades_transfers_for_arrival_time() -> None:
    tt = timetable(
        [
            trip("slow-direct", [1, 3], [1000, 2400], "R3"),
            trip("leg1", [1, 2], [1000, 1300], "R1"),
            trip("leg2", [2, 3], [1500, 1800], "R2"),
        ]
    )

    journeys = find_journeys(tt, {1: 0}, {3: 0}, depart_time=900)

    assert [(j.rides, j.arrival_time) for j in journeys] == [(1, 2400), (2, 1800)]


def test_dominated_journey_with_more_transfers_is_not_returned() -> None:
    tt = timetable(
        [
            trip("fast-direct", [1, 3], [1000, 1500]),
            trip("leg1", [1, 2], [1000, 1300]),
            trip("leg2", [2, 3], [1500, 1800]),
        ]
    )

    journeys = find_journeys(tt, {1: 0}, {3: 0}, depart_time=900)

    assert [(j.rides, j.arrival_time) for j in journeys] == [(1, 1500)]


def test_max_rounds_limits_the_number_of_vehicles() -> None:
    tt = timetable([trip("leg1", [1, 2], [1000, 1300]), trip("leg2", [2, 3], [1500, 1800])])

    assert find_journeys(tt, {1: 0}, {3: 0}, depart_time=900, max_rounds=1) == []
    assert len(find_journeys(tt, {1: 0}, {3: 0}, depart_time=900, max_rounds=2)) == 1


def test_walking_transfer_between_nearby_stops() -> None:
    footpaths = {2: [(6, 100)], 6: [(2, 100)]}
    tt = timetable([trip("leg1", [1, 2], [1000, 1300]), trip("leg2", [6, 3], [1520, 1900])], footpaths)

    [journey] = find_journeys(tt, {1: 0}, {3: 0}, depart_time=900)

    assert journey.arrival_time == 1900
    assert WalkLeg(2, 6, 100) in journey.legs


def test_walking_transfer_also_needs_the_buffer() -> None:
    footpaths = {2: [(6, 100)], 6: [(2, 100)]}
    tt = timetable([trip("leg1", [1, 2], [1000, 1300]), trip("leg2", [6, 3], [1519, 1900])], footpaths)

    assert find_journeys(tt, {1: 0}, {3: 0}, depart_time=900) == []


def test_cannot_board_or_alight_where_not_allowed() -> None:
    no_board = timetable([trip("a", [1, 2], [1000, 1300], board=[False, True])])
    no_alight = timetable([trip("a", [1, 2], [1000, 1300], alight=[True, False])])

    assert find_journeys(no_board, {1: 0}, {2: 0}, depart_time=0) == []
    assert find_journeys(no_alight, {1: 0}, {2: 0}, depart_time=0) == []


def test_after_midnight_times_work_like_any_other() -> None:
    tt = timetable([trip("night", [1, 2], [86_000, 90_000])])

    [journey] = find_journeys(tt, {1: 0}, {2: 60}, depart_time=85_000)

    assert journey.arrival_time == 90_060


def test_unreachable_destination_gives_no_journeys() -> None:
    tt = timetable([trip("a", [1, 2], [1000, 1300]), trip("b", [4, 5], [1000, 1300])])

    assert find_journeys(tt, {1: 0}, {5: 0}, depart_time=0) == []


def test_source_that_is_also_the_target_is_not_a_journey() -> None:
    tt = timetable([trip("a", [1, 2], [1000, 1300])])

    assert find_journeys(tt, {1: 0}, {1: 0}, depart_time=0) == []


def test_switches_to_an_earlier_trip_when_boarding_further_along_the_route() -> None:
    tt = timetable([trip("early", [1, 2, 3], [500, 700, 900]), trip("late", [1, 2, 3], [1000, 1200, 1400])])

    [journey] = find_journeys(tt, {1: 600, 2: 0}, {3: 0}, depart_time=0)

    [ride] = rides(journey)
    assert (ride.trip_id, ride.board_stop, ride.arrival) == ("early", 2, 900)
    assert journey.leave_time == 700


def test_route_that_visits_a_stop_twice_can_be_boarded_at_either_visit() -> None:
    tt = timetable([trip("loop", [1, 2, 1, 3], [1000, 1100, 1200, 1300])])

    [journey] = find_journeys(tt, {1: 0}, {3: 0}, depart_time=1050)

    [ride] = rides(journey)
    assert (ride.departure, ride.arrival) == (1200, 1300)


def test_run_exposes_labels_per_round() -> None:
    tt = timetable([trip("leg1", [1, 2], [1000, 1300]), trip("leg2", [2, 3], [1500, 1800])])

    run = run_raptor(tt, {1: 0}, depart_time=900)

    assert run.labels[0] == {1: 900}
    assert run.labels[1] == {1: 900, 2: 1300}
    assert run.labels[2] == {1: 900, 2: 1300, 3: 1800}


def test_run_stops_early_when_nothing_improves() -> None:
    tt = timetable([trip("a", [1, 2], [1000, 1300])])

    run = run_raptor(tt, {1: 0}, depart_time=900, max_rounds=5)

    assert len(run.labels) == 3


def test_walk_after_a_ride_is_not_chained_with_another_walk() -> None:
    # A(1) <-> B(2) <-> C(3) pieszo, ale A i C nie sąsiadują. Do B dojeżdżamy później niż pieszo z A,
    # a do C wolno dojść tylko z B po przejeździe (jedno dojście), czyli z czasem przyjazdu do B.
    footpaths = {1: [(2, 100)], 2: [(1, 100), (3, 100)], 3: [(2, 100)]}
    tt = timetable([trip("to-a", [10, 1], [0, 1000]), trip("to-b", [11, 2], [0, 1500])], footpaths)

    [journey] = find_journeys(tt, {10: 0, 11: 0}, {3: 0}, depart_time=0, max_rounds=1)

    assert journey.arrival_time == 1600  # 1500 (przyjazd do B) + 100 s; nie 1000 + 100 + 100


def test_empty_sources_or_targets_give_no_journeys() -> None:
    tt = timetable([trip("a", [1, 2], [1000, 1300])])

    assert find_journeys(tt, {}, {2: 0}, depart_time=0) == []
    assert find_journeys(tt, {1: 0}, {}, depart_time=0) == []


def test_zero_rounds_give_no_journeys() -> None:
    tt = timetable([trip("a", [1, 2], [1000, 1300])])

    assert find_journeys(tt, {1: 0}, {2: 0}, depart_time=0, max_rounds=0) == []


def test_two_trips_with_identical_times_give_one_journey() -> None:
    tt = timetable([trip("a", [1, 2], [1000, 1300]), trip("b", [1, 2], [1000, 1300])])

    journeys = find_journeys(tt, {1: 0}, {2: 0}, depart_time=0)

    assert [(j.rides, j.arrival_time) for j in journeys] == [(1, 1300)]


def test_transfer_between_poles_of_the_same_stop_by_walking() -> None:
    footpaths = {2: [(3, 40)], 3: [(2, 40)]}
    tt = timetable([trip("in", [1, 2], [1000, 1300]), trip("out", [3, 4], [1500, 1800])], footpaths)

    [journey] = find_journeys(tt, {1: 0}, {4: 0}, depart_time=900)

    assert journey.transfers == 1
    assert WalkLeg(2, 3, 40) in journey.legs
