"""Kontrole długie i „nocne”, uruchamiane ręcznie lub z crona na serwerze: `python -m app.cli.nightly --help`.

- `journeys`: tysiące losowych zapytań na prawdziwym rozkładzie; sprawdza niezmienniki wyniku i mierzy czas.
- `live`: co kilkanaście sekund pyta prawdziwe API ZTM i sprawdza, czy format i wartości pasują do parsera.
- `geocode`: czy znane miejsca w Gdańsku są znajdowane w oczekiwanym miejscu.

Każda kontrola zapisuje wiersze JSON (`--out`) i kończy się kodem 1, jeśli znalazła naruszenie.
"""

import argparse
import itertools
import json
import random
import statistics
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from app.clients.geocoder import Geocoder, GeocoderUnavailableError
from app.clients.ztm_live import LiveUnavailableError, ZtmLiveClient
from app.config import DEFAULT_TIMETABLE_DB
from app.schemas.api import JourneysOut, RideLegOut
from app.services.catalog import TimetableCatalog
from app.services.geo import haversine_m
from app.services.journey_search import NoStopsNearbyError
from app.services.journey_service import plan_journeys
from app.services.raptor import DEFAULT_TRANSFER_BUFFER_S

WARSAW = ZoneInfo("Europe/Warsaw")
KNOWN_LABELS = {"baseline", "earliest_arrival", "fewest_transfers", "leave_later", "preferred"}
MAX_DELAY_S = 3 * 3600
MAX_AGE_S = 600
SERVICE_BOX = (54.25, 18.35, 54.55, 18.95)  # południe, zachód, północ, wschód

# Znane miejsca: nazwa wpisana przez użytkownika, oczekiwane współrzędne (w promieniu `tolerance_m`).
LANDMARKS: list[tuple[str, float, float]] = [
    ("Galeria Bałtycka", 54.3826, 18.6007),
    ("Dworzec Główny Gdańsk", 54.3555, 18.6440),
    ("Uniwersytet Gdański Oliwa", 54.4040, 18.5760),
    ("Stadion Energa Gdańsk", 54.3896, 18.6389),
    ("Targ Węglowy", 54.3492, 18.6513),
    ("Lotnisko Gdańsk", 54.3776, 18.4662),
    ("Westerplatte", 54.3965, 18.6671),
    ("Długa 1 Gdańsk", 54.3487, 18.6538),
]


def check_journeys(out: JourneysOut) -> list[str]:
    """Niezmienniki wyniku wyszukiwania; zwraca opisy naruszeń (pusta lista = wszystko w porządku)."""
    problems: list[str] = []
    seen: set[tuple[str, str, tuple[str, ...]]] = set()
    for index, variant in enumerate(out.variants):
        where = f"wariant {index}"
        if variant.arrive_at < variant.leave_at:
            problems.append(f"{where}: przyjazd przed wyjściem")
        minutes = (variant.arrive_at - variant.leave_at).total_seconds() / 60
        if abs(variant.duration_minutes - minutes) > 1:
            problems.append(
                f"{where}: czas {variant.duration_minutes} min, a różnica godzin {minutes:.1f} min"
            )
        rides = [leg for leg in variant.legs if isinstance(leg, RideLegOut)]
        if variant.transfers != max(0, len(rides) - 1):
            problems.append(f"{where}: {variant.transfers} przesiadek przy {len(rides)} przejazdach")
        if not set(variant.labels) <= KNOWN_LABELS:
            problems.append(f"{where}: nieznana etykieta {sorted(set(variant.labels) - KNOWN_LABELS)}")
        if rides and rides[0].departs_at < variant.leave_at:
            problems.append(f"{where}: odjazd przed wyjściem z domu")
        for ride in rides:
            # Sąsiednie przystanki mają w GTFS tę samą minutę, więc przejazd o zerowym czasie jest poprawny.
            if ride.arrives_at < ride.departs_at:
                problems.append(f"{where}: linia {ride.line} dojeżdża przed odjazdem")
        for previous, following in itertools.pairwise(rides):
            gap = (following.departs_at - previous.arrives_at).total_seconds()
            if gap < DEFAULT_TRANSFER_BUFFER_S and not following.transfer_missed:
                problems.append(f"{where}: przesiadka {previous.line}→{following.line} z zapasem {gap:.0f} s")
        key = (variant.leave_at.isoformat(), variant.arrive_at.isoformat(), tuple(r.trip_id for r in rides))
        if key in seen:
            problems.append(f"{where}: duplikat wariantu")
        seen.add(key)
    return problems


def percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(fraction * len(ordered)))] if ordered else 0.0


def run_journeys(
    catalog: TimetableCatalog,
    count: int,
    seed: int,
    now: datetime,
    log: Callable[[dict[str, Any]], None],
) -> dict[str, Any]:
    """Losowe zapytania między przystankami o losowych godzinach w całym zakresie rozkładu."""
    rng = random.Random(seed)
    meta = catalog.meta()
    # Dni rozkładu są liczone w czasie Warszawy, więc godziny losujemy w tej strefie (nie w UTC).
    first = datetime.strptime(meta.first_date, "%Y%m%d").replace(tzinfo=WARSAW)
    days = (
        datetime.strptime(meta.last_date, "%Y%m%d") - datetime.strptime(meta.first_date, "%Y%m%d")
    ).days + 1
    groups = catalog.all_stops()
    times: list[float] = []
    violations = errors = empty = 0
    # Zapytania są posortowane po czasie, żeby rozkład każdego dnia wczytać raz (cache trzyma kilka dni).
    queries = []
    for _ in range(count):
        moment = first + timedelta(days=rng.randrange(days), minutes=rng.randrange(4 * 60, 24 * 60))
        a, b = rng.sample(groups, 2)
        queries.append((moment, a, b))
    queries.sort(key=lambda query: query[0])
    for number, (moment, a, b) in enumerate(queries):
        started = time.perf_counter()
        try:
            out, _, _ = plan_journeys(catalog, (a.lat, a.lon), (b.lat, b.lon), moment, 45, now)
        except NoStopsNearbyError:
            continue
        except Exception as error:  # każdy typ błędu ma być zapisany, a bieg nie ma się przerwać
            errors += 1
            log({"check": "journeys", "n": number, "error": repr(error), "from": a.name, "to": b.name})
            continue
        times.append(time.perf_counter() - started)
        empty += not out.variants
        problems = check_journeys(out)
        if problems:
            violations += 1
            log(
                {
                    "check": "journeys",
                    "n": number,
                    "from": a.name,
                    "to": b.name,
                    "at": moment.isoformat(),
                    "problems": problems,
                }
            )
    return {
        "check": "journeys",
        "queries": count,
        "answered": len(times),
        "empty": empty,
        "errors": errors,
        "violations": violations,
        "p50_ms": round(statistics.median(times) * 1000, 1) if times else 0,
        "p95_ms": round(percentile(times, 0.95) * 1000, 1),
        "max_ms": round(max(times) * 1000, 1) if times else 0,
    }


def check_vehicles(client: ZtmLiveClient, now: datetime) -> list[str]:
    """Czy pozycje pojazdów mają sensowne wartości (obszar, opóźnienie, świeżość)."""
    vehicles = client.vehicles()
    if not vehicles:
        # W nocy (ok. 1:00–4:30) ruch jest znikomy, a feed ZTM bywa wtedy pusty przez kilkanaście minut
        # (zaobserwowane 14.11.2026 między 1:10 a 1:27); to nie jest zmiana formatu.
        local = now.astimezone(WARSAW)
        night = 1 <= local.hour < 5 and (local.hour, local.minute) < (4, 30)
        return [] if night else ["brak pojazdów w odpowiedzi"]
    south, west, north, east = SERVICE_BOX
    problems: list[str] = []
    outside = [v for v in vehicles if not (south <= v.lat <= north and west <= v.lon <= east)]
    if len(outside) > len(vehicles) // 10:
        problems.append(f"{len(outside)}/{len(vehicles)} pojazdów poza obszarem Trójmiasta")
    wild = [v for v in vehicles if abs(v.delay_seconds) > MAX_DELAY_S]
    if wild:
        problems.append(f"{len(wild)} pojazdów z opóźnieniem ponad 3 h, np. linia {wild[0].line}")
    newest = max(v.updated_at for v in vehicles)
    if (now - newest).total_seconds() > MAX_AGE_S:
        problems.append(
            f"najświeższa pozycja ma {(now - newest).total_seconds():.0f} s (czas UTC się zgadza?)"
        )
    return problems


