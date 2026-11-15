"""Reguły użytkownika przy zapisanej trasie: wiedza lokalna („linia 122 rano stoi w korku”).

Rodzaje reguł (dla linii o podanym numerze, opcjonalnie tylko w wybranych godzinach i dniach tygodnia):

- `penalty`: dolicza minuty do przejazdu tą linią. Wyszukiwanie działa na rozkładzie, w którym przyjazdy tych
  kursów są późniejsze o karę, więc ranking i przesiadki są liczone uczciwie, a alternatywne linie mogą
  wygrać; odcinek ma źródło czasu `user_rule`;
- `avoid`: kursy tej linii są wyłączone z wyszukiwania (gdy bez nich nie ma połączeń, wracamy do rozkładu
  bez tej reguły i ostrzegamy);
- `prefer`: wariant z tą linią jest traktowany przy porządkowaniu jak szybszy o `minutes` (bonus tylko do
  kolejności i etykiety, czasy pokazujemy prawdziwe) i dostaje oznaczenie. Wariant musi jednak istnieć wśród
  znalezionych połączeń, reguła nie wymusza linii, która jest dużo wolniejsza.

Reguła obowiązuje dla kursu, jeśli działa o godzinie jego pierwszego odjazdu (przybliżenie).
"""

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime, time

from app.services.raptor import Journey, RideLeg
from app.services.timetable import Pattern, Timetable, Trip

KIND_PENALTY = "penalty"
KIND_AVOID = "avoid"
KIND_PREFER = "prefer"


@dataclass(frozen=True)
class Rule:
    kind: str
    line: str
    minutes: int = 0
    from_time: time | None = None
    to_time: time | None = None
    days: frozenset[int] = frozenset()  # dni tygodnia 1 = poniedziałek ... 7 = niedziela; puste = codziennie
    note: str = ""

    def applies(self, moment: datetime) -> bool:
        """Czy reguła obowiązuje o danej godzinie i w danym dniu (okno może przechodzić przez północ)."""
        if self.days and moment.isoweekday() not in self.days:
            return False
        if self.from_time is None or self.to_time is None:
            return True
        clock = moment.time().replace(second=0, microsecond=0)
        if self.from_time <= self.to_time:
            return self.from_time <= clock <= self.to_time
        return clock >= self.from_time or clock <= self.to_time


def describe(rule: Rule) -> str:
    base = {
        KIND_PENALTY: f"Linia {rule.line}: +{rule.minutes} min wg Twojej reguły",
        KIND_AVOID: f"Linia {rule.line}: unikana wg Twojej reguły",
        KIND_PREFER: f"Linia {rule.line}: preferowana wg Twojej reguły",
    }[rule.kind]
    return f"{base} ({rule.note})" if rule.note else base


class RuleSet:
    """Reguły razem z tym, czego potrzeba do ich oceny: numer linii kursu i czas lokalny dnia rozkładu."""

    def __init__(
        self,
        rules: list[Rule],
        line_of: Callable[[str], str],
        local_time: Callable[[int], datetime],
    ) -> None:
        self._rules = rules
        self._line_of = line_of
        self._local = local_time

    def __bool__(self) -> bool:
        return bool(self._rules)

    @property
    def has_avoid(self) -> bool:
        return any(rule.kind == KIND_AVOID for rule in self._rules)

    def timetable(self, tt: Timetable, include_avoid: bool = True) -> Timetable:
        """Rozkład z naniesionymi karami (późniejsze przyjazdy) i bez kursów unikanych linii."""
        patterns = [self._pattern(pattern, include_avoid) for pattern in tt.patterns]
        return replace(tt, patterns=patterns)

    def _pattern(self, pattern: Pattern, include_avoid: bool) -> Pattern:
        line = self._line_of(pattern.route_id)
        relevant = [
            r
            for r in self._rules
            if r.line == line and (r.kind == KIND_PENALTY or (r.kind == KIND_AVOID and include_avoid))
        ]
        if not relevant:
            return pattern
        trips: list[Trip] = []
        for trip in pattern.trips:
            active = [r for r in relevant if r.applies(self._local(trip.departures[0]))]
            if any(r.kind == KIND_AVOID for r in active):
                continue
            penalties = [r for r in active if r.kind == KIND_PENALTY]
            if not penalties:
                trips.append(trip)
                continue
            seconds = sum(r.minutes for r in penalties) * 60
            trips.append(
                replace(
                    trip,
                    arrivals=tuple(arrival + seconds for arrival in trip.arrivals),
                    rule_seconds=seconds,
                    rule_notes=tuple(describe(r) for r in penalties),
                )
            )
        rebuilt = Pattern(pattern.route_id, pattern.stops, pattern.can_board, pattern.can_alight, trips)
        rebuilt.finalize()
        return rebuilt

    def preference_bonus(self, journey: Journey) -> tuple[int, tuple[str, ...]]:
        """Bonus (sekundy) i opisy reguł `prefer`, które pasują do przejazdów w połączeniu."""
        bonus = 0
        notes: list[str] = []
        for leg in journey.legs:
            if not isinstance(leg, RideLeg):
                continue
            moment = self._local(leg.departure)
            line = self._line_of(leg.route_id)
            for rule in self._rules:
                if rule.kind == KIND_PREFER and rule.line == line and rule.applies(moment):
                    bonus = max(bonus, rule.minutes * 60)
                    notes.append(describe(rule))
        return bonus, tuple(dict.fromkeys(notes))
