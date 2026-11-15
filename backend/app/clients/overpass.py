"""Pobieranie dróg pieszych z OpenStreetMap przez Overpass API (tylko przy budowie grafu, ADR 0008).

Aplikacja w czasie działania nie łączy się z Overpass: dane trafiają do pliku grafu podczas `make data-walk`.
Obszar dzielimy na kafelki, bo jedno zapytanie o całe miasto bywa odrzucane (limit czasu i pamięci serwera).
"""

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

from app.services.walk_profile import OVERPASS_HIGHWAYS

SERVERS = (
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
)
USER_AGENT = "gogdansk/0.1 (budowa grafu pieszego)"
TIMEOUT_S = 400
ATTEMPTS = 6
RETRY_DELAY_S = 15

BBox = tuple[float, float, float, float]  # południe, zachód, północ, wschód
Post = Callable[[str, str], dict[str, Any]]


class OverpassError(Exception):
    """Nie udało się pobrać danych z żadnego serwera Overpass."""


def query_for(bbox: BBox) -> str:
    south, west, north, east = bbox
    return (
        "[out:json][timeout:300];"
        f'way["highway"~"^({OVERPASS_HIGHWAYS})$"]({south:.5f},{west:.5f},{north:.5f},{east:.5f});'
        "out geom;"
    )


def split_bbox(bbox: BBox, columns: int, rows: int) -> list[BBox]:
    """Dzieli obwiednię na `rows` × `columns` kafelków (od południa na północ, od zachodu na wschód)."""
    south, west, north, east = bbox
    height, width = (north - south) / rows, (east - west) / columns
    return [
        (south + r * height, west + c * width, south + (r + 1) * height, west + (c + 1) * width)
        for r in range(rows)
        for c in range(columns)
    ]


def _http_post(url: str, query: str) -> dict[str, Any]:
    request = urllib.request.Request(
        url, data=urllib.parse.urlencode({"data": query}).encode(), headers={"User-Agent": USER_AGENT}
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
            data = json.load(response)
    except (OSError, ValueError) as error:
        raise OverpassError(str(error)) from error
    if not isinstance(data, dict):
        raise OverpassError("Nieoczekiwana odpowiedź Overpass")
    return data


def fetch_ways(
    bbox: BBox,
    post: Post = _http_post,
    sleep: Callable[[float], None] = time.sleep,
    servers: tuple[str, ...] = SERVERS,
) -> list[dict[str, Any]]:
    """Drogi w obwiedni (elementy `way` z geometrią); ponawia próby, przełączając serwery."""
    query = query_for(bbox)
    last_error = "brak prób"
    for attempt in range(ATTEMPTS):
        server = servers[attempt % len(servers)]
        try:
            elements = post(server, query).get("elements")
        except OverpassError as error:
            last_error = f"{server}: {error}"
            if attempt + 1 < ATTEMPTS:
                sleep(RETRY_DELAY_S)
            continue
        if isinstance(elements, list):
            return [e for e in elements if isinstance(e, dict)]
        last_error = f"{server}: odpowiedź bez elementów"
        if attempt + 1 < ATTEMPTS:
            sleep(RETRY_DELAY_S)
    raise OverpassError(f"Nie udało się pobrać danych z Overpass ({ATTEMPTS} prób): {last_error}")
