"""Planowanie przejazdu dla API: wybór dnia rozkładu, wyszukiwanie wariantów i opis czytelny dla klienta."""

from datetime import UTC, datetime, timedelta
from itertools import pairwise
from typing import Literal

from app.clients.ztm_live import ZtmLiveClient
from app.schemas.api import JourneysOut, PathStopOut, RideLegOut, StopRef, VariantOut, WalkLegOut
from app.services.catalog import TimetableCatalog
from app.services.explain import explain
from app.services.geo import haversine_m, walk_seconds
from app.services.journey_search import SearchResult, Variant, search_variants
from app.services.live_overlay import apply_live
from app.services.raptor import RideLeg, WalkLeg
from app.services.rules import Rule, RuleSet
from app.services.timetable import WARSAW as WARSAW
from app.services.timetable import Timetable, service_day_start
from app.services.units import ceil_minutes, clock_minutes_between
from app.services.walker import Walker

Point = tuple[float, float]


def local_datetime(service_date: str, seconds: int) -> datetime:
    """Czas lokalny (Europa/Warszawa) dla `seconds` od początku dnia rozkładu; może wyjść poza 24:00."""
    return (service_day_start(service_date) + timedelta(seconds=seconds)).astimezone(WARSAW)


def service_seconds(service_date: str, moment: datetime) -> int:
    """Sekundy od początku dnia rozkładu do `moment` (odwrotność `local_datetime`)."""
    return round((moment.astimezone(UTC) - service_day_start(service_date)).total_seconds())


def to_warsaw(moment: datetime | None, now: datetime) -> datetime:
    """Czas zapytania w Warszawie: brak = teraz, czas bez strefy traktujemy jako lokalny."""
    if moment is None:
        return now.astimezone(WARSAW)
    if moment.tzinfo is None:
        return moment.replace(tzinfo=WARSAW)
    return moment.astimezone(WARSAW)


def _stop_point(tt: Timetable, stop_id: int) -> Point:
    return tt.stops[stop_id].lat, tt.stops[stop_id].lon


def _stop_ref(tt: Timetable, stop_id: int) -> StopRef:
    stop = tt.stops[stop_id]
    return StopRef(id=stop.stop_id, name=stop.name, lat=stop.lat, lon=stop.lon)


def _ride_shape(catalog: TimetableCatalog, tt: Timetable, leg: RideLeg) -> list[tuple[float, float]]:
    board, alight = tt.stops[leg.board_stop], tt.stops[leg.alight_stop]
    path = catalog.ride_path(leg.trip_id, (board.lat, board.lon), (alight.lat, alight.lon))
    return [] if path is None else _dedupe(path)


