from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from tests.conftest import CLIENT_A, CLIENT_B

PREFIX = "/api/v1"
HEADERS_A = {"X-Client-Id": CLIENT_A}
HEADERS_B = {"X-Client-Id": CLIENT_B}
ROUTE = {
    "name": "Dom → Politechnika",
    "origin": {"label": "Dworzec", "lat": 54.35, "lon": 18.64},
    "destination": {"label": "Politechnika", "lat": 54.37, "lon": 18.61},
}
SEARCH = {
    "from_lat": 54.35,
    "from_lon": 18.64,
    "to_lat": 54.37,
    "to_lon": 18.61,
    "depart_at": "2026-11-13T10:00:00",
}


def create(api: TestClient, headers: dict[str, str] = HEADERS_A, **changes: object) -> dict[str, object]:
    response = api.post(f"{PREFIX}/routes", json={**ROUTE, **changes}, headers=headers)
    assert response.status_code == 201, response.text
    body: dict[str, object] = response.json()
    return body


# --- meta i przystanki ---------------------------------------------------------------------------


def test_meta_reports_timetable_range(api: TestClient) -> None:
    body = api.get(f"{PREFIX}/meta").json()

    assert body["timetable_available"] is True
    assert (body["first_date"], body["last_date"]) == ("20261113", "20261114")
    assert body["stops"] == 4


def test_meta_without_timetable_database(tmp_path: Path) -> None:
    api = TestClient(create_app(Settings(timetable_db_path=tmp_path / "missing.sqlite")))

    body = api.get(f"{PREFIX}/meta").json()

    assert body["timetable_available"] is False
    assert body["first_date"] is None


def test_stop_search_groups_poles_and_ignores_case(api: TestClient) -> None:
    body = api.get(f"{PREFIX}/stops/search", params={"q": "DWORZEC"}).json()

    assert [s["name"] for s in body] == ["Dworzec"]
    assert body[0]["stop_count"] == 2


def test_stop_search_requires_two_characters(api: TestClient) -> None:
    response = api.get(f"{PREFIX}/stops/search", params={"q": "d"})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_stop_search_rejects_whitespace_only_query(api: TestClient) -> None:
    response = api.get(f"{PREFIX}/stops/search", params={"q": "   "})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_stop_search_without_timetable_is_503(tmp_path: Path) -> None:
    api = TestClient(create_app(Settings(timetable_db_path=tmp_path / "missing.sqlite")))

    response = api.get(f"{PREFIX}/stops/search", params={"q": "dwor"})

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "timetable_unavailable"


# --- identyfikator klienta -----------------------------------------------------------------------


def test_missing_client_id_is_rejected(api: TestClient) -> None:
    response = api.get(f"{PREFIX}/routes")

    assert response.status_code == 400
    assert response.json() == {"error": {"code": "missing_client_id", "message": "Brak nagłówka X-Client-Id"}}


def test_malformed_client_id_is_rejected(api: TestClient) -> None:
    response = api.get(f"{PREFIX}/routes", headers={"X-Client-Id": "nie-uuid"})

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_client_id"


# --- CRUD ----------------------------------------------------------------------------------------


def test_create_list_get_update_delete_flow(api: TestClient) -> None:
    created = create(api)
    route_id = created["id"]

    assert api.get(f"{PREFIX}/routes", headers=HEADERS_A).json()[0]["name"] == "Dom → Politechnika"
    assert api.get(f"{PREFIX}/routes/{route_id}", headers=HEADERS_A).json()["origin"]["label"] == "Dworzec"

    updated = api.put(f"{PREFIX}/routes/{route_id}", json={**ROUTE, "name": "  Praca  "}, headers=HEADERS_A)
    assert updated.status_code == 200
    assert updated.json()["name"] == "Praca"  # spacje obcięte
    assert updated.json()["updated_at"] >= created["updated_at"]  # type: ignore[operator]

    assert api.delete(f"{PREFIX}/routes/{route_id}", headers=HEADERS_A).status_code == 204
    assert api.get(f"{PREFIX}/routes/{route_id}", headers=HEADERS_A).status_code == 404
    assert api.get(f"{PREFIX}/routes", headers=HEADERS_A).json() == []


