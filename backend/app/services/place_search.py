"""Wyszukiwanie miejsc po tekście: obiekty i adresy z geokodera oraz przystanki ZTM.

Wspólne dla podpowiedzi w polach „Skąd/Dokąd” (`/places/search`) i dla asystenta głosowego.
"""

from app.clients.geocoder import Geocoder, GeocoderUnavailableError
from app.schemas.api import PlaceOut
from app.services.catalog import TimetableCatalog, TimetableUnavailableError

MAX_STOP_HINTS = 3


def find_places(
    catalog: TimetableCatalog, geocoder: Geocoder | None, query: str, limit: int
) -> tuple[list[PlaceOut], bool]:
    """Miejsca pasujące do tekstu (najpierw obiekty i adresy, potem przystanki) i czy geokoder działał."""
    places: list[PlaceOut] = []
    available = geocoder is not None
    if geocoder is not None:
        try:
            places = [
                PlaceOut(label=p.label, subtitle=p.subtitle, lat=p.lat, lon=p.lon, kind=p.kind)
                for p in geocoder.search(query, limit)
            ]
        except GeocoderUnavailableError:
            available = False
    try:
        stops = catalog.search_stops(query, MAX_STOP_HINTS)
    except TimetableUnavailableError:
        stops = []
    places += [
        PlaceOut(label=s.name, subtitle="Przystanek ZTM", lat=s.lat, lon=s.lon, kind="stop") for s in stops
    ]
    return places[:limit], available
