"""Obliczenia geograficzne."""

import math

EARTH_RADIUS_M = 6_371_000
WALK_SPEED_MS = 4.5 / 3.6  # 4,5 km/h
# Ulice są dłuższe niż linia prosta, więc dojście liczymy z narzutem. To szacunek, nie nawigacja.
DETOUR_FACTOR = 1.25


def walk_seconds(meters: float) -> int:
    """Szacowany czas dojścia pieszo (odległość w linii prostej z narzutem na krzywiznę ulic)."""
    return round(meters * DETOUR_FACTOR / WALK_SPEED_MS)


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Odległość w metrach po powierzchni kuli między dwoma punktami (wzór haversine)."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = phi2 - phi1
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))
