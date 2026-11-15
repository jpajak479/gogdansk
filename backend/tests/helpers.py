"""Pomocnicze konstruktory rozkładu do testów algorytmu."""

from app.services.timetable import StopInfo, Timetable, TripSpec, build_timetable


def trip(
    trip_id: str,
    stops: list[int],
    times: list[int],
    route_id: str = "R",
    board: list[bool] | None = None,
    alight: list[bool] | None = None,
) -> TripSpec:
    """Kurs z jednym czasem na przystanek (przyjazd = odjazd)."""
    return TripSpec(
        trip_id=trip_id,
        route_id=route_id,
        stops=tuple(stops),
        arrivals=tuple(times),
        departures=tuple(times),
        can_board=tuple(board or [True] * len(stops)),
        can_alight=tuple(alight or [True] * len(stops)),
    )


def timetable(trips: list[TripSpec], footpaths: dict[int, list[tuple[int, int]]] | None = None) -> Timetable:
    stops = {s: StopInfo(s, f"Przystanek {s}", 54.0, 18.0) for t in trips for s in t.stops}
    return build_timetable(trips, footpaths, stops, "20261113")


ORIGIN = (54.3500, 18.6400)
DESTINATION = (54.3700, 18.6100)


def world(
    trips: list[TripSpec],
    coords: dict[int, tuple[float, float]],
    footpaths: dict[int, list[tuple[int, int]]] | None = None,
) -> Timetable:
    """Rozkład z prawdziwymi współrzędnymi przystanków (potrzebnymi do szukania w okolicy punktu)."""
    stops = {s: StopInfo(s, f"Przystanek {s}", lat, lon) for s, (lat, lon) in coords.items()}
    return build_timetable(trips, footpaths, stops, "20261113")
