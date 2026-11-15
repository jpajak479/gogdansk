"""Tablica przystanku: najbliższe odjazdy z rozkładu, z opóźnieniami z danych na żywo i szukanie w okolicy."""

from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.clients.ztm_live import LiveDeparture, ZtmLiveClient
from app.schemas.api import DepartureOut, NearbyStopOut, StopDeparturesOut, StopRef
from app.services.catalog import TimetableCatalog
from app.services.geo import haversine_m, walk_seconds
from app.services.journey_service import local_datetime, service_seconds, to_warsaw
from app.services.live_overlay import match_trip
from app.services.timetable import Timetable
from app.services.units import ceil_minutes

HORIZON_S = 2 * 3600
DEFAULT_LIMIT = 6


@dataclass(frozen=True)
class ScheduledDeparture:
    route_id: str
    trip_id: str
    seconds: int  # od początku dnia rozkładu zapytania


def upcoming(
    tt: Timetable, stop_id: int, now_sec: int, horizon_s: int = HORIZON_S
) -> list[ScheduledDeparture]:
    """Odjazdy z przystanku (tylko z dozwolonym wsiadaniem) w ciągu `horizon_s`, od najwcześniejszego."""
    found: list[ScheduledDeparture] = []
    for pattern_index, pos in tt.stop_patterns.get(stop_id, ()):
        pattern = tt.patterns[pattern_index]
        if not pattern.can_board[pos]:
            continue
        column = pattern.departures_at[pos]
        for index in range(bisect_left(column, now_sec), bisect_right(column, now_sec + horizon_s)):
            found.append(ScheduledDeparture(pattern.route_id, pattern.trips[index].trip_id, column[index]))
    return sorted(found, key=lambda d: d.seconds)


def lines_at(tt: Timetable, catalog: TimetableCatalog, stop_id: int) -> list[str]:
    """Numery linii, które zabierają pasażerów z tego przystanku."""
    names = {
        catalog.route_info(tt.patterns[pi].route_id).short_name
        for pi, pos in tt.stop_patterns.get(stop_id, ())
        if tt.patterns[pi].can_board[pos]
    }
    return sorted(names, key=lambda name: (len(name), name))


def _present(
    catalog: TimetableCatalog,
    service_date: str,
    moment: datetime,
    scheduled: ScheduledDeparture,
    live: list[LiveDeparture] | None,
) -> DepartureOut:
    info = catalog.route_info(scheduled.route_id)
    planned = local_datetime(service_date, scheduled.seconds)
    hit = match_trip(scheduled.route_id, scheduled.trip_id, live or [])
    measured = hit is not None and hit.realtime
    delay = hit.delay_seconds if hit is not None and measured else None
    expected = planned + timedelta(seconds=delay or 0)
    return DepartureOut(
        line=info.short_name,
        route_id=scheduled.route_id,
        kind="tram" if info.kind == "tram" else "bus",
        headsign=catalog.headsign(scheduled.trip_id),
        trip_id=scheduled.trip_id,
        scheduled_at=planned,
        expected_at=expected,
        delay_seconds=delay,
        minutes_until=max(0, round((expected - moment).total_seconds() / 60)),
        source="realtime" if measured else "scheduled",
    )


def _departures(
    catalog: TimetableCatalog,
    tt: Timetable,
    service_date: str,
    moment: datetime,
    stop_id: int,
    limit: int,
    live: list[LiveDeparture] | None,
) -> list[DepartureOut]:
    now_sec = service_seconds(service_date, moment)
    items = upcoming(tt, stop_id, now_sec)
    presented = [_present(catalog, service_date, moment, d, live) for d in items[: limit * 3]]
    return sorted(presented, key=lambda d: d.expected_at)[:limit]


