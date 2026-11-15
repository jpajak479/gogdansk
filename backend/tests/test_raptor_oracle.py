"""RAPTOR kontra wyszukiwanie siłowe na losowych, małych rozkładach.

Wyszukiwanie siłowe nie korzysta z wzorców, kolejki oznaczonych przystanków ani wyszukiwania binarnego:
w każdej rundzie sprawdza każdy kurs, każdą parę (wsiadanie, wysiadanie) i każde dojście. Jeśli RAPTOR
cokolwiek optymalizuje błędnie, etykiety (najwcześniejszy przyjazd na przystanek w danej rundzie) się
rozejdą. Dojścia w generatorze tworzą kliki o odległościach z osi liczbowej, więc są przechodnio domknięte,
czego algorytm wymaga; punkty startu i celu też są domknięte względem dojść (jak w prawdziwym użyciu,
gdzie liczymy odległość do wszystkich pobliskich przystanków).
"""

import os
import random

import pytest

from app.services.raptor import (
    DEFAULT_TRANSFER_BUFFER_S,
    INF,
    Journey,
    RideLeg,
    WalkLeg,
    extract_journeys,
    run_raptor,
)
from app.services.timetable import Timetable, TripSpec, build_timetable

ROUNDS = 3
# Domyślnie 300 losowych rozkładów; nocny test na VPS podnosi liczbę (`ORACLE_SEEDS`)
# i przesuwa początek zakresu (`ORACLE_SEED_START`), żeby każdej nocy sprawdzać inne rozkłady.
SEED_START = int(os.environ.get("ORACLE_SEED_START", "0"))
SEEDS = range(SEED_START, SEED_START + int(os.environ.get("ORACLE_SEEDS", "300")))


def random_timetable(rng: random.Random) -> Timetable:
    positions: dict[int, int] = {}
    clusters: dict[int, list[int]] = {}
    stop_id = 0
    for cluster in range(rng.randint(3, 5)):
        for _ in range(rng.randint(1, 3)):
            stop_id += 1
            positions[stop_id] = rng.randint(0, 200)
            clusters.setdefault(cluster, []).append(stop_id)
    footpaths: dict[int, list[tuple[int, int]]] = {s: [] for s in positions}
    for members in clusters.values():
        for a in members:
            for b in members:
                if a != b:
                    footpaths[a].append((b, 30 + abs(positions[a] - positions[b])))

    specs: list[TripSpec] = []
    all_stops = list(positions)
    for route in range(rng.randint(3, 7)):
        # Jedna linia może mieć kilka wariantów trasy (osobne wzorce o tym samym route_id).
        for variant in range(rng.choice([1, 1, 2])):
            stops = tuple(rng.choices(all_stops, k=rng.randint(2, 5)))
            board = tuple(rng.random() < 0.85 for _ in stops)
            alight = tuple(rng.random() < 0.85 for _ in stops)
            offsets, clock = [], 0
            for _ in stops:
                clock += rng.randint(100, 400)
                offsets.append((clock, clock + rng.randint(0, 60)))
                clock = offsets[-1][1]
            starts = sorted(rng.sample(range(0, 6000, 30), rng.randint(2, 6)))
            for index, start in enumerate(starts):
                specs.append(
                    TripSpec(
                        trip_id=f"r{route}v{variant}t{index}",
                        route_id=f"r{route}",
                        stops=stops,
                        arrivals=tuple(start + a for a, _ in offsets),
                        departures=tuple(start + d for _, d in offsets),
                        can_board=board,
                        can_alight=alight,
                    )
                )
    return build_timetable(specs, footpaths)


def brute_force_labels(
    tt: Timetable, sources: dict[int, int], depart: int, rounds: int, buffer: int
) -> list[dict[int, int]]:
    labels = [{stop: depart + walk for stop, walk in sources.items()}]
    for k in range(1, rounds + 1):
        previous = labels[-1]
        current = dict(previous)
        by_vehicle: dict[int, int] = {}
        wait = 0 if k == 1 else buffer
        for pattern in tt.patterns:
            for trip in pattern.trips:
                for i, board_stop in enumerate(pattern.stops):
                    if not pattern.can_board[i] or board_stop not in previous:
                        continue
                    if trip.departures[i] < previous[board_stop] + wait:
                        continue
                    for j in range(i + 1, len(pattern.stops)):
                        if pattern.can_alight[j]:
                            stop = pattern.stops[j]
                            by_vehicle[stop] = min(by_vehicle.get(stop, INF), trip.arrivals[j])
        for stop, arrival in by_vehicle.items():
            current[stop] = min(current.get(stop, INF), arrival)
        for stop, arrival in by_vehicle.items():
            for target, seconds in tt.footpaths.get(stop, ()):
                current[target] = min(current.get(target, INF), arrival + seconds)
        labels.append(current)
    return labels


def close_over_footpaths(tt: Timetable, walks: dict[int, int]) -> dict[int, int]:
    """Dopisuje przystanki osiągalne pieszo z już podanych (tak jak robi wywołujący: z punktu liczy
    odległość do każdego pobliskiego przystanku, więc zbiór jest zamknięty względem dojść)."""
    closed = dict(walks)
    for stop, seconds in walks.items():
        for other, extra in tt.footpaths.get(stop, ()):
            closed[other] = min(closed.get(other, INF), seconds + extra)
    return closed


