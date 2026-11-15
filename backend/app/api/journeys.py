"""Wyszukiwanie wariantów przejazdu między dwoma punktami."""

from collections.abc import Callable
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_catalog, get_clock, get_live
from app.clients.ztm_live import ZtmLiveClient
from app.errors import ApiError, timetable_unavailable
from app.schemas.api import JourneysOut
from app.services.catalog import OutsideTimetableError, TimetableCatalog, TimetableUnavailableError
from app.services.journey_search import NoStopsNearbyError
from app.services.journey_service import Point, plan_journeys
from app.services.rules import Rule

router = APIRouter(tags=["journeys"])

Lat = Annotated[float, Query(ge=-90, le=90)]
Lon = Annotated[float, Query(ge=-180, le=180)]


def run_plan(
    catalog: TimetableCatalog,
    origin: Point,
    destination: Point,
    depart_at: datetime | None,
    window: int,
    now: datetime,
    live: ZtmLiveClient | None = None,
    rules: list[Rule] | None = None,
    via: Point | None = None,
) -> JourneysOut:
    """Tłumaczy błędy domenowe planowania na błędy HTTP."""
    if origin == destination:
        raise ApiError(422, "same_place", "Start i cel muszą być różnymi miejscami")
    if via is not None and via in (origin, destination):
        raise ApiError(422, "same_place", "Punkt pośredni musi różnić się od startu i celu")
    try:
        out, _, _ = plan_journeys(catalog, origin, destination, depart_at, window, now, live, rules, via)
    except TimetableUnavailableError as error:
        raise timetable_unavailable(error) from error
    except OutsideTimetableError as error:
        raise ApiError(
            422,
            "outside_timetable",
            f"Rozkład obejmuje dni {error.first_date}–{error.last_date} (RRRRMMDD).",
        ) from error
    except NoStopsNearbyError as error:
        places = {"origin": "startu", "destination": "celu", "via": "pośredniego"}
        place = places.get(error.which, "celu")
        raise ApiError(
            422, f"no_stops_near_{error.which}", f"W okolicy punktu {place} nie ma przystanków ZTM."
        ) from error
    return out


@router.get("/journeys", response_model=JourneysOut)
def journeys(
    catalog: Annotated[TimetableCatalog, Depends(get_catalog)],
    clock: Annotated[Callable[[], datetime], Depends(get_clock)],
    live: Annotated[ZtmLiveClient | None, Depends(get_live)],
    from_lat: Lat,
    from_lon: Lon,
    to_lat: Lat,
    to_lon: Lon,
    via_lat: Lat | None = None,
    via_lon: Lon | None = None,
    depart_at: datetime | None = None,
    window: Annotated[int, Query(ge=10, le=120, description="Okno w minutach")] = 45,
) -> JourneysOut:
    """Warianty przejazdu dla wyjścia w oknie czasu od `depart_at` (domyślnie teraz)."""
    if (via_lat is None) != (via_lon is None):
        raise ApiError(
            422,
            "incomplete_via",
            "Podaj obie współrzędne punktu pośredniego (via_lat i via_lon)",
        )
    via = (via_lat, via_lon) if via_lat is not None and via_lon is not None else None
    return run_plan(
        catalog,
        (from_lat, from_lon),
        (to_lat, to_lon),
        depart_at,
        window,
        clock(),
        live,
        via=via,
    )
