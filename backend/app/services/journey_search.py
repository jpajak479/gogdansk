"""Warianty przejazdu w oknie czasowym: warstwa nad RAPTOR.

RAPTOR odpowiada na pytanie „kiedy najwcześniej dojadę, jeśli wyjdę o godzinie T”. Mieszkańcy wiedzą jednak,
że odjazd „zaraz” bywa gorszy od późniejszego, więc tutaj pytamy o całe okno: uruchamiamy RAPTOR dla kolejnych
godzin gotowości (po jednej na minutę, w której cokolwiek odjeżdża z okolicy startu), zbieramy wszystkie
połączenia i zostawiamy niezdominowane względem trzech kryteriów: godzina wyjścia (im później tym lepiej),
godzina przyjazdu (im wcześniej tym lepiej) i liczba przesiadek.

Wariant bazowy to to, co dostałby użytkownik bez aplikacji: wyjść od razu i pojechać opcją dającą
najwcześniejszy przyjazd (przy remisie tą, która odjeżdża najwcześniej). Zawsze trafia na listę, nawet
gdy jest zdominowany, bo właśnie względem niego pokazujemy „Wyjdź później, dojedziesz tak samo”.
"""

from bisect import bisect_left, bisect_right
from dataclasses import dataclass

from app.services.geo import haversine_m, walk_seconds
from app.services.raptor import (
    DEFAULT_MAX_ROUNDS,
    DEFAULT_TRANSFER_BUFFER_S,
    Journey,
    Leg,
    RideLeg,
    WalkLeg,
    find_journeys,
)
from app.services.rules import RuleSet
from app.services.timetable import Timetable
from app.services.walker import Walker

LABEL_BASELINE = "baseline"
LABEL_EARLIEST = "earliest_arrival"
LABEL_FEWEST_TRANSFERS = "fewest_transfers"
LABEL_LEAVE_LATER = "leave_later"
LABEL_PREFERRED = "preferred"

DEFAULT_WINDOW_S = 45 * 60
DEFAULT_MAX_VARIANTS = 4
SEARCH_RADII_M = (600, 1200)  # najpierw 600 m, a gdy w okolicy nie ma przystanków, 1200 m
WINDOW_WIDENINGS = (1, 2, 4)  # gdy w oknie nic nie ma, powtarzamy z oknem 2x i 4x większym
MAX_WINDOW_S = 4 * 3600  # górna granica poszerzania: kosztowne puste wyszukiwania nie rosną w nieskończoność
WALK_ONLY_MAX_S = 40 * 60
MIN_LATER_S = 60  # „później” znaczy co najmniej o minutę
FILLER_SLACK_S = 20 * 60
VIA_WALK_MAX_S = 20 * 60  # do punktu pośredniego (lub z niego) idziemy pieszo najwyżej tyle, gdy nie ma jazdy


class NoStopsNearbyError(Exception):
    """W okolicy punktu nie ma żadnego przystanku."""

    def __init__(self, which: str) -> None:
        super().__init__(which)
        self.which = which  # "origin" albo "destination"


@dataclass(frozen=True)
class Variant:
    journey: Journey
    labels: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()  # co zmieniły reguły użytkownika

    @property
    def leave_time(self) -> int:
        return self.journey.leave_time

    @property
    def arrival_time(self) -> int:
        return self.journey.arrival_time

    @property
    def transfers(self) -> int:
        return self.journey.transfers

    @property
    def duration(self) -> int:
        return self.arrival_time - self.leave_time


@dataclass(frozen=True)
class SearchResult:
    variants: list[Variant]
    origin_stops: int
    destination_stops: int
    runs: int
    window: int  # użyte okno w sekundach (większe od zadanego, gdy w zadanym nic nie znaleziono)
    walk_only_seconds: int | None  # czas dojścia pieszo prosto do celu (szacunek), gdy sensowny
    avoid_conflict: bool = False  # każdy wariant zawiera unikaną linię, więc reguła „unikaj” nie zadziałała


