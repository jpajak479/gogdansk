"""Miejsca: podpowiedzi dla pola „skąd/dokąd” (przystanki ZTM + ulice i obiekty z OpenStreetMap)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import StringConstraints

from app.api.deps import get_catalog, get_geocoder
from app.clients.geocoder import Geocoder, GeocoderUnavailableError
from app.errors import ApiError
from app.schemas.api import PlaceOut, PlacesOut
from app.services.catalog import TimetableCatalog
from app.services.place_search import find_places

router = APIRouter(prefix="/places", tags=["places"])


@router.get("/search", response_model=PlacesOut)
def search_places(
    catalog: Annotated[TimetableCatalog, Depends(get_catalog)],
    geocoder: Annotated[Geocoder | None, Depends(get_geocoder)],
    q: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80), Query()],
    limit: Annotated[int, Query(ge=1, le=10)] = 8,
) -> PlacesOut:
    """Miejsca pasujące do tekstu: najpierw obiekty i adresy, potem przystanki.

    Obiekt lub ulicę można wpisać zamiast przystanku; trasa liczy dojście pieszo do najbliższych przystanków.
    Gdy geokoder nie działa, zwracamy same przystanki i `geocoder_available: false`.
    """
    places, available = find_places(catalog, geocoder, q, limit)
    return PlacesOut(places=places, geocoder_available=available)


@router.get("/reverse", response_model=PlaceOut)
def reverse_place(
    geocoder: Annotated[Geocoder | None, Depends(get_geocoder)],
    lat: Annotated[float, Query(ge=-90, le=90)],
    lon: Annotated[float, Query(ge=-180, le=180)],
) -> PlaceOut:
    """Nazwa miejsca w punkcie (np. po kliknięciu w mapę); gdy jej nie ma, 404."""
    if geocoder is None:
        raise ApiError(503, "geocoder_disabled", "Geokodowanie jest wyłączone")
    try:
        found = geocoder.reverse(lat, lon)
    except GeocoderUnavailableError as error:
        raise ApiError(503, "geocoder_unavailable", "Geokoder chwilowo niedostępny") from error
    if found is None:
        raise ApiError(404, "place_not_found", "Nie znaleziono miejsca w tym punkcie")
    return PlaceOut(label=found.label, subtitle=found.subtitle, lat=lat, lon=lon, kind=found.kind)
