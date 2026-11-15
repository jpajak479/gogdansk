"""Kontrole nocne (`app.cli.nightly`): niezmienniki wyników, losowe zapytania, dane na żywo, geokoder."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from app.cli import nightly
from app.clients.geocoder import Geocoder, GeocoderUnavailableError
from app.clients.ztm_live import LiveUnavailableError, VehiclePosition, ZtmLiveClient
from app.schemas.api import JourneysOut, RideLegOut, StopRef, VariantOut, WalkLegOut
from app.services.catalog import TimetableCatalog

T0 = datetime(2026, 11, 13, 10, 0, tzinfo=UTC)
NOW = datetime(2026, 11, 13, 9, 0, tzinfo=UTC)


def ride(start: int, end: int, line: str = "10", trip: str = "t1", **extra: Any) -> RideLegOut:
    stop = StopRef(id=1, name="A", lat=54.35, lon=18.64)
    return RideLegOut(
        line=line,
        route_id=line,
        kind="bus",
        headsign="X",
        board=stop,
        alight=stop,
        departs_at=T0 + timedelta(minutes=start),
        arrives_at=T0 + timedelta(minutes=end),
        trip_id=trip,
        service_date="20261113",
        **extra,
    )


def variant(legs: list[Any], leave: int = 0, arrive: int = 30, **changes: Any) -> VariantOut:
    fields: dict[str, Any] = {
        "leave_at": T0 + timedelta(minutes=leave),
        "arrive_at": T0 + timedelta(minutes=arrive),
        "duration_minutes": arrive - leave,
        "transfers": max(0, sum(isinstance(leg, RideLegOut) for leg in legs) - 1),
        "walk_minutes": 0,
        "labels": ["baseline"],
        "legs": legs,
    }
    return VariantOut(**{**fields, **changes})


def journeys(*variants: VariantOut) -> JourneysOut:
    return JourneysOut(
        depart_at=T0,
        window_minutes=45,
        live=False,
        origin_stops=1,
        destination_stops=1,
        walk_only_minutes=None,
        variants=list(variants),
    )


def test_a_correct_result_has_no_violations() -> None:
    walk = WalkLegOut(from_name=None, to_name="A", minutes=2, seconds=100)
    good = journeys(variant([walk, ride(5, 20, trip="a"), ride(23, 40, "20", "b")], 0, 40))

    assert nightly.check_journeys(good) == []
    assert nightly.check_journeys(journeys()) == []


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"arrive": -5, "duration": -5}, "przyjazd przed wyjściem"),
        ({"duration": 99}, "różnica godzin"),
        ({"transfers": 3}, "przesiadek przy"),
        ({"labels": ["wymyslona"]}, "nieznana etykieta"),
    ],
)
def test_check_journeys_detects_broken_variants(changes: dict[str, Any], expected: str) -> None:
    arrive = changes.get("arrive", 30)
    fields = {k: v for k, v in changes.items() if k not in {"arrive", "duration"}}
    if "duration" in changes:
        fields["duration_minutes"] = changes["duration"]
    broken = variant([ride(5, 20)], 0, arrive, **fields)

    problems = nightly.check_journeys(journeys(broken))

    assert any(expected in problem for problem in problems), problems


def test_check_journeys_detects_leg_problems_and_duplicates() -> None:
    early = variant([ride(-3, 20)], 0, 30)  # odjazd przed wyjściem
    backwards = variant([ride(21, 20)], 0, 30)  # dojazd przed odjazdem
    instant = variant([ride(5, 5)], 0, 30)  # sąsiednie przystanki z tą samą minutą w GTFS: poprawne
    tight = variant([ride(5, 20, trip="a"), ride(20, 40, "20", "b")], 0, 40)  # zerowy zapas
    missed = variant([ride(5, 20, trip="a"), ride(20, 40, "20", "b", transfer_missed=True)], 0, 40)
    twin = variant([ride(5, 20)], 0, 30)

    text = " | ".join(nightly.check_journeys(journeys(early, backwards, instant, tight, missed, twin, twin)))

    assert "odjazd przed wyjściem" in text
    assert text.count("dojeżdża przed odjazdem") == 1  # zerowy czas przejazdu nie jest błędem
    assert text.count("zapasem") == 1  # zerwana przesiadka jest już oznaczona przez API, więc nie jest błędem
    assert "duplikat" in text


def test_percentile_handles_empty_and_unsorted_input() -> None:
    assert nightly.percentile([], 0.95) == 0
    assert nightly.percentile([5, 1, 3], 0.5) == 3
    assert nightly.percentile([1, 2, 3], 1.0) == 3


@pytest.fixture
def catalog(timetable_db: Path) -> TimetableCatalog:
    return TimetableCatalog(timetable_db)


def test_run_journeys_on_the_test_timetable_is_deterministic_and_clean(catalog: TimetableCatalog) -> None:
    rows: list[dict[str, Any]] = []

    first = nightly.run_journeys(catalog, 60, seed=1, now=NOW, log=rows.append)
    second = nightly.run_journeys(catalog, 60, seed=1, now=NOW, log=lambda row: None)

    assert first["violations"] == first["errors"] == 0, rows
    assert first["queries"] == 60
    assert first["answered"] > 0
    assert {k: first[k] for k in ("answered", "empty")} == {k: second[k] for k in ("answered", "empty")}
    assert first["p95_ms"] >= first["p50_ms"]


def test_run_journeys_logs_errors_and_violations(
    catalog: TimetableCatalog, monkeypatch: pytest.MonkeyPatch
) -> None:
    rows: list[dict[str, Any]] = []

    def explode(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("boom")

    monkeypatch.setattr(nightly, "plan_journeys", explode)
    broken = nightly.run_journeys(catalog, 5, seed=2, now=NOW, log=rows.append)
    assert broken["errors"] == 5
    assert "boom" in rows[0]["error"]

    bad = journeys(variant([ride(5, 20)], 0, 30, transfers=4))
    monkeypatch.setattr(nightly, "plan_journeys", lambda *a, **k: (bad, None, None))
    rows.clear()
    flagged = nightly.run_journeys(catalog, 5, seed=2, now=NOW, log=rows.append)
    assert flagged["violations"] == 5
    assert rows[0]["problems"]


def vehicle(
    line: str = "10",
    lat: float = 54.36,
    lon: float = 18.62,
    delay: int = 0,
    age_s: int = 5,
    at: datetime = NOW,
) -> VehiclePosition:
    return VehiclePosition(
        vehicle_id=1,
        line=line,
        headsign="X",
        lat=lat,
        lon=lon,
        delay_seconds=delay,
        speed_kmh=10,
        direction=0,
        updated_at=at - timedelta(seconds=age_s),
    )


class FakeLive(ZtmLiveClient):
    def __init__(self, vehicles: list[VehiclePosition] | Exception) -> None:
        super().__init__(fetch=lambda _: {"departures": []}, fetch_vehicles=lambda: {})
        self._fake = vehicles
        self.calls = 0

    def vehicles(self) -> list[VehiclePosition]:
        self.calls += 1
        if isinstance(self._fake, Exception):
            raise self._fake
        return self._fake


def test_check_vehicles_accepts_sane_data_and_flags_each_kind_of_drift() -> None:
    assert nightly.check_vehicles(FakeLive([vehicle()]), NOW) == []
    assert nightly.check_vehicles(FakeLive([]), NOW) == ["brak pojazdów w odpowiedzi"]  # 10:00 UTC, dzień
    night = datetime(2026, 11, 14, 0, 20, tzinfo=UTC)  # 1:20 w Warszawie
    assert nightly.check_vehicles(FakeLive([]), night) == []
    early = datetime(2026, 11, 14, 3, 40, tzinfo=UTC)  # 4:40 w Warszawie: ruch już ruszył
    assert nightly.check_vehicles(FakeLive([]), early) == ["brak pojazdów w odpowiedzi"]
    text = " | ".join(
        nightly.check_vehicles(
            FakeLive([vehicle(lat=10.0, age_s=2 * 3600), vehicle(delay=5 * 3600, age_s=2 * 3600)]),
            NOW,
        )
    )
    assert "poza obszarem" in text
    assert "opóźnieniem ponad 3 h" in text
    assert "najświeższa pozycja" in text


def test_run_live_counts_outages_and_problem_rounds(catalog: TimetableCatalog) -> None:
    rows: list[dict[str, Any]] = []
    sleeps: list[float] = []

    healthy = nightly.run_live(
        FakeLive([vehicle()]),
        catalog,
        minutes=1,
        interval_s=20,
        seed=1,
        log=rows.append,
        sleep=sleeps.append,
        clock=lambda: NOW,
    )
    assert (healthy["rounds"], healthy["unavailable"], healthy["rounds_with_problems"]) == (3, 0, 0)
    assert healthy["avg_vehicles"] == 1
    assert sleeps == [20, 20]  # po ostatniej próbie nie czekamy

    down = nightly.run_live(
        FakeLive(LiveUnavailableError("x")),
        catalog,
        minutes=0.1,
        interval_s=60,
        seed=1,
        log=rows.append,
        sleep=sleeps.append,
        clock=lambda: NOW,
    )
    assert (down["rounds"], down["unavailable"]) == (1, 1)

    drifting = nightly.run_live(
        FakeLive([vehicle(lat=1.0)]),
        catalog,
        minutes=0.5,
        interval_s=30,
        seed=1,
        log=rows.append,
        sleep=sleeps.append,
        clock=lambda: NOW,
    )
    assert drifting["rounds_with_problems"] == 1


def landmarks_payload(query_to_coords: dict[str, tuple[float, float]]):
    def fetch(url: str) -> dict[str, Any]:
        for lat, lon in query_to_coords.values():
            return {
                "features": [{"properties": {"name": "Cokolwiek"}, "geometry": {"coordinates": [lon, lat]}}]
            }
        return {"features": []}

    return fetch


def test_run_geocode_flags_missing_and_far_landmarks_and_outages() -> None:
    rows: list[dict[str, Any]] = []
    first = nightly.LANDMARKS[0]
    ok = Geocoder(
        fetch=lambda url: {
            "features": [{"properties": {"name": "x"}, "geometry": {"coordinates": [first[2], first[1]]}}]
        }
    )
    far = Geocoder(
        fetch=lambda url: {
            "features": [{"properties": {"name": "x"}, "geometry": {"coordinates": [20.0, 52.0]}}]
        }
    )
    empty = Geocoder(fetch=lambda url: {"features": []})

    def down(url: str) -> dict[str, Any]:
        raise GeocoderUnavailableError("x")

    summary = nightly.run_geocode(ok, rows.append, sleep=lambda s: None, tolerance_m=10**9)
    assert summary["missing"] == 0
    # Dokładne trafienie tylko w pierwsze miejsce, więc pozostałe są poza tolerancją 1,5 km.
    assert nightly.run_geocode(ok, rows.append, sleep=lambda s: None)["missing"] == len(nightly.LANDMARKS) - 1
    assert nightly.run_geocode(far, rows.append, sleep=lambda s: None)["missing"] == len(nightly.LANDMARKS)
    assert nightly.run_geocode(empty, rows.append, sleep=lambda s: None)["missing"] == len(nightly.LANDMARKS)
    assert nightly.run_geocode(Geocoder(fetch=down), rows.append, sleep=lambda s: None)["missing"] == len(
        nightly.LANDMARKS
    )
    assert any("unavailable" in row for row in rows)
    assert any(row.get("nearest_m") is None and "query" in row for row in rows)


def test_main_runs_journeys_and_writes_a_log_file(
    timetable_db: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "wyniki.jsonl"

    code = nightly.main(
        ["journeys", "--db", str(timetable_db), "--count", "20", "--seed", "3", "--out", str(out)]
    )

    assert code == 0
    last = json.loads(out.read_text().splitlines()[-1])
    assert last["summary"]["queries"] == 20
    assert last["seed"] == 3
    assert "summary" in capsys.readouterr().out


def test_main_exit_code_is_one_when_a_check_finds_problems(
    timetable_db: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def explode(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("boom")

    monkeypatch.setattr(nightly, "plan_journeys", explode)

    assert nightly.main(["journeys", "--db", str(timetable_db), "--count", "3"]) == 1


def test_main_live_and_geocode_use_their_clients(timetable_db: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(nightly, "ZtmLiveClient", lambda: FakeLive([vehicle(lat=1.0)]))
    monkeypatch.setattr(nightly.time, "sleep", lambda s: None)
    live = nightly.main(["live", "--db", str(timetable_db), "--minutes", "0.5", "--interval", "30"])
    assert live == 1  # przesunięte współrzędne to dryf formatu

    monkeypatch.setattr(nightly, "ZtmLiveClient", lambda: FakeLive(LiveUnavailableError("x")))
    assert nightly.main(["live", "--db", str(timetable_db), "--minutes", "0.5", "--interval", "30"]) == 1

    monkeypatch.setattr(nightly, "ZtmLiveClient", lambda: FakeLive([vehicle(at=datetime.now(UTC))]))
    assert nightly.main(["live", "--db", str(timetable_db), "--minutes", "0.1", "--interval", "30"]) == 0

    monkeypatch.setattr(nightly, "run_geocode", lambda geocoder, log: {"missing": 0})
    assert nightly.main(["geocode"]) == 0