def pick_endpoints(rng: random.Random, tt: Timetable) -> tuple[dict[int, int], dict[int, int]]:
    stops = list(tt.stop_patterns)
    count = min(len(stops), rng.randint(1, 3))
    sources = {s: rng.randint(0, 400) for s in rng.sample(stops, count)}
    targets = {s: rng.randint(0, 400) for s in rng.sample(stops, count)}
    return close_over_footpaths(tt, sources), close_over_footpaths(tt, targets)


@pytest.mark.parametrize("seed", SEEDS)
def test_labels_match_brute_force(seed: int) -> None:
    rng = random.Random(seed)
    tt = random_timetable(rng)
    sources, _ = pick_endpoints(rng, tt)
    depart = rng.randint(0, 3000)

    run = run_raptor(tt, sources, depart, ROUNDS)
    expected = brute_force_labels(tt, sources, depart, ROUNDS, DEFAULT_TRANSFER_BUFFER_S)

    for k in range(ROUNDS + 1):
        actual = run.labels[min(k, len(run.labels) - 1)]
        assert actual == expected[k], f"seed={seed}, runda {k}"


def ride_exists_in_timetable(tt: Timetable, ride: RideLeg) -> bool:
    """Czy dany odcinek to prawdziwy kurs z rozkładu, z dozwolonym wsiadaniem i wysiadaniem."""
    for pattern in tt.patterns:
        for trip in pattern.trips:
            if trip.trip_id != ride.trip_id or pattern.route_id != ride.route_id:
                continue
            for i, stop_i in enumerate(pattern.stops):
                for j in range(i + 1, len(pattern.stops)):
                    if (
                        stop_i == ride.board_stop
                        and pattern.stops[j] == ride.alight_stop
                        and pattern.can_board[i]
                        and pattern.can_alight[j]
                        and trip.departures[i] == ride.departure
                        and trip.arrivals[j] == ride.arrival
                    ):
                        return True
    return False


def check_journey(
    tt: Timetable,
    journey: Journey,
    sources: dict[int, int],
    targets: dict[int, int],
    depart: int,
) -> None:
    """Sprawdza spójność połączenia: kolejność w czasie, bufory, dozwolone wsiadanie, realne kursy."""
    legs = journey.legs
    first, last = legs[0], legs[-1]
    assert isinstance(first, WalkLeg)
    assert first.from_stop is None
    assert first.seconds == sources[first.to_stop]  # type: ignore[index]
    assert isinstance(last, WalkLeg)
    assert last.to_stop is None
    assert last.seconds == targets[last.from_stop]  # type: ignore[index]

    previous_end: int | None = None
    previous_stop = first.to_stop
    rides_seen = 0
    for leg in legs[1:-1]:
        if isinstance(leg, WalkLeg):
            assert leg.from_stop == previous_stop
            assert (leg.to_stop, leg.seconds) in tt.footpaths[leg.from_stop]  # type: ignore[index]
            previous_end = (previous_end or 0) + leg.seconds
            previous_stop = leg.to_stop
        else:
            assert isinstance(leg, RideLeg)
            assert ride_exists_in_timetable(tt, leg)
            assert leg.board_stop == previous_stop
            if previous_end is None:
                assert leg.departure >= depart + first.seconds  # zdążamy dojść z punktu startu
            else:
                assert leg.departure >= previous_end + DEFAULT_TRANSFER_BUFFER_S
            assert leg.departure < leg.arrival
            previous_end = leg.arrival
            previous_stop = leg.alight_stop
            rides_seen += 1
    assert rides_seen == journey.rides >= 1
    assert journey.arrival_time == previous_end + last.seconds  # type: ignore[operator]
    assert journey.leave_time >= depart


@pytest.mark.parametrize("seed", SEEDS)
def test_journeys_are_consistent_and_pareto_optimal(seed: int) -> None:
    rng = random.Random(10_000 + seed)
    tt = random_timetable(rng)
    sources, targets = pick_endpoints(rng, tt)
    depart = rng.randint(0, 3000)

    run = run_raptor(tt, sources, depart, ROUNDS)
    journeys = extract_journeys(run, targets)
    expected = brute_force_labels(tt, sources, depart, ROUNDS, DEFAULT_TRANSFER_BUFFER_S)

    for journey in journeys:
        check_journey(tt, journey, sources, targets, depart)
    arrivals = [j.arrival_time for j in journeys]
    assert arrivals == sorted(set(arrivals), reverse=True)  # każde kolejne ściśle wcześniejsze
    assert [j.rides for j in journeys] == sorted(j.rides for j in journeys)

    # Najlepszy przyjazd dla każdej liczby rund zgadza się z wyszukiwaniem siłowym.
    best = INF
    expected_arrivals: list[int] = []
    for k in range(1, ROUNDS + 1):
        totals = [
            expected[k][s] + w
            for s, w in targets.items()
            if s in expected[k] and expected[k][s] < expected[0].get(s, INF)
        ]
        if totals and min(totals) < best:
            best = min(totals)
            expected_arrivals.append(best)
    assert arrivals == expected_arrivals