def _dedupe(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Zaokrągla do 5 miejsc (ok. 1 m) i usuwa kolejne identyczne punkty."""
    rounded = [(round(lat, 5), round(lon, 5)) for lat, lon in points]
    return [p for i, p in enumerate(rounded) if i == 0 or p != rounded[i - 1]]


def _walk_geometry(
    walker: Walker | None,
    start: Point,
    end: Point,
    seconds: int,
    via: Point | None,
) -> tuple[list[tuple[float, float]], Literal["streets", "straight_line"]]:
    """Droga pieszo do narysowania: po ulicach, a gdy się nie da, prosta.

    Gdy jest punkt „Przez” (podany tylko dla odcinków z początkiem lub końcem w punkcie, nie w przystanku)
    i czas odcinka pasuje do drogi przez C (remis też), rysujemy ją przez pinezkę C.
    """

    def time_between(a: Point, b: Point) -> int:
        return walker.between(a, b)[0] if walker else walk_seconds(haversine_m(*a, *b))

    points: list[Point] = [start, end]
    if via is not None:
        direct = time_between(start, end)
        through = time_between(start, via) + time_between(via, end)
        if abs(seconds - through) <= abs(seconds - direct):
            points = [start, via, end]
    if walker is None:
        return points, "straight_line"
    path: list[tuple[float, float]] = []
    for a, b in pairwise(points):
        part = walker.path(a, b)
        if part is None:
            return points, "straight_line"
        path.extend(part if not path else part[1:])
    return path, "streets"


def present_variant(
    catalog: TimetableCatalog,
    tt: Timetable,
    service_date: str,
    variant: Variant,
    origin: Point | None = None,
    destination: Point | None = None,
    via: Point | None = None,
    walker: Walker | None = None,
) -> VariantOut:
    legs: list[WalkLegOut | RideLegOut] = []
    walk_minutes = 0
    for leg in variant.journey.legs:
        if isinstance(leg, WalkLeg):
            if leg.seconds == 0 and (leg.from_stop is None or leg.to_stop is None):
                continue  # zerowe dojście do/z przystanku nie jest wartą pokazania częścią trasy
            minutes = ceil_minutes(leg.seconds)
            walk_minutes += minutes
            start = origin if leg.from_stop is None else _stop_point(tt, leg.from_stop)
            end = destination if leg.to_stop is None else _stop_point(tt, leg.to_stop)
            path: list[tuple[float, float]] = []
            method: Literal["streets", "straight_line"] = "straight_line"
            if start is not None and end is not None:
                touches_c = leg.from_stop is None or leg.to_stop is None
                path, method = _walk_geometry(walker, start, end, leg.seconds, via if touches_c else None)
            legs.append(
                WalkLegOut(
                    from_name=None if leg.from_stop is None else tt.stops[leg.from_stop].name,
                    to_name=None if leg.to_stop is None else tt.stops[leg.to_stop].name,
                    minutes=minutes,
                    seconds=leg.seconds,
                    path=_dedupe(path),
                    method=method,
                )
            )
        else:
            assert isinstance(leg, RideLeg)
            info = catalog.route_info(leg.route_id)
            legs.append(
                RideLegOut(
                    line=info.short_name,
                    route_id=leg.route_id,
                    kind="tram" if info.kind == "tram" else "bus",
                    headsign=catalog.headsign(leg.trip_id),
                    board=_stop_ref(tt, leg.board_stop),
                    alight=_stop_ref(tt, leg.alight_stop),
                    departs_at=local_datetime(service_date, leg.departure),
                    arrives_at=local_datetime(service_date, leg.arrival),
                    arrival_source="user_rule" if leg.rule_seconds else "scheduled",
                    rule_minutes=round(leg.rule_seconds / 60),
                    path=[
                        PathStopOut(
                            id=stop_id,
                            name=tt.stops[stop_id].name,
                            lat=tt.stops[stop_id].lat,
                            lon=tt.stops[stop_id].lon,
                            at=local_datetime(service_date, at),
                        )
                        for stop_id, at in leg.path
                    ],
                    shape=_ride_shape(catalog, tt, leg),
                    trip_id=leg.trip_id,
                    service_date=leg.service_date or service_date,
                )
            )
    leave_at = local_datetime(service_date, variant.leave_time)
    arrive_at = local_datetime(service_date, variant.arrival_time)
    return VariantOut(
        leave_at=leave_at,
        arrive_at=arrive_at,
        duration_minutes=clock_minutes_between(leave_at, arrive_at),
        transfers=variant.transfers,
        walk_minutes=walk_minutes,
        labels=list(variant.labels),
        notes=list(variant.notes),
        source="user_rule"
        if variant.notes
        and any(isinstance(leg, RideLeg) and leg.rule_seconds for leg in variant.journey.legs)
        else "scheduled",
        legs=legs,
    )


def plan_journeys(
    catalog: TimetableCatalog,
    origin: Point,
    destination: Point,
    depart_at: datetime | None,
    window_minutes: int,
    now: datetime,
    live: ZtmLiveClient | None = None,
    rules: list[Rule] | None = None,
    via: Point | None = None,
) -> tuple[JourneysOut, Timetable, SearchResult]:
    """Szuka wariantów; zgłasza wyjątki katalogu i `NoStopsNearbyError` do obsłużenia przez warstwę HTTP."""
    moment = to_warsaw(depart_at, now)
    service_date = moment.strftime("%Y%m%d")
    start = service_seconds(service_date, moment)
    tt = catalog.timetable(service_date)
    rule_set = RuleSet(
        rules or [],
        line_of=lambda route_id: catalog.route_info(route_id).short_name,
        local_time=lambda seconds: local_datetime(service_date, seconds),
    )
    result = search_variants(
        tt,
        origin,
        destination,
        start,
        window=window_minutes * 60,
        rules=rule_set or None,
        via=via,
        walker=catalog.walker(),
    )
    walker = catalog.walker()
    variants = [
        present_variant(catalog, tt, service_date, v, origin, destination, via, walker)
        for v in result.variants
    ]
    live_used, live_note = False, "Czasy rozkładowe (dane na żywo wyłączone)."
    if live is not None:
        variants, outcome = apply_live(variants, live, now)
        live_used, live_note = outcome.used, outcome.note
    baseline = next((v for v in variants if "baseline" in v.labels), None)
    variants = [v.model_copy(update={"explanation": explain(v, baseline)}) for v in variants]
    out = JourneysOut(
        depart_at=moment.replace(microsecond=0),
        window_minutes=result.window // 60,
        live=live_used,
        live_note=live_note,
        rules_applied=len(rules or []),
        rules_note="Każdy wariant zawiera linię, której unikasz, więc pokazuję je wszystkie."
        if result.avoid_conflict
        else None,
        origin_stops=result.origin_stops,
        destination_stops=result.destination_stops,
        walk_only_minutes=(
            None if result.walk_only_seconds is None else ceil_minutes(result.walk_only_seconds)
        ),
        variants=variants,
    )
    return out, tt, result
