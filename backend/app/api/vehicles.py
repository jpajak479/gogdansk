"""Pozycje pojazdów na żywo (do pokazania na mapie)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_catalog, get_live
from app.clients.ztm_live import LiveUnavailableError, VehiclePosition, ZtmLiveClient
from app.errors import ApiError
from app.schemas.api import VehicleOut
from app.services.catalog import TimetableCatalog, TimetableUnavailableError

router = APIRouter(tags=["vehicles"])
MAX_VEHICLES = 800


@router.get("/vehicles", response_model=list[VehicleOut])
def vehicles(
    live: Annotated[ZtmLiveClient | None, Depends(get_live)],
    catalog: Annotated[TimetableCatalog, Depends(get_catalog)],
    lines: Annotated[
        str | None, Query(min_length=1, max_length=60, description="Numery linii po przecinku")
    ] = None,
    south: Annotated[float | None, Query(ge=-90, le=90)] = None,
    west: Annotated[float | None, Query(ge=-180, le=180)] = None,
    north: Annotated[float | None, Query(ge=-90, le=90)] = None,
    east: Annotated[float | None, Query(ge=-180, le=180)] = None,
) -> list[VehicleOut]:
    """Aktualne pozycje pojazdów: wybranych linii (`lines=122,6`) i/lub z prostokąta widocznego na mapie.

    Trzeba podać `lines` albo komplet `south`, `west`, `north`, `east` (widok mapy).
    """
    if live is None:
        raise ApiError(503, "live_disabled", "Dane na żywo są wyłączone")
    bounds: tuple[float, float, float, float] | None = None
    if south is not None and west is not None and north is not None and east is not None:
        bounds = (south, west, north, east)
    elif any(v is not None for v in (south, west, north, east)):
        raise ApiError(422, "invalid_bounds", "Podaj komplet: south, west, north, east")
    if lines is None and bounds is None:
        raise ApiError(422, "missing_filter", "Podaj `lines` albo obszar mapy (south, west, north, east)")
    wanted = {part.strip().upper() for part in (lines or "").split(",") if part.strip()}
    if lines is not None and (not wanted or len(wanted) > 10):
        raise ApiError(422, "invalid_lines", "Podaj od 1 do 10 numerów linii")
    try:
        positions = live.vehicles()
    except LiveUnavailableError as error:
        raise ApiError(503, "live_unavailable", "Dane na żywo chwilowo niedostępne") from error
    chosen = [
        v
        for v in positions
        if (lines is None or v.line.upper() in wanted) and (bounds is None or _inside(v.lat, v.lon, bounds))
    ][:MAX_VEHICLES]
    return [_to_out(v, catalog) for v in chosen]


def _to_out(v: VehiclePosition, catalog: TimetableCatalog) -> VehicleOut:
    try:
        kind = catalog.vehicle_kind(v.line, v.route_id)
    except TimetableUnavailableError:
        kind = None  # bez rozkładu pojazdy nadal się pokazują, a rodzaj zgaduje frontend
    return VehicleOut(
        vehicle_id=v.vehicle_id,
        line=v.line,
        headsign=v.headsign,
        lat=v.lat,
        lon=v.lon,
        delay_seconds=v.delay_seconds,
        speed_kmh=v.speed_kmh,
        direction=v.direction,
        updated_at=v.updated_at,
        kind=kind,
    )


def _inside(lat: float, lon: float, bounds: tuple[float, float, float, float]) -> bool:
    south, west, north, east = bounds
    return south <= lat <= north and west <= lon <= east
