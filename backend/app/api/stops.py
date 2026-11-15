"""Przystanki: wyszukiwanie po nazwie, w okolicy punktu i tablica odjazdów."""

from collections.abc import Callable
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import StringConstraints

from app.api.deps import get_catalog, get_clock, get_live
from app.clients.ztm_live import ZtmLiveClient
from app.errors import ApiError, timetable_unavailable
from app.schemas.api import NearbyStopOut, StopDeparturesOut, StopGroupOut
from app.services.catalog import OutsideTimetableError, TimetableCatalog, TimetableUnavailableError
from app.services.stop_board import nearby_stops, stop_departures

router = APIRouter(prefix="/stops", tags=["stops"])
Catalog = Annotated[TimetableCatalog, Depends(get_catalog)]
Clock = Annotated[Callable[[], datetime], Depends(get_clock)]
Live = Annotated[ZtmLiveClient | None, Depends(get_live)]


def _catalog_error(error: Exception) -> ApiError:
    if isinstance(error, OutsideTimetableError):
        return ApiError(
            422, "outside_timetable", f"Rozkład obejmuje dni {error.first_date}–{error.last_date} (RRRRMMDD)."
        )
    return timetable_unavailable(error)


@router.get("/search", response_model=list[StopGroupOut])
def search_stops(
    catalog: Catalog,
    q: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=60), Query()],
    limit: Annotated[int, Query(ge=1, le=20)] = 10,
) -> list[StopGroupOut]:
    """Przystanki (grupy słupków o tej samej nazwie) pasujące do tekstu, bez względu na polskie znaki."""
    try:
        groups = catalog.search_stops(q, limit)
    except TimetableUnavailableError as error:
        raise _catalog_error(error) from error
    return [StopGroupOut(name=g.name, lat=g.lat, lon=g.lon, stop_count=g.stop_count) for g in groups]


@router.get("/in-bounds", response_model=list[StopGroupOut])
def in_bounds(
    catalog: Catalog,
    south: Annotated[float, Query(ge=-90, le=90)],
    west: Annotated[float, Query(ge=-180, le=180)],
    north: Annotated[float, Query(ge=-90, le=90)],
    east: Annotated[float, Query(ge=-180, le=180)],
    limit: Annotated[int, Query(ge=1, le=600)] = 300,
) -> list[StopGroupOut]:
    """Przystanki w widocznym obszarze mapy (frontend pyta o nie dopiero po przybliżeniu)."""
    if south >= north or west >= east:
        raise ApiError(422, "invalid_bounds", "Obszar mapy musi mieć dodatnią szerokość i wysokość")
    try:
        groups = catalog.stops_in_bounds(south, west, north, east, limit)
    except TimetableUnavailableError as error:
        raise _catalog_error(error) from error
    return [StopGroupOut(name=g.name, lat=g.lat, lon=g.lon, stop_count=g.stop_count) for g in groups]


@router.get("/nearby", response_model=list[NearbyStopOut])
def nearby(
    catalog: Catalog,
    clock: Clock,
    live: Live,
    lat: Annotated[float, Query(ge=-90, le=90)],
    lon: Annotated[float, Query(ge=-180, le=180)],
    radius: Annotated[int, Query(ge=50, le=2000, description="Promień w metrach")] = 600,
    limit: Annotated[int, Query(ge=1, le=15)] = 6,
    depart_at: datetime | None = None,
) -> list[NearbyStopOut]:
    """Najbliższe przystanki od punktu, z liniami i najbliższymi odjazdami (z opóźnieniami, jeśli są dane)."""
    try:
        return nearby_stops(catalog, lat, lon, radius, limit, depart_at, clock(), live)
    except (OutsideTimetableError, TimetableUnavailableError) as error:
        raise _catalog_error(error) from error


@router.get("/{stop_id}/departures", response_model=StopDeparturesOut)
def departures(
    stop_id: int,
    catalog: Catalog,
    clock: Clock,
    live: Live,
    limit: Annotated[int, Query(ge=1, le=20)] = 8,
    depart_at: datetime | None = None,
) -> StopDeparturesOut:
    """Najbliższe odjazdy z jednego przystanku (słupka)."""
    try:
        board = stop_departures(catalog, stop_id, depart_at, clock(), limit, live)
    except (OutsideTimetableError, TimetableUnavailableError) as error:
        raise _catalog_error(error) from error
    if board is None:
        raise ApiError(404, "stop_not_found", "Nie ma takiego przystanku")
    return board