def test_routes_are_listed_in_creation_order(api: TestClient) -> None:
    create(api, name="Pierwsza")
    create(api, name="Druga")

    names = [r["name"] for r in api.get(f"{PREFIX}/routes", headers=HEADERS_A).json()]

    assert names == ["Pierwsza", "Druga"]


def test_another_client_cannot_see_change_or_delete_my_route(api: TestClient) -> None:
    route_id = create(api)["id"]

    assert api.get(f"{PREFIX}/routes", headers=HEADERS_B).json() == []
    for method in ("get", "delete"):
        response = getattr(api, method)(f"{PREFIX}/routes/{route_id}", headers=HEADERS_B)
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "route_not_found"
    assert api.put(f"{PREFIX}/routes/{route_id}", json=ROUTE, headers=HEADERS_B).status_code == 404
    assert api.get(f"{PREFIX}/routes/{route_id}/journeys", headers=HEADERS_B).status_code == 404
    assert api.get(f"{PREFIX}/routes/{route_id}", headers=HEADERS_A).status_code == 200  # nietknięta


def test_unknown_route_is_404(api: TestClient) -> None:
    response = api.get(f"{PREFIX}/routes/999", headers=HEADERS_A)

    assert response.status_code == 404
    assert response.json()["error"] == {"code": "route_not_found", "message": "Nie ma takiej trasy"}


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"name": "   "}, "name"),
        ({"name": "x" * 81}, "name"),
        ({"origin": {"label": "A", "lat": 91, "lon": 18}}, "origin.lat"),
        ({"destination": {"label": "A", "lat": 54, "lon": 181}}, "destination.lon"),
        ({"origin": {"label": "", "lat": 54, "lon": 18}}, "origin.label"),
    ],
)
def test_invalid_route_is_rejected_with_field_details(
    api: TestClient, changes: dict[str, object], field: str
) -> None:
    response = api.post(f"{PREFIX}/routes", json={**ROUTE, **changes}, headers=HEADERS_A)

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert field in {d["field"] for d in error["details"]}


def test_origin_and_destination_must_differ(api: TestClient) -> None:
    same = {"label": "A", "lat": 54.35, "lon": 18.64}

    response = api.post(
        f"{PREFIX}/routes", json={**ROUTE, "origin": same, "destination": same}, headers=HEADERS_A
    )

    assert response.status_code == 422
    assert "różnymi miejscami" in response.text


def test_number_of_routes_per_client_is_limited(api: TestClient) -> None:
    for index in range(50):
        create(api, name=f"Trasa {index}")

    response = api.post(f"{PREFIX}/routes", json=ROUTE, headers=HEADERS_A)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "route_limit"
    assert api.post(f"{PREFIX}/routes", json=ROUTE, headers=HEADERS_B).status_code == 201


def test_non_numeric_route_id_is_a_validation_error(api: TestClient) -> None:
    response = api.get(f"{PREFIX}/routes/abc", headers=HEADERS_A)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_unknown_path_uses_the_common_error_format(api: TestClient) -> None:
    response = api.get(f"{PREFIX}/nie-ma-takiego")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "http_404"


# --- wyszukiwanie wariantów ----------------------------------------------------------------------


def test_journeys_for_two_points(api: TestClient) -> None:
    response = api.get(f"{PREFIX}/journeys", params=SEARCH)

    assert response.status_code == 200
    body = response.json()
    assert body["live"] is False
    assert body["window_minutes"] == 45
    assert body["origin_stops"] == 2  # przystanki 1 i 2 w promieniu 600 m
    [variant] = body["variants"]
    assert variant["transfers"] == 0
    assert variant["leave_at"] == "2026-11-13T10:06:00+01:00"
    assert variant["arrive_at"] == "2026-11-13T10:20:00+01:00"
    assert variant["duration_minutes"] == 14
    # Jedyny wariant: bez etykiet porównawczych, bo nie ma z czym porównać.
    assert variant["labels"] == ["baseline"]
    assert variant["explanation"] == ["Najbliższy odjazd: wyjście o 10:06."]
    [ride] = [leg for leg in variant["legs"] if leg["type"] == "ride"]
    assert (ride["line"], ride["kind"], ride["headsign"]) == ("10", "bus", "Politechnika")
    assert ride["board"]["name"] == "Dworzec 01"
    assert ride["source"] == "scheduled"
    assert ride["service_date"] == "20261113"


