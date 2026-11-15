"""Wyszukiwanie połączeń algorytmem RAPTOR (Delling, Pajor, Werneck, 2012) — wersja podstawowa.

Co robi: dla jednej godziny wyjścia znajduje, w rundach, najwcześniejszy przyjazd w każdej liczbie
przejazdów. Runda `k` to najlepsze dojazdy z co najwyżej `k` pojazdami. Wynik to zbiór niezdominowanych
połączeń: każde kolejne ma więcej przejazdów, ale ściśle wcześniejszy przyjazd.

Czego NIE robi (świadome ograniczenia): nie optymalizuje wielu kryteriów poza czasem przyjazdu i liczbą
przejazdów, nie wyszukuje „profilu” dla przedziału godzin (to robi wywołujący, uruchamiając algorytm dla
kilku godzin), nie zakłada przejść pieszych przechodnio domkniętych (pieszo idziemy najwyżej jeden raz po
przejeździe) i nie sprawdza, czy kursy jednego wzorca się wyprzedzają.

Reguły przesiadek: do każdego wsiadania po pierwszym przejeździe doliczamy bufor `transfer_buffer`
(domyślnie 2 minuty), także gdy między pojazdami trzeba przejść pieszo. Wsiadanie zaraz po dojściu
z punktu startu nie ma bufora.
"""

from bisect import bisect_left
from collections.abc import Mapping
from dataclasses import dataclass, field

from app.services.timetable import Pattern, Timetable

INF = 10**12
DEFAULT_TRANSFER_BUFFER_S = 120
DEFAULT_MAX_ROUNDS = 3


@dataclass(frozen=True)
class RideLeg:
    """Przejazd jednym kursem."""

    trip_id: str
    route_id: str
    board_stop: int
    alight_stop: int
    departure: int
    arrival: int
    # przystanki odcinka od wsiadania do wysiadania z godziną (odjazd z pierwszego, przyjazd na kolejne)
    path: tuple[tuple[int, int], ...] = ()
    rule_seconds: int = 0  # dodatkowy czas z reguły użytkownika (już wliczony w `arrival`)
    rule_notes: tuple[str, ...] = ()
    service_date: str = ""  # dzień rozkładu kursu (czasy są liczone od jego północy względem dnia zapytania)


@dataclass(frozen=True)
class WalkLeg:
    """Dojście pieszo; `None` oznacza punkt startu lub celu (nie przystanek)."""

    from_stop: int | None
    to_stop: int | None
    seconds: int


Leg = RideLeg | WalkLeg


@dataclass(frozen=True)
class Journey:
    legs: tuple[Leg, ...]
    arrival_time: int  # przyjazd do celu, razem z dojściem końcowym

    @property
    def rides(self) -> int:
        return sum(isinstance(leg, RideLeg) for leg in self.legs)

    @property
    def transfers(self) -> int:
        return max(self.rides - 1, 0)

    @property
    def leave_time(self) -> int:
        """Najpóźniejsza godzina wyjścia z punktu startu, z którą zdążymy na pierwszy pojazd."""
        walk_in = self.legs[0].seconds if isinstance(self.legs[0], WalkLeg) else 0
        first_ride = next(leg for leg in self.legs if isinstance(leg, RideLeg))
        return first_ride.departure - walk_in


@dataclass(frozen=True)
class _Ride:
    pattern: int
    trip: int
    board_pos: int
    alight_pos: int


@dataclass(frozen=True)
class _Walk:
    from_stop: int
    seconds: int


@dataclass
class RaptorRun:
    """Stan po zakończeniu rund: etykiety (najwcześniejszy przyjazd na przystanek) i wskaźniki wstecz."""

    timetable: Timetable
    sources: Mapping[int, int]
    labels: list[dict[int, int]] = field(default_factory=list)
    parents: list[dict[int, _Ride | _Walk]] = field(default_factory=list)
    ride_parents: list[dict[int, _Ride]] = field(default_factory=list)


def _earliest_trip(pattern: Pattern, pos: int, ready: int) -> int | None:
    """Indeks pierwszego kursu odjeżdżającego z pozycji `pos` nie wcześniej niż `ready`."""
    column = pattern.departures_at[pos]
    index = bisect_left(column, ready)
    return index if index < len(column) else None