def stops_within(tt: Timetable, lat: float, lon: float, radius_m: float) -> dict[int, int]:
    """Przystanki w promieniu `radius_m` z szacowanym czasem dojścia z punktu (w sekundach)."""
    found: dict[int, int] = {}
    for stop_id, stop in tt.stops.items():
        if stop_id not in tt.stop_patterns:
            continue  # przystanek, na którym w tym dniu nic się nie zatrzymuje
        distance = haversine_m(lat, lon, stop.lat, stop.lon)
        if distance <= radius_m:
            found[stop_id] = walk_seconds(distance)
    return found


def _nearby(
    tt: Timetable, lat: float, lon: float, which: str, walker: Walker | None = None
) -> dict[int, int]:
    if walker is not None:
        candidates = {
            stop_id: (stop.lat, stop.lon) for stop_id, stop in tt.stops.items() if stop_id in tt.stop_patterns
        }
        by_streets = walker.nearby(lat, lon, candidates)
        if (
            by_streets is not None
        ):  # punkt jest w sieci ulic: pusty wynik = nic w zasięgu marszu, bez zgadywania
            if not by_streets:
                raise NoStopsNearbyError(which)
            return by_streets
    for radius in SEARCH_RADII_M:
        found = stops_within(tt, lat, lon, radius)
        if found:
            return found
    raise NoStopsNearbyError(which)


