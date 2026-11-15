"""Nakładka danych na żywo na gotowe warianty.

Wyszukiwanie (RAPTOR) działa na rozkładzie statycznym, bo opóźnienia mogłyby złamać założenie o
niewyprzedzaniu się kursów. Opóźnienia nakładamy dopiero na wynik:

- godzina odjazdu z przystanku wsiadania ma źródło `realtime` (pomiar z pojazdu, jeśli kurs udało się
  dopasować);
- przyjazd na przystanek wysiadania to ten sam rozkład przesunięty o to samo opóźnienie, więc źródło
  `estimated` (prognoza, nie pomiar);
- przesiadka, na którą zostaje mniej niż minuta, dostaje flagę `transfer_at_risk`, a taka, której po
  opóźnieniu nie da się zdążyć, `transfer_missed`. Warianty z zerwaną przesiadką pomijamy, o ile zostaje
  choć jeden wykonalny; w przeciwnym razie pokazujemy je z ostrzeżeniem.

Etykiety wariantów (np. „Wyjdź później”) pozostają policzone z rozkładu. To świadome uproszczenie,
opisane w README.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.clients.ztm_live import LiveDeparture, ZtmLiveClient
from app.schemas.api import RideLegOut, VariantOut, WalkLegOut
from app.services.gtfs_import import parse_trip_id_parts
from app.services.text import plural
from app.services.units import clock_minutes_between

LIVE_HORIZON = timedelta(minutes=90)
RISK_SLACK_S = 60
# Kursy nocne startujące po północy mają w `trip_id` datę dnia rozkładu, a API ZTM podaje rzeczywistą datę
# startu (następny dzień). Takie kursy zaczynają się przed tą godziną.
NIGHT_START_LIMIT_S = 6 * 3600
DAY = timedelta(days=1)

Leg = WalkLegOut | RideLegOut


@dataclass(frozen=True)
class LiveResult:
    used: bool
    note: str


def _ride_legs(variants: list[VariantOut]) -> list[RideLegOut]:
    return [leg for v in variants for leg in v.legs if isinstance(leg, RideLegOut)]


def _elapsed_seconds(start: datetime, end: datetime) -> float:
    return (end.astimezone(UTC) - start.astimezone(UTC)).total_seconds()


def _add_delta(moment: datetime, delta: timedelta) -> datetime:
    return (moment.astimezone(UTC) + delta).astimezone(moment.tzinfo or UTC)


def _within_horizon(variants: list[VariantOut], now: datetime) -> bool:
    horizon = LIVE_HORIZON.total_seconds()
    return any(abs(_elapsed_seconds(now, leg.departs_at)) <= horizon for leg in _ride_legs(variants))


def match_trip(route_id: str, trip_id: str, live: list[LiveDeparture]) -> LiveDeparture | None:
    """Odjazd z danych na żywo odpowiadający kursowi z rozkładu (linia, numer, dzień i godzina startu)."""
    parts = parse_trip_id_parts(trip_id, route_id)
    if parts is None:
        return None
    date, start_sec, number = parts
    for item in live:
        same_trip = (item.route_id, item.trip_number, item.start_sec) == (route_id, number, start_sec)
        same_day = item.start_date == date
        night_run = start_sec < NIGHT_START_LIMIT_S and item.start_date == _next_day(date)
        if same_trip and (same_day or night_run):
            return item
    return None


def _match(leg: RideLegOut, live: list[LiveDeparture]) -> LiveDeparture | None:
    return match_trip(leg.route_id, leg.trip_id, live)


def _next_day(date: str) -> str:
    return (datetime.strptime(date, "%Y%m%d") + DAY).strftime("%Y%m%d")


def _shift(leg: RideLegOut, seconds: int) -> RideLegOut:
    delta = timedelta(seconds=seconds)
    return leg.model_copy(
        update={
            "departs_at": _add_delta(leg.departs_at, delta),
            "arrives_at": _add_delta(leg.arrives_at, delta),
            "source": "realtime",
            "arrival_source": leg.arrival_source
            if leg.arrival_source == "user_rule"
            else ("estimated" if seconds else "scheduled"),
            "delay_seconds": seconds,
        }
    )


def _flag_transfers(legs: list[Leg]) -> list[Leg]:
    flagged: list[Leg] = []
    previous_arrival: datetime | None = None
    walking = 0.0
    for leg in legs:
        if isinstance(leg, WalkLegOut):
            walking += leg.seconds
            flagged.append(leg)
            continue
        if previous_arrival is not None:
            slack = _elapsed_seconds(previous_arrival, leg.departs_at) - walking
            if slack < 0:
                leg = leg.model_copy(update={"transfer_missed": True})
            elif slack < RISK_SLACK_S:
                leg = leg.model_copy(update={"transfer_at_risk": True})
        flagged.append(leg)
        previous_arrival = leg.arrives_at
        walking = 0.0
    return flagged


def _restate(variant: VariantOut, legs: list[Leg]) -> VariantOut:
    rides = [leg for leg in legs if isinstance(leg, RideLegOut)]
    original = [leg for leg in variant.legs if isinstance(leg, RideLegOut)]
    leave_delta = timedelta(seconds=_elapsed_seconds(original[0].departs_at, rides[0].departs_at))
    arrive_delta = timedelta(seconds=_elapsed_seconds(original[-1].arrives_at, rides[-1].arrives_at))
    leave_at = _add_delta(variant.leave_at, leave_delta)
    arrive_at = _add_delta(variant.arrive_at, arrive_delta)
    live = any(leg.source == "realtime" for leg in rides)
    return variant.model_copy(
        update={
            "legs": legs,
            "leave_at": leave_at,
            "arrive_at": arrive_at,
            "duration_minutes": clock_minutes_between(leave_at, arrive_at),
            "source": "realtime" if live else variant.source,
        }
    )


def has_missed_transfer(variant: VariantOut) -> bool:
    return any(isinstance(leg, RideLegOut) and leg.transfer_missed for leg in variant.legs)


def apply_live(
    variants: list[VariantOut], client: ZtmLiveClient, now: datetime
) -> tuple[list[VariantOut], LiveResult]:
    """Zwraca warianty z naniesionymi opóźnieniami oraz opis, co z danych na żywo faktycznie użyto."""
    if not variants:
        return variants, LiveResult(False, "Brak wariantów, więc nie pobierano danych na żywo.")
    if not _within_horizon(variants, now):
        return variants, LiveResult(
            False, "Dane na żywo dotyczą najbliższych 1,5 godziny; pokazuję czasy rozkładowe."
        )

    boarding = {leg.board.id for leg in _ride_legs(variants)}
    live_by_stop = client.many(boarding)
    if all(items is None for items in live_by_stop.values()):
        return variants, LiveResult(False, "Dane na żywo niedostępne; pokazuję czasy rozkładowe.")

    matched = 0
    result: list[VariantOut] = []
    for variant in variants:
        legs: list[Leg] = []
        any_live = False
        for leg in variant.legs:
            if isinstance(leg, RideLegOut):
                hit = _match(leg, live_by_stop.get(leg.board.id) or [])
                if hit is not None and hit.realtime:
                    leg = _shift(leg, hit.delay_seconds)
                    matched += 1
                    any_live = True
            legs.append(leg)
        result.append(_restate(variant, _flag_transfers(legs)) if any_live else variant)

    if matched == 0:
        return result, LiveResult(False, "Dla tych kursów brak pomiaru na żywo; pokazuję czasy rozkładowe.")

    note = (
        f"Dane na żywo dla {plural(matched, 'odcinka', 'odcinków', 'odcinków')} (pomiar z pojazdu). "
        "Przyjazd i dalsza trasa to prognoza "
        "oparta na tym opóźnieniu, a pozostałe odcinki mają czasy rozkładowe."
    )
    feasible = [v for v in result if not has_missed_transfer(v)]
    if feasible and len(feasible) < len(result):
        skipped = plural(len(result) - len(feasible), "wariant", "warianty", "wariantów")
        note += f" Pominięto {skipped} z zerwaną przesiadką."
        result = feasible
    elif not feasible:
        note += " Uwaga: opóźnienia zrywają przesiadki we wszystkich wariantach."
    return result, LiveResult(True, note)
