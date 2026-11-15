"""Dane na żywo z API ZTM Gdańsk: odjazdy z opóźnieniami, krótki cache i bezpieczne zachowanie przy awarii."""

import json
import threading
import time
import urllib.request
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

DEPARTURES_URL = "https://ckan2.multimediagdansk.pl/departures?stopId={stop_id}"
VEHICLES_URL = "https://ckan2.multimediagdansk.pl/gpsPositions?v=2"
VEHICLES_TTL_S = 4.0
USER_AGENT = "trasa-gdansk/0.1 (live)"
TIMEOUT_S = 4
CACHE_TTL_S = 15.0
# Po nieudanym pobraniu przez tyle sekund nie pytamy ponownie,
# bo awaria API ZTM nie może spowalniać każdego wyszukiwania.
FAILURE_TTL_S = 20.0
MAX_WORKERS = 6
WARSAW = ZoneInfo("Europe/Warsaw")


class LiveUnavailableError(Exception):
    """Nie udało się pobrać danych na żywo."""


@dataclass(frozen=True)
class LiveDeparture:
    """Odjazd z opóźnieniem; kurs rozpoznajemy po linii, numerze kursu oraz dniu i godzinie startu."""

    route_id: str
    trip_number: int
    start_date: str  # RRRRMMDD, czas Warszawy
    start_sec: int  # godzina startu kursu, sekundy od północy, czas Warszawy
    delay_seconds: int
    realtime: bool  # True = pomiar z pojazdu, False = tylko rozkład


def parse_departures(payload: dict[str, Any]) -> list[LiveDeparture]:
    """Odjazdy z odpowiedzi API; `scheduledTripStartTime` jest w UTC (litera „Z”), a GTFS ma czas lokalny."""
    result: list[LiveDeparture] = []
    for item in payload.get("departures", []):
        try:
            start = datetime.fromisoformat(item["scheduledTripStartTime"].replace("Z", "+00:00"))
            local = start.astimezone(WARSAW)
            result.append(
                LiveDeparture(
                    route_id=str(item["routeId"]),
                    trip_number=int(item["tripId"]),
                    start_date=local.strftime("%Y%m%d"),
                    start_sec=local.hour * 3600 + local.minute * 60,
                    delay_seconds=int(item.get("delayInSeconds") or 0),
                    realtime=item.get("status") == "REALTIME",
                )
            )
        except (KeyError, TypeError, ValueError):
            continue  # pojedynczy uszkodzony wpis nie psuje reszty
    return result


@dataclass(frozen=True)
class VehiclePosition:
    vehicle_id: int
    line: str
    headsign: str
    lat: float
    lon: float
    delay_seconds: int
    speed_kmh: int
    direction: int
    updated_at: datetime
    route_id: str = ""  # `routeId` z API ZTM; nie zawsze zgadza się z `route_id` w GTFS


def parse_vehicles(payload: dict[str, Any]) -> list[VehiclePosition]:
    """Pozycje pojazdów z odpowiedzi `gpsPositions`; uszkodzone wpisy są pomijane."""
    result: list[VehiclePosition] = []
    for item in payload.get("vehicles", []):
        try:
            result.append(
                VehiclePosition(
                    vehicle_id=int(item["vehicleId"]),
                    line=str(item["routeShortName"]),
                    headsign=str(item.get("headsign") or ""),
                    lat=float(item["lat"]),
                    lon=float(item["lon"]),
                    delay_seconds=int(item.get("delay") or 0),
                    speed_kmh=int(item.get("speed") or 0),
                    direction=int(item.get("direction") or 0),
                    updated_at=datetime.fromisoformat(item["generated"].replace("Z", "+00:00")),
                    route_id=str(item.get("routeId") or ""),
                )
            )
        except (KeyError, TypeError, ValueError):
            continue
    return result


def _http_get(url: str) -> dict[str, Any]:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
            data = json.load(response)
    except (OSError, ValueError) as error:
        raise LiveUnavailableError(str(error)) from error
    if not isinstance(data, dict):
        raise LiveUnavailableError("Nieoczekiwana odpowiedź API ZTM")
    return data


def _http_fetch(stop_id: int) -> dict[str, Any]:
    return _http_get(DEPARTURES_URL.format(stop_id=stop_id))


def _http_vehicles() -> dict[str, Any]:
    return _http_get(VEHICLES_URL)


class ZtmLiveClient:
    def __init__(
        self,
        fetch: Callable[[int], dict[str, Any]] = _http_fetch,
        ttl_s: float = CACHE_TTL_S,
        clock: Callable[[], float] = time.monotonic,
        fetch_vehicles: Callable[[], dict[str, Any]] = _http_vehicles,
        failure_ttl_s: float = FAILURE_TTL_S,
    ) -> None:
        self._fetch = fetch
        self._fetch_vehicles = fetch_vehicles
        self._vehicles: tuple[float, list[VehiclePosition]] | None = None
        self._vehicles_failed_at: float | None = None
        self._ttl = ttl_s
        self._failure_ttl = failure_ttl_s
        self._clock = clock
        self._lock = threading.Lock()
        self._cache: dict[int, tuple[float, list[LiveDeparture]]] = {}
        self._failed_at: dict[int, float] = {}

    def _recently_failed(self, failed_at: float | None) -> bool:
        return failed_at is not None and self._clock() - failed_at < self._failure_ttl

    def departures(self, stop_id: int) -> list[LiveDeparture]:
        with self._lock:
            cached = self._cache.get(stop_id)
            if cached and self._clock() - cached[0] < self._ttl:
                return cached[1]
            if self._recently_failed(self._failed_at.get(stop_id)):
                raise LiveUnavailableError("API ZTM niedawno nie odpowiedziało")
        try:
            parsed = parse_departures(self._fetch(stop_id))
        except Exception as error:
            with self._lock:
                self._failed_at[stop_id] = self._clock()
            if isinstance(error, LiveUnavailableError):
                raise
            raise LiveUnavailableError(str(error)) from error
        with self._lock:
            self._cache[stop_id] = (self._clock(), parsed)
            self._failed_at.pop(stop_id, None)
        return parsed

    def many(self, stop_ids: Iterable[int]) -> dict[int, list[LiveDeparture] | None]:
        """Odjazdy dla wielu przystanków równolegle; `None` oznacza, że ten przystanek się nie udał."""
        unique = sorted(set(stop_ids))

        def load(stop_id: int) -> list[LiveDeparture] | None:
            try:
                return self.departures(stop_id)
            except LiveUnavailableError:
                return None

        if not unique:
            return {}
        with ThreadPoolExecutor(max_workers=min(MAX_WORKERS, len(unique))) as pool:
            return dict(zip(unique, pool.map(load, unique), strict=True))

    def vehicles(self) -> list[VehiclePosition]:
        """Pozycje wszystkich pojazdów (jedno pobranie obsługuje wszystkich, cache kilka sekund)."""
        with self._lock:
            cached = self._vehicles
            if cached and self._clock() - cached[0] < VEHICLES_TTL_S:
                return cached[1]
            if self._recently_failed(self._vehicles_failed_at):
                raise LiveUnavailableError("API ZTM niedawno nie odpowiedziało")
        try:
            parsed = parse_vehicles(self._fetch_vehicles())
        except Exception as error:
            with self._lock:
                self._vehicles_failed_at = self._clock()
            if isinstance(error, LiveUnavailableError):
                raise
            raise LiveUnavailableError(str(error)) from error
        with self._lock:
            self._vehicles = (self._clock(), parsed)
            self._vehicles_failed_at = None
        return parsed