def _ready_times(tt: Timetable, sources: dict[int, int], start: int, end: int) -> list[int]:
    """Godziny, o których warto uruchomić RAPTOR: `start` oraz każdy odjazd z okolicy startu w oknie.

    Odjazdy w tej samej minucie scalamy do najwcześniejszej godziny gotowości, bo uruchomienie dla niej
    znajduje też późniejsze kursy z tej minuty.
    """
    times = {start}
    for stop, walk in sources.items():
        for pattern_index, pos in tt.stop_patterns.get(stop, ()):
            pattern = tt.patterns[pattern_index]
            if not pattern.can_board[pos]:
                continue
            column = pattern.departures_at[pos]
            low = bisect_left(column, start + walk)
            high = bisect_right(column, end + walk)
            times.update(departure - walk for departure in column[low:high])
    buckets: dict[int, int] = {}
    for moment in sorted(times):
        buckets.setdefault(moment // 60, moment)
    return sorted(buckets.values())


def merge_walks(journey: Journey) -> Journey:
    """Scala kolejne dojścia piesze w jedno (np. przejście do sąsiedniego słupka i dalej do celu).

    Bez tego ten sam przejazd tym samym kursem wychodził jako dwa warianty, które różnią się tylko tym,
    przez który słupek prowadzi dojście, a łączny czas pieszo jest taki sam.
    """
    legs: list[Leg] = []
    for leg in journey.legs:
        previous = legs[-1] if legs else None
        if isinstance(leg, WalkLeg) and isinstance(previous, WalkLeg):
            legs[-1] = WalkLeg(previous.from_stop, leg.to_stop, previous.seconds + leg.seconds)
        else:
            legs.append(leg)
    merged = tuple(legs)
    return journey if merged == journey.legs else Journey(merged, journey.arrival_time)


def _collapse_transfer_points(journeys: list[Journey]) -> list[Journey]:
    """Z połączeń tymi samymi kursami i godzinami (wyjście, przyjazd) zostawia to z najkrótszym dojściem.

    Przesiadkę z kursu na kurs często da się zrobić na kilku przystankach (wysiadasz o jeden wcześniej
    i idziesz pieszo). Dla pasażera to ten sam wariant: te same pojazdy, te same godziny.
    """
    best: dict[tuple[int, int, tuple[str, ...]], Journey] = {}
    for journey in journeys:
        trips = tuple(leg.trip_id for leg in journey.legs if isinstance(leg, RideLeg))
        key = (journey.leave_time, journey.arrival_time, trips)
        known = best.get(key)
        if known is None or _walk_seconds(journey) < _walk_seconds(known):
            best[key] = journey
    return list(best.values())


def _walk_seconds(journey: Journey) -> int:
    return sum(leg.seconds for leg in journey.legs if isinstance(leg, WalkLeg))


def _dominates(a: Journey, b: Journey) -> bool:
    """`a` jest co najmniej tak dobre jak `b` we wszystkich kryteriach i lepsze w którymś."""
    no_worse = (
        a.leave_time >= b.leave_time and a.arrival_time <= b.arrival_time and a.transfers <= b.transfers
    )
    strictly_better = (
        a.leave_time > b.leave_time or a.arrival_time < b.arrival_time or a.transfers < b.transfers
    )
    return no_worse and strictly_better


def pareto_front(journeys: list[Journey]) -> list[Journey]:
    return [j for j in journeys if not any(_dominates(other, j) for other in journeys if other is not j)]


def _choose_baseline(journeys: list[Journey], best_arrival: int | None) -> Journey | None:
    if best_arrival is None:
        return None
    candidates = [j for j in journeys if j.arrival_time == best_arrival]
    return min(candidates, key=lambda j: (j.leave_time, j.transfers)) if candidates else None


def _select(
    front: list[Journey],
    baseline: Journey | None,
    limit: int,
    bonus: dict[Journey, tuple[int, tuple[str, ...]]] | None = None,
) -> list[Variant]:
    """Wybiera do `limit` wariantów i nadaje etykiety.

    Etykiety porównawcze („najwcześniej”, „najmniej przesiadek”) mają sens tylko, gdy jest z czym porównać:
    przy jednym wariancie nie ma ich wcale, a „najmniej przesiadek” wymaga różnej liczby przesiadek.
    `bonus` (reguły `prefer`) wpływa tylko na kolejność i etykietę „najwcześniej”: czasy pozostają prawdziwe.
    """
    bonus = bonus or {}

    def effective(journey: Journey) -> int:
        return journey.arrival_time - bonus.get(journey, (0, ()))[0]

    labels: dict[Journey, list[str]] = {j: [] for j in front}
    if baseline is not None:
        labels.setdefault(baseline, [])
        labels[baseline].append(LABEL_BASELINE)
    pool = list(labels)
    if not pool:
        return []
    earliest = min(pool, key=lambda j: (effective(j), -j.leave_time, j.transfers))
    if len(pool) > 1:
        labels[earliest].append(LABEL_EARLIEST)
    fewest: Journey | None = None
    if len({j.transfers for j in pool}) > 1:
        fewest = min(pool, key=lambda j: (j.transfers, effective(j), -j.leave_time))
        labels[fewest].append(LABEL_FEWEST_TRANSFERS)

    later: Journey | None = None
    if baseline is not None:
        qualifying = [
            j
            for j in pool
            if j.leave_time >= baseline.leave_time + MIN_LATER_S and j.arrival_time <= baseline.arrival_time
        ]
        if qualifying:
            later = max(qualifying, key=lambda j: (j.leave_time, -j.arrival_time, -j.transfers))
            labels[later].append(LABEL_LEAVE_LATER)

    chosen: list[Journey] = []
    for journey in (later, baseline, earliest, fewest):
        if journey is not None and journey not in chosen:
            chosen.append(journey)
    # Uzupełnienie tylko wariantami nie gorszymi o więcej niż FILLER_SLACK_S od najwcześniejszego przyjazdu.
    for journey in sorted(pool, key=lambda j: (effective(j), -j.leave_time, j.transfers)):
        if len(chosen) >= limit:
            break
        if journey not in chosen and effective(journey) <= effective(earliest) + FILLER_SLACK_S:
            chosen.append(journey)
    chosen = chosen[:limit]
    chosen.sort(key=lambda j: (effective(j), -j.leave_time, j.transfers))

    variants: list[Variant] = []
    for journey in chosen:
        marks = list(labels[journey])
        extra, preferred_notes = bonus.get(journey, (0, ()))
        if extra:
            marks.append(LABEL_PREFERRED)
        penalty_notes = tuple(
            dict.fromkeys(note for leg in journey.legs if isinstance(leg, RideLeg) for note in leg.rule_notes)
        )
        variants.append(Variant(journey, tuple(marks), (*penalty_notes, *preferred_notes)))
    return variants


def _combine_via(j1: Journey, j2: Journey) -> Journey:
    last_walk = j1.legs[-1]
    first_walk = j2.legs[0]
    assert isinstance(last_walk, WalkLeg)
    assert isinstance(first_walk, WalkLeg)
    walk_via = last_walk.seconds + first_walk.seconds
    mid: tuple[Leg, ...] = (
        (WalkLeg(last_walk.from_stop, first_walk.to_stop, walk_via),)
        if walk_via > 0 or last_walk.from_stop != first_walk.to_stop
        else ()
    )
    return merge_walks(Journey((*j1.legs[:-1], *mid, *j2.legs[1:]), j2.arrival_time))


def _walk_to_end(j1: Journey, extra_seconds: int) -> Journey:
    """Przejazd do punktu pośredniego i dalej pieszo do celu (gdy C jest blisko celu)."""
    last_walk = j1.legs[-1]
    assert isinstance(last_walk, WalkLeg)
    walk = WalkLeg(last_walk.from_stop, None, last_walk.seconds + extra_seconds)
    return Journey((*j1.legs[:-1], walk), j1.arrival_time + extra_seconds)


def _walk_from_start(j2: Journey, extra_seconds: int) -> Journey:
    """Dojście pieszo do punktu pośredniego i dalej przejazd (gdy C jest blisko startu)."""
    first_walk = j2.legs[0]
    assert isinstance(first_walk, WalkLeg)
    walk = WalkLeg(None, first_walk.to_stop, first_walk.seconds + extra_seconds)
    return Journey((walk, *j2.legs[1:]), j2.arrival_time)


def search_variants(
    tt: Timetable,
    origin: tuple[float, float],
    destination: tuple[float, float],
    start: int,
    window: int = DEFAULT_WINDOW_S,
    max_variants: int = DEFAULT_MAX_VARIANTS,
    max_rounds: int = DEFAULT_MAX_ROUNDS,
    rules: RuleSet | None = None,
    via: tuple[float, float] | None = None,
    walker: Walker | None = None,
) -> SearchResult:
    """Do `max_variants` wariantów dla wyjścia z punktu `origin` w oknie [start, start + window] (sekundy)."""
    sources = _nearby(tt, origin[0], origin[1], "origin", walker)
    vias = _nearby(tt, via[0], via[1], "via", walker) if via is not None else None
    targets = _nearby(tt, destination[0], destination[1], "destination", walker)

    def walk_between(a: tuple[float, float], b: tuple[float, float]) -> int:
        if walker is not None:
            return walker.between(a, b)[0]
        return walk_seconds(haversine_m(a[0], a[1], b[0], b[1]))

    def run(timetable: Timetable) -> tuple[list[Variant], int, int]:
        variants: list[Variant] = []
        runs = used = 0
        for factor in WINDOW_WIDENINGS:
            if factor > 1 and window * factor > MAX_WINDOW_S:
                break
            used = window * factor
            found, made = _search_window(
                timetable, sources, targets, start, used, max_variants, max_rounds, rules, vias, via_walks
            )
            runs += made
            variants = found
            if variants:
                break
        return variants, runs, used

    via_walks = (walk_between(origin, via), walk_between(via, destination)) if via is not None else None
    effective = rules.timetable(tt) if rules else tt
    variants, runs, used_window = run(effective)
    conflict = False
    if rules and rules.has_avoid and not variants:
        # Bez unikanych linii nie ma połączeń: wracamy do rozkładu z samymi karami i ostrzegamy.
        variants, more_runs, used_window = run(rules.timetable(tt, include_avoid=False))
        runs += more_runs
        conflict = bool(variants)

    walk_only = (
        walk_between(origin, destination)
        if via is None
        else walk_between(origin, via) + walk_between(via, destination)
    )
    return SearchResult(
        variants=variants,
        origin_stops=len(sources),
        destination_stops=len(targets),
        runs=runs,
        window=used_window,
        walk_only_seconds=walk_only if walk_only <= WALK_ONLY_MAX_S else None,
        avoid_conflict=conflict,
    )


def _search_window(
    tt: Timetable,
    sources: dict[int, int],
    targets: dict[int, int],
    start: int,
    window: int,
    max_variants: int,
    max_rounds: int,
    rules: RuleSet | None,
    vias: dict[int, int] | None = None,
    via_walks: tuple[int, int] | None = None,
) -> tuple[list[Variant], int]:
    end = start + window
    found_all: dict[tuple[object, ...], Journey] = {}
    best_arrival_now: int | None = None
    runs = 0
    first_targets = vias if vias is not None else targets
    stage1_by_legs: dict[tuple[object, ...], Journey] = {}
    first_ready_legs: set[tuple[object, ...]] = set()

    for ready in _ready_times(tt, sources, start, end):
        runs += 1
        found = [merge_walks(j) for j in find_journeys(tt, sources, first_targets, ready, max_rounds)]
        if vias is None:
            if ready == start and found:
                best_arrival_now = min(j.arrival_time for j in found)
            for journey in found:
                if start <= journey.leave_time <= end:
                    found_all.setdefault(journey.legs, journey)
        else:
            for journey in found:
                if start <= journey.leave_time <= end:
                    stage1_by_legs.setdefault(journey.legs, journey)
                    if ready == start:
                        first_ready_legs.add(journey.legs)

    if vias is not None:
        stage2_cache: dict[int, list[Journey]] = {}
        for j1 in _collapse_transfer_points(list(stage1_by_legs.values())):
            last_ride = next(leg for leg in reversed(j1.legs) if isinstance(leg, RideLeg))
            via_depart = max(j1.arrival_time, last_ride.arrival + DEFAULT_TRANSFER_BUFFER_S)
            if via_depart not in stage2_cache:
                runs += 1
                stage2_cache[via_depart] = [
                    merge_walks(j) for j in find_journeys(tt, vias, targets, via_depart, max_rounds)
                ]
            for j2 in stage2_cache[via_depart]:
                combined = _combine_via(j1, j2)
                found_all.setdefault(combined.legs, combined)
                if j1.legs in first_ready_legs and (
                    best_arrival_now is None or combined.arrival_time < best_arrival_now
                ):
                    best_arrival_now = combined.arrival_time
            if via_walks is not None and via_walks[1] <= VIA_WALK_MAX_S:
                tail = _walk_to_end(j1, via_walks[1])  # C tuż przy celu: za C idziemy już pieszo
                found_all.setdefault(tail.legs, tail)
                if j1.legs in first_ready_legs and (
                    best_arrival_now is None or tail.arrival_time < best_arrival_now
                ):
                    best_arrival_now = tail.arrival_time

        if via_walks is not None and via_walks[0] <= VIA_WALK_MAX_S:
            # C tuż przy starcie: najpierw pieszo do C, a stamtąd jak z zwykłego startu.
            walk_in = via_walks[0]
            for ready in _ready_times(tt, vias, start + walk_in, end + walk_in):
                runs += 1
                for j2 in find_journeys(tt, vias, targets, ready, max_rounds):
                    combined = _walk_from_start(merge_walks(j2), walk_in)
                    if not start <= combined.leave_time <= end:
                        continue
                    found_all.setdefault(combined.legs, combined)
                    if ready == start + walk_in and (
                        best_arrival_now is None or combined.arrival_time < best_arrival_now
                    ):
                        best_arrival_now = combined.arrival_time

    journeys = _collapse_transfer_points(list(found_all.values()))
    bonus: dict[Journey, tuple[int, tuple[str, ...]]] = {}
    if rules:
        bonus = {j: result for j in journeys if (result := rules.preference_bonus(j))[0]}
    front = pareto_front(journeys)
    baseline = _choose_baseline(journeys, best_arrival_now)
    return _select(front, baseline, max_variants, bonus), runs
