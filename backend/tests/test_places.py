"""Geokoder, podpowiedzi miejsc, przystanki i pojazdy w widocznym obszarze mapy."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.clients.geocoder import Geocoder, GeocoderUnavailableError, parse_places
from app.clients.ztm_live import ZtmLiveClient
from app.config import Settings
from app.main import create_app

PREFIX = "/api/v1"
NOW = datetime(2026, 11, 13, 9, 0, tzinfo=UTC)


def feature(name: str | None, lon: float, lat: float, **props: Any) -> dict[str, Any]:
    properties = {"name": name, **props} if name else dict(props)
    return {
        "type": "Feature",
        "properties": properties,
        "geometry": {"type": "Point", "coordinates": [lon, lat]},
    }


PAYLOAD = {
    "features": [
        feature(
            "Galeria Bałtycka",
            18.6007,
            54.3826,
            street="Aleja Grunwaldzka",
            district="Wrzeszcz Górny",
            city="Gdańsk",
        ),
        feature("Galeria Bałtycka 01", 18.5985, 54.3823, osm_value="tram_stop", street="Aleja Grunwaldzka"),
        feature(
            None, 18.6100, 54.3700, street="Grunwaldzka", housenumber="141", locality="Strzyża", city="Sopot"
        ),
        feature(None, 18.6, 54.37),  # bez nazwy i ulicy
        feature("Galeria Bałtycka", 18.60071, 54.38261),  # duplikat w tym samym miejscu
        {"properties": {"name": "Zepsuty"}, "geometry": {"coordinates": ["x", "y"]}},
        {"properties": {"name": "Bez geometrii"}},
    ]
}


def test_parse_places_builds_labels_skips_stops_duplicates_and_broken_entries() -> None:
    places = parse_places(PAYLOAD)

    assert [(p.label, p.kind) for p in places] == [
        ("Galeria Bałtycka", "place"),
        ("Grunwaldzka 141", "address"),
    ]
    assert places[0].subtitle == "Aleja Grunwaldzka, Wrzeszcz Górny"
    assert places[1].subtitle == "Strzyża, Sopot"  # miasto inne niż Gdańsk jest pokazane
    assert parse_places({}) == []


def test_geocoder_search_sends_gdansk_bias_and_caches_results() -> None:
    calls: list[str] = []
    now = [0.0]

    def fetch(url: str) -> dict[str, Any]:
        calls.append(url)
        return PAYLOAD

    geocoder = Geocoder(fetch=fetch, clock=lambda: now[0], ttl_s=60)

    first = geocoder.search("  Galeria   Bałtycka ", limit=1)
    assert [p.label for p in first] == ["Galeria Bałtycka"]
    geocoder.search("galeria bałtycka", limit=1)
    assert len(calls) == 1  # wielkość liter i spacje nie zmieniają zapytania
    assert "bbox=18.35" in calls[0]
    assert "lat=54.372" in calls[0]
    assert "Gda" not in calls[0]  # nie dokładamy nazwy miasta do tekstu użytkownika

    now[0] = 61
    geocoder.search("galeria bałtycka", limit=1)
    assert len(calls) == 2  # po TTL pobieramy ponownie


def test_geocoder_cache_is_bounded(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.clients.geocoder.CACHE_SIZE", 2)
    calls: list[str] = []
    geocoder = Geocoder(fetch=lambda url: calls.append(url) or PAYLOAD)

    for word in ("aa", "bb", "cc", "aa"):
        geocoder.search(word)

    assert len(calls) == 4  # „aa” wypadło z cache jako najstarsze


def test_geocoder_wraps_unexpected_errors_and_does_not_cache_failures() -> None:
    attempts = [0]

    def fetch(url: str) -> dict[str, Any]:
        attempts[0] += 1
        if attempts[0] == 1:
            raise RuntimeError("boom")
        return PAYLOAD

    geocoder = Geocoder(fetch=fetch)
    with pytest.raises(GeocoderUnavailableError):
        geocoder.search("galeria")
    assert geocoder.search("galeria")  # kolejna próba działa


def test_geocoder_reverse_returns_first_place_or_none() -> None:
    geocoder = Geocoder(fetch=lambda url: PAYLOAD if "reverse" in url else {})

    found = geocoder.reverse(54.3826, 18.6007)
    assert found is not None
    assert found.label == "Grunwaldzka 141"  # adres ma pierwszeństwo przed obiektem, który jest bliżej
    only_place = Geocoder(fetch=lambda url: {"features": [PAYLOAD["features"][0]]}).reverse(54.38, 18.6)
    assert only_place is not None
    assert only_place.label == "Galeria Bałtycka"
    empty = Geocoder(fetch=lambda url: {"features": []})
    assert empty.reverse(54.4, 18.6) is None


def test_geocoder_reverse_outside_the_service_area_does_not_call_the_service() -> None:
    calls: list[str] = []
    geocoder = Geocoder(fetch=lambda url: calls.append(url) or PAYLOAD)

    assert geocoder.reverse(48.8566, 2.3522) is None  # Paryż
    assert geocoder.reverse(54.4, 19.5) is None  # na wschód od obszaru
    assert calls == []


@pytest.fixture
def make_api(tmp_path: Path, timetable_db: Path):
    created: list[TestClient] = []

    def make(
        geocoder: Geocoder | None = None, live: ZtmLiveClient | None = None, missing_db: bool = False
    ) -> TestClient:
        db = tmp_path / "missing.sqlite" if missing_db else timetable_db
        settings = Settings(database_url=f"sqlite:///{tmp_path / 'u.sqlite'}", timetable_db_path=db)
        created.append(
            TestClient(create_app(settings, clock=lambda: NOW, live_client=live, geocoder=geocoder))
        )
        return created[-1]

    yield make
    for client in created:
        client.app.state.db.dispose()  # type: ignore[attr-defined]


def test_places_search_puts_places_before_stops(make_api) -> None:
    api = make_api(Geocoder(fetch=lambda url: PAYLOAD))

    body = api.get(f"{PREFIX}/places/search", params={"q": "dworzec"}).json()

    assert body["geocoder_available"] is True
    assert [(p["label"], p["kind"]) for p in body["places"]] == [
        ("Galeria Bałtycka", "place"),
        ("Grunwaldzka 141", "address"),
        ("Dworzec", "stop"),
    ]
    assert body["places"][2]["subtitle"] == "Przystanek ZTM"


def test_places_search_falls_back_to_stops_when_geocoder_is_down(make_api) -> None:
    def down(url: str) -> dict[str, Any]:
        raise GeocoderUnavailableError("offline")

    body = make_api(Geocoder(fetch=down)).get(f"{PREFIX}/places/search", params={"q": "polit"}).json()

    assert body["geocoder_available"] is False
    assert [p["label"] for p in body["places"]] == ["Politechnika"]


def test_places_search_without_geocoder_or_timetable(make_api) -> None:
    only_stops = make_api().get(f"{PREFIX}/places/search", params={"q": "polit"}).json()
    nothing = make_api(missing_db=True).get(f"{PREFIX}/places/search", params={"q": "polit"}).json()

    assert only_stops["geocoder_available"] is False
    assert [p["kind"] for p in only_stops["places"]] == ["stop"]
    assert nothing["places"] == []


def test_places_search_validates_query(make_api) -> None:
    assert make_api().get(f"{PREFIX}/places/search", params={"q": "a"}).status_code == 422
    called = False

    def fail_if_called(url: str) -> dict[str, Any]:
        nonlocal called
        called = True
        return {}

    response = make_api(Geocoder(fetch=fail_if_called)).get(f"{PREFIX}/places/search", params={"q": "   "})
    assert response.status_code == 422
    assert called is False


def test_places_reverse(make_api) -> None:
    api = make_api(Geocoder(fetch=lambda url: PAYLOAD))
    body = api.get(f"{PREFIX}/places/reverse", params={"lat": 54.4, "lon": 18.5}).json()
    assert (body["label"], body["lat"], body["lon"]) == (
        "Grunwaldzka 141",
        54.4,
        18.5,
    )  # adres przed obiektem; współrzędne klikniętego punktu

    empty = make_api(Geocoder(fetch=lambda url: {"features": []}))
    assert (
        empty.get(f"{PREFIX}/places/reverse", params={"lat": 54.4, "lon": 18.5}).json()["error"]["code"]
        == "place_not_found"
    )

    def down(url: str) -> dict[str, Any]:
        raise GeocoderUnavailableError("x")

    code = make_api(Geocoder(fetch=down)).get(f"{PREFIX}/places/reverse", params={"lat": 54.4, "lon": 18.5})
    assert (code.status_code, code.json()["error"]["code"]) == (503, "geocoder_unavailable")
    off = make_api().get(f"{PREFIX}/places/reverse", params={"lat": 54.4, "lon": 18.5})
    assert off.json()["error"]["code"] == "geocoder_disabled"


def test_settings_enable_geocoder_by_default_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEOCODER", raising=False)
    assert Settings.from_env().geocoder_enabled is True
    monkeypatch.setenv("GEOCODER", "off")
    assert Settings.from_env().geocoder_enabled is False


# --- obszar mapy -------------------------------------------------------------------------------------

BOX = {"south": 54.34, "west": 18.60, "north": 54.36, "east": 18.65}


def test_stops_in_bounds_returns_only_visible_groups(make_api) -> None:
    body = make_api().get(f"{PREFIX}/stops/in-bounds", params=BOX).json()
    assert [s["name"] for s in body] == ["Dworzec"]

    wide = make_api().get(f"{PREFIX}/stops/in-bounds", params={**BOX, "north": 54.5, "limit": 1}).json()
    assert len(wide) == 1


def test_stops_over_the_limit_are_the_ones_closest_to_the_middle(make_api) -> None:
    # W prostokącie są „Dworzec” i „Politechnika”; środek widoku leży przy Politechnice, a alfabetycznie
    # pierwszy byłby „Dworzec”.
    box = {"south": 54.33, "west": 18.55, "north": 54.41, "east": 18.67, "limit": 1}

    [closest] = make_api().get(f"{PREFIX}/stops/in-bounds", params=box).json()

    assert closest["name"] == "Politechnika"


def test_stops_in_bounds_validates_box_and_database(make_api) -> None:
    inverted = make_api().get(f"{PREFIX}/stops/in-bounds", params={**BOX, "south": 54.4})
    assert inverted.json()["error"]["code"] == "invalid_bounds"
    unavailable = make_api(missing_db=True).get(f"{PREFIX}/stops/in-bounds", params=BOX)
    assert unavailable.status_code == 503


VEHICLES = {
    "vehicles": [
        {
            "vehicleId": 1,
            "routeShortName": "10",
            "lat": 54.35,
            "lon": 18.64,
            "generated": "2026-11-13T09:00:00Z",
        },
        {
            "vehicleId": 2,
            "routeShortName": "T1",
            "lat": 54.35,
            "lon": 18.64,
            "generated": "2026-11-13T09:00:00Z",
        },
        {
            "vehicleId": 3,
            "routeShortName": "10",
            "lat": 54.90,
            "lon": 18.0,
            "generated": "2026-11-13T09:00:00Z",
        },
    ]
}


def live() -> ZtmLiveClient:
    return ZtmLiveClient(fetch=lambda _: {"departures": []}, fetch_vehicles=lambda: VEHICLES)


def test_vehicles_in_bounds_without_line_filter(make_api) -> None:
    body = make_api(live=live()).get(f"{PREFIX}/vehicles", params=BOX).json()
    assert sorted(v["vehicle_id"] for v in body) == [1, 2]


def test_vehicles_combine_lines_and_bounds(make_api) -> None:
    api = make_api(live=live())
    assert [v["vehicle_id"] for v in api.get(f"{PREFIX}/vehicles", params={**BOX, "lines": "10"}).json()] == [
        1
    ]
    everywhere = {"south": 50, "west": 10, "north": 60, "east": 30, "lines": "10"}
    assert len(api.get(f"{PREFIX}/vehicles", params=everywhere).json()) == 2


NOON = "2026-11-13T09:00:00Z"
KIND_VEHICLES = {
    "vehicles": [
        {"vehicleId": 1, "routeShortName": "10", "lat": 54.35, "lon": 18.64, "generated": NOON},
        {"vehicleId": 2, "routeShortName": "t1", "lat": 54.35, "lon": 18.64, "generated": NOON},
        # Numer linii nieznany w GTFS, ale `routeId` pasuje do linii tramwajowej T1 (route_id 20).
        {
            "vehicleId": 3,
            "routeShortName": "T1x",
            "routeId": 20,
            "lat": 54.35,
            "lon": 18.64,
            "generated": "2026-11-13T09:00:00Z",
        },
        # Ani numer, ani `routeId` nie pasują (tak bywa w danych ZTM, np. routeId 10171 dla linii 171).
        {
            "vehicleId": 4,
            "routeShortName": "171",
            "routeId": 10171,
            "lat": 54.35,
            "lon": 18.64,
            "generated": "2026-11-13T09:00:00Z",
        },
    ]
}


def test_vehicles_get_their_kind_from_the_timetable(make_api) -> None:
    feed = ZtmLiveClient(fetch=lambda _: {}, fetch_vehicles=lambda: KIND_VEHICLES)

    body = make_api(live=feed).get(f"{PREFIX}/vehicles", params=BOX).json()

    assert {v["vehicle_id"]: v["kind"] for v in body} == {1: "bus", 2: "tram", 3: "tram", 4: None}


def test_vehicles_without_timetable_have_unknown_kind(make_api) -> None:
    feed = ZtmLiveClient(fetch=lambda _: {}, fetch_vehicles=lambda: KIND_VEHICLES)

    body = make_api(live=feed, missing_db=True).get(f"{PREFIX}/vehicles", params=BOX).json()

    assert len(body) == 4
    assert {v["kind"] for v in body} == {None}


def test_vehicles_need_a_filter_and_a_complete_box(make_api) -> None:
    api = make_api(live=live())
    assert api.get(f"{PREFIX}/vehicles").json()["error"]["code"] == "missing_filter"
    partial = api.get(f"{PREFIX}/vehicles", params={"south": 54.0})
    assert partial.json()["error"]["code"] == "invalid_bounds"


# --- warstwa HTTP geokodera ----------------------------------------------------------------------------


class FakeResponse:
    def __init__(self, body: bytes) -> None:
        self._body = body

    def read(self, size: int = -1) -> bytes:
        return self._body

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *args: object) -> None:
        return None


def test_http_get_parses_json_and_reports_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.clients import geocoder as module

    seen: dict[str, Any] = {}

    def opener(request: Any, timeout: float) -> FakeResponse:
        seen["agent"] = request.get_header("User-agent")
        return FakeResponse(b'{"features": []}')

    monkeypatch.setattr(module.urllib.request, "urlopen", opener)
    assert module._http_get("https://example.test") == {"features": []}
    assert seen["agent"].startswith("trasa-gdansk")  # bez danych użytkownika

    monkeypatch.setattr(module.urllib.request, "urlopen", lambda *a, **k: FakeResponse(b"[1]"))
    with pytest.raises(GeocoderUnavailableError):
        module._http_get("https://example.test")
    monkeypatch.setattr(module.urllib.request, "urlopen", lambda *a, **k: FakeResponse(b"nie json"))
    with pytest.raises(GeocoderUnavailableError):
        module._http_get("https://example.test")

    def broken(*args: Any, **kwargs: Any) -> FakeResponse:
        raise OSError("timeout")

    monkeypatch.setattr(module.urllib.request, "urlopen", broken)
    with pytest.raises(GeocoderUnavailableError):
        module._http_get("https://example.test")