def test_journey_shows_tram_kind_and_walk_leg(api: TestClient) -> None:
    # Start przy przystanku 2 (40 m od przystanku 1): kurs tramwajowy 7:00 z przystanku 2.
    params = {**SEARCH, "from_lat": 54.3502, "from_lon": 18.6405, "depart_at": "2026-11-13T06:50:00"}

    [variant] = api.get(f"{PREFIX}/journeys", params=params).json()["variants"]

    ride = next(leg for leg in variant["legs"] if leg["type"] == "ride")
    assert (ride["line"], ride["kind"]) == ("T1", "tram")


def test_journey_with_timezone_aware_time_is_converted_to_warsaw(api: TestClient) -> None:
    params = {**SEARCH, "depart_at": "2026-11-13T09:00:00Z"}  # 10:00 w Warszawie

    [variant] = api.get(f"{PREFIX}/journeys", params=params).json()["variants"]

    assert variant["leave_at"] == "2026-11-13T10:06:00+01:00"


def test_journeys_default_to_now_from_the_application_clock(api_at) -> None:
    params = {k: v for k, v in SEARCH.items() if k != "depart_at"}

    [variant] = (
        api_at("2026-11-13T09:00:00+00:00").get(f"{PREFIX}/journeys", params=params).json()["variants"]
    )

    assert variant["leave_at"] == "2026-11-13T10:06:00+01:00"  # „teraz” = 10:00 w Warszawie


def test_default_time_outside_the_timetable_is_reported(api_at) -> None:
    params = {k: v for k, v in SEARCH.items() if k != "depart_at"}

    response = api_at("2027-03-01T09:00:00+00:00").get(f"{PREFIX}/journeys", params=params)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "outside_timetable"


def test_date_outside_timetable_is_rejected(api: TestClient) -> None:
    response = api.get(f"{PREFIX}/journeys", params={**SEARCH, "depart_at": "2026-12-30T10:00:00"})

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "outside_timetable"
    assert "20261113" in error["message"]


@pytest.mark.parametrize("which", ["from", "to"])
def test_no_stops_near_a_point_is_reported_per_side(api: TestClient, which: str) -> None:
    params = {**SEARCH, f"{which}_lat": 52.0, f"{which}_lon": 21.0}

    response = api.get(f"{PREFIX}/journeys", params=params)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == (
        "no_stops_near_origin" if which == "from" else "no_stops_near_destination"
    )


def test_journeys_without_timetable_database_is_503(tmp_path: Path) -> None:
    api = TestClient(create_app(Settings(timetable_db_path=tmp_path / "missing.sqlite")))

    response = api.get(f"{PREFIX}/journeys", params=SEARCH)

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "timetable_unavailable"


@pytest.mark.parametrize("window", [5, 121])
def test_window_is_limited(api: TestClient, window: int) -> None:
    assert api.get(f"{PREFIX}/journeys", params={**SEARCH, "window": window}).status_code == 422


def test_coordinates_are_validated(api: TestClient) -> None:
    assert api.get(f"{PREFIX}/journeys", params={**SEARCH, "from_lat": 100}).status_code == 422


def test_journeys_for_a_saved_route(api: TestClient) -> None:
    route_id = create(api)["id"]

    response = api.get(
        f"{PREFIX}/routes/{route_id}/journeys", params={"depart_at": "2026-11-13T10:00:00"}, headers=HEADERS_A
    )

    assert response.status_code == 200
    assert response.json()["variants"][0]["legs"][-1]["type"] in {"ride", "walk"}


def test_journeys_for_a_saved_route_report_errors_like_the_search(api: TestClient) -> None:
    route_id = create(api)["id"]

    response = api.get(
        f"{PREFIX}/routes/{route_id}/journeys", params={"depart_at": "2027-01-01T10:00:00"}, headers=HEADERS_A
    )

    assert response.status_code == 422


