"""Geokodowanie: nazwa miejsca lub ulicy → współrzędne (Photon na danych OpenStreetMap).

Do serwisu wysyłamy tylko wpisany tekst i środek Gdańska jako punkt odniesienia, bez identyfikatora
użytkownika ani jego lokalizacji. Wyniki są ograniczone do obszaru Trójmiasta i pamiętane w krótkim cache.
"""

import json
import threading
import time
import urllib.parse
import urllib.request
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

PHOTON_URL = "https://photon.komoot.io"
USER_AGENT = "trasa-gdansk/0.1 (geocoder)"
TIMEOUT_S = 4
CACHE_TTL_S = 600.0
CACHE_SIZE = 500
# Obszar, w którym ZTM Gdańsk ma przystanki (z zapasem): zachód, południe, wschód, północ.
BBOX = (18.35, 54.25, 18.95, 54.55)
BIAS = (54.372, 18.612)  # środek Gdańska: przy równorzędnych wynikach wygrywają bliższe
LIMIT_MAX = 10

Fetch = Callable[[str], dict[str, Any]]


class GeocoderUnavailableError(Exception):
    """Serwis geokodowania nie odpowiada albo zwrócił nieoczekiwaną odpowiedź."""


@dataclass(frozen=True)
class GeoPlace:
    label: str  # krótka nazwa, np. „Galeria Bałtycka” albo „Grunwaldzka 141”
    subtitle: str  # doprecyzowanie, np. „Aleja Grunwaldzka, Wrzeszcz Górny”
    lat: float
    lon: float
    kind: Literal["place", "address"]  # „place” (obiekt) albo „address” (ulica, adres)


def _http_get(url: str) -> dict[str, Any]:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
            data = json.load(response)
    except (OSError, ValueError) as error:
        raise GeocoderUnavailableError(str(error)) from error
    if not isinstance(data, dict):
        raise GeocoderUnavailableError("Nieoczekiwana odpowiedź geokodera")
    return data


def _text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def parse_places(payload: dict[str, Any]) -> list[GeoPlace]:
    """Miejsca z odpowiedzi GeoJSON Photona; wpisy bez współrzędnych lub nazwy są pomijane."""
    places: list[GeoPlace] = []
    seen: set[tuple[str, int, int]] = set()
    for feature in payload.get("features", []):
        try:
            props = feature["properties"]
            lon, lat = (float(c) for c in feature["geometry"]["coordinates"][:2])
        except (KeyError, TypeError, ValueError):
            continue
        name = _text(props.get("name"))
        street = _text(props.get("street"))
        number = _text(props.get("housenumber"))
        kind: Literal["place", "address"]
        if name:
            label, kind = name, "place"
        elif street:
            label, kind = f"{street} {number}".strip(), "address"
        else:
            continue
        # Przystanki ZTM mają własne wyniki z rozkładu, a przystanki OSM dublowałyby listę.
        if props.get("osm_value") in {"tram_stop", "bus_stop", "platform"}:
            continue
        parts = [
            street if name and street else "",
            _text(props.get("district")) or _text(props.get("locality")),
        ]
        city = _text(props.get("city"))
        if city and city != "Gdańsk":
            parts.append(city)
        subtitle = ", ".join(p for p in parts if p)
        key = (label.lower(), round(lat * 1000), round(lon * 1000))
        if key in seen:
            continue
        seen.add(key)
        places.append(GeoPlace(label, subtitle, lat, lon, kind))
    return places


class Geocoder:
    def __init__(
        self,
        fetch: Fetch = _http_get,
        base_url: str = PHOTON_URL,
        clock: Callable[[], float] = time.monotonic,
        ttl_s: float = CACHE_TTL_S,
    ) -> None:
        self._fetch = fetch
        self._base_url = base_url.rstrip("/")
        self._clock = clock
        self._ttl = ttl_s
        self._lock = threading.Lock()
        self._cache: OrderedDict[str, tuple[float, list[GeoPlace]]] = OrderedDict()

    def _cached(self, key: str, build: Callable[[], list[GeoPlace]]) -> list[GeoPlace]:
        with self._lock:
            hit = self._cache.get(key)
            if hit and self._clock() - hit[0] < self._ttl:
                self._cache.move_to_end(key)
                return hit[1]
        try:
            places = build()
        except GeocoderUnavailableError:
            raise
        except Exception as error:
            raise GeocoderUnavailableError(str(error)) from error
        with self._lock:
            self._cache[key] = (self._clock(), places)
            while len(self._cache) > CACHE_SIZE:
                self._cache.popitem(last=False)
        return places

    def search(self, query: str, limit: int = 6) -> list[GeoPlace]:
        text = " ".join(query.split())
        limit = max(1, min(limit, LIMIT_MAX))
        params = {
            "q": text,
            "limit": limit + 4,  # zapas na wyniki, które odrzucamy (przystanki OSM, duplikaty)
            "lang": "default",
            "lat": BIAS[0],
            "lon": BIAS[1],
            "bbox": ",".join(str(v) for v in BBOX),
        }
        url = f"{self._base_url}/api/?{urllib.parse.urlencode(params)}"
        return self._cached(f"s:{text.lower()}:{limit}", lambda: parse_places(self._fetch(url))[:limit])

    def reverse(self, lat: float, lon: float) -> GeoPlace | None:
        """Adres (a gdy go nie ma, obiekt) najbliższy punktowi, np. po kliknięciu w mapę.

        Punkt spoza obszaru Trójmiasta daje `None` bez pytania serwisu.
        Adres jest czytelniejszy niż przypadkowy obiekt w pobliżu (skrót, kiosk), więc ma pierwszeństwo.
        """
        west, south, east, north = BBOX
        if not (south <= lat <= north and west <= lon <= east):
            return None  # poza obszarem ZTM nie ma czego nazywać i nie wysyłamy punktu do serwisu
        params = {"lat": f"{lat:.5f}", "lon": f"{lon:.5f}", "limit": 3, "lang": "default"}
        url = f"{self._base_url}/reverse?{urllib.parse.urlencode(params)}"
        found = self._cached(f"r:{lat:.4f}:{lon:.4f}", lambda: parse_places(self._fetch(url)))
        return next((p for p in found if p.kind == "address"), found[0] if found else None)