def run_live(
    client: ZtmLiveClient,
    catalog: TimetableCatalog,
    minutes: float,
    interval_s: float,
    seed: int,
    log: Callable[[dict[str, Any]], None],
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> dict[str, Any]:
    rng = random.Random(seed)
    groups = catalog.all_stops()
    rounds = max(1, int(minutes * 60 / interval_s))
    failures = problem_rounds = vehicle_total = 0
    for number in range(rounds):
        try:
            problems = check_vehicles(client, clock())
            vehicle_total += len(client.vehicles())
            stop_id = rng.choice(rng.choice(groups).stop_ids)
            client.departures(stop_id)
        except LiveUnavailableError as error:
            failures += 1
            log({"check": "live", "n": number, "unavailable": str(error)})
        else:
            if problems:
                problem_rounds += 1
                log({"check": "live", "n": number, "problems": problems})
        if number < rounds - 1:
            sleep(interval_s)
    return {
        "check": "live",
        "rounds": rounds,
        "unavailable": failures,
        "rounds_with_problems": problem_rounds,
        "avg_vehicles": round(vehicle_total / max(1, rounds - failures)),
    }


def run_geocode(
    geocoder: Geocoder,
    log: Callable[[dict[str, Any]], None],
    sleep: Callable[[float], None] = time.sleep,
    tolerance_m: float = 1500,
) -> dict[str, Any]:
    missing = 0
    for query, lat, lon in LANDMARKS:
        try:
            found = geocoder.search(query, 5)
        except GeocoderUnavailableError as error:
            missing += 1
            log({"check": "geocode", "query": query, "unavailable": str(error)})
            continue
        nearest = min((haversine_m(p.lat, p.lon, lat, lon) for p in found), default=None)
        if nearest is None or nearest > tolerance_m:
            missing += 1
            log({"check": "geocode", "query": query, "nearest_m": nearest})
        sleep(1.1)  # publiczny serwis: grzecznie, jedno zapytanie na sekundę
    return {"check": "geocode", "landmarks": len(LANDMARKS), "missing": missing}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Długie kontrole jakości (uruchamiane nocą na serwerze).")
    parser.add_argument("check", choices=["journeys", "live", "geocode"])
    parser.add_argument("--db", type=Path, default=DEFAULT_TIMETABLE_DB, help="baza rozkładu SQLite")
    parser.add_argument("--out", type=Path, default=None, help="plik wyników (JSON w wierszach)")
    parser.add_argument(
        "--seed", type=int, default=None, help="ziarno losowania (domyślnie: dzisiejszy dzień)"
    )
    parser.add_argument("--count", type=int, default=5000, help="journeys: liczba zapytań")
    parser.add_argument("--minutes", type=float, default=480, help="live: czas trwania")
    parser.add_argument("--interval", type=float, default=30, help="live: odstęp między próbami w sekundach")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    seed = args.seed if args.seed is not None else datetime.now(UTC).toordinal()
    sink = args.out.open("a", encoding="utf-8") if args.out else None

    def log(row: dict[str, Any]) -> None:
        line = json.dumps({"at": datetime.now(UTC).isoformat(), **row}, ensure_ascii=False, default=str)
        print(line, flush=True)
        if sink:
            sink.write(line + "\n")
            sink.flush()

    try:
        if args.check == "geocode":
            summary = run_geocode(Geocoder(), log)
            bad = summary["missing"]
        else:
            catalog = TimetableCatalog(args.db)
            if args.check == "journeys":
                summary = run_journeys(catalog, args.count, seed, datetime.now(UTC), log)
                bad = summary["violations"] + summary["errors"]
            else:
                summary = run_live(ZtmLiveClient(), catalog, args.minutes, args.interval, seed, log)
                # Pojedyncze chwilowe przerwy zdarzają się, więc alarmem jest dopiero co dziesiąta próba.
                bad = summary["rounds_with_problems"] + (summary["unavailable"] * 10 > summary["rounds"])
        log({"summary": summary, "seed": seed})
    finally:
        if sink:
            sink.close()
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