def stop_departures(
    catalog: TimetableCatalog,
    stop_id: int,
    at: datetime | None,
    now: datetime,
    limit: int,
    client: ZtmLiveClient | None,
) -> StopDeparturesOut | None:
    """Odjazdy z jednego przystanku (słupka); None, gdy przystanek nie istnieje."""
    moment = to_warsaw(at, now)
    service_date = moment.strftime("%Y%m%d")
    tt = catalog.timetable(service_date)
    stop = tt.stops.get(stop_id)
    if stop is None:
        return None
    live_items, note = _live_for(client, [stop_id], moment, now)
    return StopDeparturesOut(
        stop=StopRef(id=stop.stop_id, name=stop.name, lat=stop.lat, lon=stop.lon),
        at=moment.replace(microsecond=0),
        live=live_items.get(stop_id) is not None,
        live_note=note,
        departures=_departures(catalog, tt, service_date, moment, stop_id, limit, live_items.get(stop_id)),
    )


def _live_for(
    client: ZtmLiveClient | None, stop_ids: list[int], moment: datetime, now: datetime
) -> tuple[dict[int, list[LiveDeparture] | None], str | None]:
    if client is None:
        return {}, "Czasy rozkładowe (dane na żywo wyłączone)."
    if abs(moment - now) > timedelta(minutes=90):
        return {}, "Dane na żywo dotyczą najbliższych 1,5 godziny; pokazuję czasy rozkładowe."
    loaded = client.many(stop_ids)
    if all(items is None for items in loaded.values()):
        return {}, "Dane na żywo niedostępne; pokazuję czasy rozkładowe."
    return loaded, None


def _street_seconds(
    catalog: TimetableCatalog, lat: float, lon: float, tt: Timetable, within: list[tuple[float, int]]
) -> dict[int, int] | None:
    """Czas dojścia po ulicach do przystanków z listy; `None`, gdy brak grafu albo punkt jest poza siecią."""
    walker = catalog.walker()
    if walker is None:
        return None
    points = {stop_id: (tt.stops[stop_id].lat, tt.stops[stop_id].lon) for _, stop_id in within}
    return walker.nearby(lat, lon, points)


def nearby_stops(
    catalog: TimetableCatalog,
    lat: float,
    lon: float,
    radius_m: int,
    limit: int,
    at: datetime | None,
    now: datetime,
    client: ZtmLiveClient | None,
    departures_per_stop: int = 3,
) -> list[NearbyStopOut]:
    """Najbliższe przystanki (słupki) z liniami i najbliższymi odjazdami: skąd, którą linią i za ile."""
    moment = to_warsaw(at, now)
    service_date = moment.strftime("%Y%m%d")
    tt = catalog.timetable(service_date)
    close = sorted(
        (
            (haversine_m(lat, lon, stop.lat, stop.lon), stop_id)
            for stop_id, stop in tt.stops.items()
            if stop_id in tt.stop_patterns
        )
    )
    within = [(distance, stop_id) for distance, stop_id in close if distance <= radius_m]
    street = _street_seconds(catalog, lat, lon, tt, within)
    if street is None:
        chosen = within[:limit]
        street = {}
    else:
        # Liczy się czas po ulicach: przystanek za kanałem nie wypycha tego po tej samej stronie rzeki.
        # Poza zasięgiem marszu (15 min, ok. 1,1 km) przystanki znikają, także przy większym `radius`.
        ranked = sorted(
            ((street[stop_id], distance, stop_id) for distance, stop_id in within if stop_id in street)
        )
        chosen = [(distance, stop_id) for _, distance, stop_id in ranked[:limit]]
    live_items, _ = _live_for(client, [stop_id for _, stop_id in chosen], moment, now)
    result: list[NearbyStopOut] = []
    for distance, stop_id in chosen:
        stop = tt.stops[stop_id]
        seconds = street.get(stop_id, walk_seconds(distance))
        result.append(
            NearbyStopOut(
                id=stop_id,
                name=stop.name,
                lat=stop.lat,
                lon=stop.lon,
                distance_m=round(distance),
                walk_seconds=seconds,
                walk_minutes=ceil_minutes(seconds),
                lines=lines_at(tt, catalog, stop_id),
                live=live_items.get(stop_id) is not None,
                departures=_departures(
                    catalog, tt, service_date, moment, stop_id, departures_per_stop, live_items.get(stop_id)
                ),
            )
        )
    return result