def run_raptor(
    timetable: Timetable,
    sources: Mapping[int, int],
    depart_time: int,
    max_rounds: int = DEFAULT_MAX_ROUNDS,
    transfer_buffer: int = DEFAULT_TRANSFER_BUFFER_S,
) -> RaptorRun:
    """Wykonuje do `max_rounds` rund. `sources`: przystanek -> sekundy dojścia z punktu startu."""
    run = RaptorRun(timetable, sources)
    run.labels.append({stop: depart_time + walk for stop, walk in sources.items()})
    run.parents.append({})
    run.ride_parents.append({})
    marked = set(sources)

    for k in range(1, max_rounds + 1):
        previous = run.labels[k - 1]
        current = dict(previous)
        parents: dict[int, _Ride | _Walk] = {}
        ride_parents: dict[int, _Ride] = {}
        ride_arrivals: dict[int, int] = {}
        buffer = 0 if k == 1 else transfer_buffer

        # Każdy wzorzec skanujemy od pierwszego przystanku, który poprawił się w poprzedniej rundzie.
        queue: dict[int, int] = {}
        for stop in marked:
            for pattern_index, pos in timetable.stop_patterns.get(stop, ()):
                if pos < queue.get(pattern_index, INF):
                    queue[pattern_index] = pos

        improved: set[int] = set()
        for pattern_index, start in queue.items():
            pattern = timetable.patterns[pattern_index]
            trip_index: int | None = None
            board_pos = -1
            for pos in range(start, len(pattern.stops)):
                stop = pattern.stops[pos]
                if trip_index is not None and pattern.can_alight[pos]:
                    arrival = pattern.trips[trip_index].arrivals[pos]
                    if arrival < current.get(stop, INF):
                        ride = _Ride(pattern_index, trip_index, board_pos, pos)
                        current[stop] = arrival
                        parents[stop] = ride
                        ride_parents[stop] = ride
                        ride_arrivals[stop] = arrival
                        improved.add(stop)
                if pattern.can_board[pos] and stop in previous:
                    candidate = _earliest_trip(pattern, pos, previous[stop] + buffer)
                    if candidate is not None and (trip_index is None or candidate < trip_index):
                        trip_index, board_pos = candidate, pos

        # Jedno dojście pieszo po przejeździe (z przystanków poprawionych przez pojazd w tej rundzie).
        walked: set[int] = set()
        for stop in improved:
            for target, seconds in timetable.footpaths.get(stop, ()):
                arrival = ride_arrivals[stop] + seconds
                if arrival < current.get(target, INF):
                    current[target] = arrival
                    parents[target] = _Walk(stop, seconds)
                    walked.add(target)

        run.labels.append(current)
        run.parents.append(parents)
        run.ride_parents.append(ride_parents)
        marked = improved | walked
        if not marked:
            break
    return run


def _ride_leg(timetable: Timetable, ride: _Ride) -> RideLeg:
    pattern = timetable.patterns[ride.pattern]
    trip = pattern.trips[ride.trip]
    return RideLeg(
        trip_id=trip.trip_id,
        route_id=pattern.route_id,
        board_stop=pattern.stops[ride.board_pos],
        alight_stop=pattern.stops[ride.alight_pos],
        departure=trip.departures[ride.board_pos],
        arrival=trip.arrivals[ride.alight_pos],
        path=(
            (pattern.stops[ride.board_pos], trip.departures[ride.board_pos]),
            *((pattern.stops[i], trip.arrivals[i]) for i in range(ride.board_pos + 1, ride.alight_pos + 1)),
        ),
        rule_seconds=trip.rule_seconds,
        rule_notes=trip.rule_notes,
        service_date=trip.service_date,
    )


def _reconstruct(run: RaptorRun, rounds: int, stop: int) -> list[Leg]:
    """Odtwarza kolejne odcinki trasy kończącej się na `stop` w rundzie `rounds`."""
    legs: list[Leg] = []
    k = rounds
    while k > 0:
        entry = run.parents[k].get(stop)
        if entry is None:  # pragma: no cover
            # Obrona: etykieta odziedziczona z wcześniejszej rundy. Dla połączeń zwracanych przez
            # `extract_journeys` (ściśle lepszych od poprzednich rund) ta gałąź jest nieosiągalna:
            # gdyby przystanek wsiadania miał starszą etykietę, ten sam kurs znaleziono by wcześniej.
            k -= 1
            continue
        if isinstance(entry, _Walk):
            legs.append(WalkLeg(entry.from_stop, stop, entry.seconds))
            stop = entry.from_stop
            ride = run.ride_parents[k][stop]
        else:
            ride = entry
        leg = _ride_leg(run.timetable, ride)
        legs.append(leg)
        stop = leg.board_stop
        k -= 1
    legs.append(WalkLeg(None, stop, run.sources[stop]))
    legs.reverse()
    return legs


def extract_journeys(run: RaptorRun, targets: Mapping[int, int]) -> list[Journey]:
    """Niezdominowane połączenia do celu; `targets`: przystanek -> sekundy dojścia do celu."""
    journeys: list[Journey] = []
    best = INF
    for k in range(1, len(run.labels)):
        candidate: tuple[int, int] | None = None
        for stop, walk_out in targets.items():
            arrival = run.labels[k].get(stop)
            if arrival is None or arrival >= run.labels[0].get(stop, INF):
                continue  # przystanek osiągnięty tylko pieszo od startu: to nie jest przejazd
            total = arrival + walk_out
            if candidate is None or total < candidate[0]:
                candidate = (total, stop)
        if candidate is None or candidate[0] >= best:
            continue
        best = candidate[0]
        legs = _reconstruct(run, k, candidate[1])
        legs.append(WalkLeg(candidate[1], None, targets[candidate[1]]))
        journeys.append(Journey(tuple(legs), candidate[0]))
    return journeys


def find_journeys(
    timetable: Timetable,
    sources: Mapping[int, int],
    targets: Mapping[int, int],
    depart_time: int,
    max_rounds: int = DEFAULT_MAX_ROUNDS,
    transfer_buffer: int = DEFAULT_TRANSFER_BUFFER_S,
) -> list[Journey]:
    """Połączenia dla jednej godziny wyjścia, od najmniejszej liczby przejazdów."""
    run = run_raptor(timetable, sources, depart_time, max_rounds, transfer_buffer)
    return extract_journeys(run, targets)