def test_journeys_and_saved_routes_support_intermediate_via_point(api: TestClient) -> None:
    via_place = {"label": "Politechnika", "lat": 54.37, "lon": 18.61}
    dest_place = {"label": "Daleko", "lat": 54.40, "lon": 18.70}
    created = create(
        api,
        name="Przez Politechnikę",
        origin={"label": "Dworzec 02", "lat": 54.3502, "lon": 18.6405},
        via=via_place,
        destination=dest_place,
    )
    assert created["via"] == via_place
    route_id = created["id"]

    same_via_resp = api.post(
        f"{PREFIX}/routes",
        json={**ROUTE, "via": ROUTE["origin"]},
        headers=HEADERS_A,
    )
    assert same_via_resp.status_code == 422
    assert "Punkt pośredni" in same_via_resp.text

    incomplete_via = api.get(f"{PREFIX}/journeys", params={**SEARCH, "via_lat": 54.37})
    assert incomplete_via.status_code == 422
    assert incomplete_via.json()["error"]["code"] == "incomplete_via"

    same_via_search = api.get(
        f"{PREFIX}/journeys",
        params={**SEARCH, "via_lat": SEARCH["from_lat"], "via_lon": SEARCH["from_lon"]},
    )
    assert same_via_search.status_code == 422
    assert same_via_search.json()["error"]["code"] == "same_place"

    no_stops_via = api.get(
        f"{PREFIX}/journeys",
        params={**SEARCH, "via_lat": 52.0, "via_lon": 21.0},
    )
    assert no_stops_via.status_code == 422
    assert no_stops_via.json()["error"]["code"] == "no_stops_near_via"

    via_search = api.get(
        f"{PREFIX}/journeys",
        params={
            "from_lat": 54.3502,
            "from_lon": 18.6405,
            "via_lat": 54.37,
            "via_lon": 18.61,
            "to_lat": 54.40,
            "to_lon": 18.70,
            "depart_at": "2026-11-13T06:50:00",
        },
    )
    assert via_search.status_code == 200
    [variant] = via_search.json()["variants"]
    lines = [leg["line"] for leg in variant["legs"] if leg["type"] == "ride"]
    assert lines == ["T1", "10"]

    saved_via_journeys = api.get(
        f"{PREFIX}/routes/{route_id}/journeys",
        params={"depart_at": "2026-11-13T06:50:00"},
        headers=HEADERS_A,
    )
    assert saved_via_journeys.status_code == 200
    assert [
        leg["line"] for leg in saved_via_journeys.json()["variants"][0]["legs"] if leg["type"] == "ride"
    ] == ["T1", "10"]


# --- CORS ----------------------------------------------------------------------------------------


def test_cors_preflight_allows_put_delete_and_client_id_header(api: TestClient) -> None:
    response = api.options(
        f"{PREFIX}/routes/1",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "DELETE",
            "Access-Control-Request-Headers": "x-client-id,content-type",
        },
    )

    assert response.status_code == 200
    assert "DELETE" in response.headers["access-control-allow-methods"]
    assert "x-client-id" in response.headers["access-control-allow-headers"].lower()


# --- błędy nieoczekiwane i niedostępny rozkład ------------------------------------------------------


def test_unexpected_error_is_json_500_with_cors(tmp_path: Path, timetable_db: Path) -> None:
    from app.api.deps import get_catalog

    app = create_app(Settings(cors_origins=("http://localhost:5173",), timetable_db_path=timetable_db))

    def broken() -> None:
        raise RuntimeError("uszkodzona baza")

    app.dependency_overrides[get_catalog] = broken
    client = TestClient(app, raise_server_exceptions=False)

    response = client.get(f"{PREFIX}/meta", headers={"Origin": "http://localhost:5173"})

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "uszkodzona" not in response.text  # szczegóły tylko w logu
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_timetable_unavailable_does_not_leak_server_paths(tmp_path: Path) -> None:
    missing = tmp_path / "tajny-katalog" / "missing.sqlite"
    api = TestClient(create_app(Settings(timetable_db_path=missing)))

    response = api.get(f"{PREFIX}/journeys", params=SEARCH)

    assert response.status_code == 503
    assert "tajny-katalog" not in response.json()["error"]["message"]
