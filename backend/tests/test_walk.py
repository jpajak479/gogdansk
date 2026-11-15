"""Dojście po ulicach (ADR 0008): profil, graf, router, plik grafu, Overpass i CLI (bez sieci)."""

import io
import json
import math
import sqlite3
import urllib.error
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest

from app.cli.build_walk import main, parse_bbox, parse_tiles, stops_bbox
from app.clients.overpass import OverpassError, _http_post, fetch_ways, query_for, split_bbox
from app.config import Settings
from app.services.walk import SPEED_MS, WalkGraph, seconds_for_cost
from app.services.walk_graph import GraphData, build_graph
from app.services.walk_profile import STEP_FACTOR, RoadClass, classify
from app.services.walk_store import SCHEMA_VERSION, WalkGraphError, read_graph, read_meta, write_graph

LAT0, LON0 = 54.3500, 18.6000
M_LAT = 111_320.0
M_LON = 111_320.0 * math.cos(math.radians(LAT0))


def at(north: float, east: float) -> tuple[float, float]:
    """Punkt w metrach na północ i na wschód od punktu odniesienia."""
    return LAT0 + north / M_LAT, LON0 + east / M_LON


def way(osm_id: int, highway: str, points: list[tuple[float, float]], **tags: str) -> dict[str, Any]:
    coords = [at(*p) for p in points]
    return {
        "type": "way",
        "id": osm_id,
        "nodes": [round(la * 1e6) * 10**9 + round(lo * 1e6) for la, lo in coords],
        "geometry": [{"lat": la, "lon": lo} for la, lo in coords],
        "tags": {"highway": highway, **tags},
    }


def graph_of(*ways: dict[str, Any], penalty: float = 2.0) -> WalkGraph:
    return WalkGraph(build_graph(ways), inner_penalty=penalty)


def route_cost(g: WalkGraph, start: tuple[float, float], end: tuple[float, float], limit: float = 3000.0):
    origin, target = g.snap(*at(*start)), g.snap(*at(*end))
    assert origin is not None
    assert target is not None
    return g.route(origin, target, limit)


@pytest.mark.parametrize(
    ("tags", "expected"),
    [
        ({"highway": "residential"}, (RoadClass.STREET, 1.0)),
        ({"highway": "footway", "footway": "sidewalk"}, (RoadClass.SIDEWALK, 1.0)),
        ({"highway": "footway", "footway": "crossing"}, (RoadClass.CROSSING, 1.0)),
        ({"highway": "pedestrian"}, (RoadClass.SIDEWALK, 1.0)),
        ({"highway": "footway"}, (RoadClass.FOOTWAY, 1.0)),
        ({"highway": "path"}, (RoadClass.PATH, 1.0)),
        ({"highway": "steps"}, (RoadClass.STEPS, STEP_FACTOR)),
        ({"highway": "cycleway"}, None),
        ({"highway": "cycleway", "foot": "designated"}, (RoadClass.CYCLEWAY_FOOT, 1.0)),
        ({"highway": "service"}, None),
        ({"highway": "service", "service": "driveway"}, None),
        ({"highway": "service", "service": "parking_aisle"}, None),
        ({"highway": "service", "service": "alley"}, (RoadClass.ALLEY, 1.0)),
        ({"highway": "service", "foot": "yes"}, (RoadClass.SERVICE_FOOT, 1.0)),
        ({"highway": "track"}, None),
        ({"highway": "track", "foot": "yes"}, (RoadClass.TRACK_FOOT, 1.0)),
        ({"highway": "footway", "access": "private"}, None),
        ({"highway": "footway", "access": "private", "foot": "yes"}, (RoadClass.FOOTWAY, 1.0)),
        ({"highway": "residential", "access": "customers"}, None),
        ({"highway": "primary", "foot": "no"}, None),
        ({"highway": "primary", "foot": "use_sidepath"}, None),
        ({"highway": "footway", "indoor": "yes"}, None),
        ({"highway": "trunk"}, None),
        ({"highway": "motorway"}, None),
    ],
)
def test_road_profile_is_conservative(tags: dict[str, str], expected: tuple[RoadClass, float] | None) -> None:
    assert classify(tags) == expected


def test_graph_skips_foreign_elements_private_ways_and_degenerate_segments() -> None:
    elements = [
        {"type": "node", "id": 1, "lat": LAT0, "lon": LON0},
        way(1, "residential", [(0, 0), (0, 100), (0, 100), (0, 200)]),
        way(2, "footway", [(10, 0), (10, 100)], access="private"),
        {**way(3, "steps", [(20, 0), (20, 50)]), "geometry": [None, {"lat": LAT0, "lon": LON0}]},
    ]

    data = build_graph(elements)

    assert len(data.seg_u) == 2  # zerowy odcinek pominięty, prywatna droga i droga bez geometrii odpadają
    assert data.seg_class == [int(RoadClass.STREET)] * 2
    assert sum(data.seg_length) == pytest.approx(200, abs=0.5)
    assert build_graph([]).lat == []


def test_route_goes_around_a_river_over_the_bridge_instead_of_in_a_straight_line() -> None:
    west = way(1, "residential", [(-300, -50), (0, -50), (300, -50)])
    east = way(2, "residential", [(-300, 50), (0, 50), (300, 50)])
    bridge = way(3, "residential", [(300, -50), (300, 50)])
    g = graph_of(west, east, bridge)

    route = route_cost(g, (0, -50), (0, 50))

    assert route is not None
    assert route.cost_m == pytest.approx(700, abs=3)  # 300 w górę, 100 mostem, 300 w dół, a nie 100 m prosto
    assert any(abs(lat - at(300, 0)[0]) < 1e-6 for lat, _ in route.points)
    assert sum(part.meters for part in route.parts) == pytest.approx(700, abs=3)
    assert seconds_for_cost(route.cost_m) == round(route.cost_m / SPEED_MS)


def test_public_shortcut_is_used_and_a_private_one_is_not() -> None:
    base = [
        way(1, "residential", [(-300, -50), (0, -50), (300, -50)]),
        way(2, "residential", [(-300, 50), (0, 50), (300, 50)]),
        way(3, "residential", [(300, -50), (300, 50)]),
    ]
    public = graph_of(*base, way(4, "footway", [(0, -50), (0, 50)], footway="sidewalk"))
    private = graph_of(*base, way(4, "footway", [(0, -50), (0, 50)], access="private"))

    assert route_cost(public, (0, -50), (0, 50)).cost_m == pytest.approx(100, abs=2)  # type: ignore[union-attr]
    assert route_cost(private, (0, -50), (0, 50)).cost_m == pytest.approx(700, abs=3)  # type: ignore[union-attr]


def block(*extra: dict[str, Any]) -> list[dict[str, Any]]:
    """Kwartał 80 × 100 m otoczony ulicami; środek (east = 150) jest 40 m od bocznych ulic."""
    ring = [
        way(1, "residential", [(0, 110), (0, 150), (0, 190)]),
        way(2, "residential", [(100, 110), (100, 150), (100, 190)]),
        way(3, "residential", [(0, 110), (100, 110)]),
        way(4, "residential", [(0, 190), (100, 190)]),
    ]
    return [*ring, *extra]


def test_path_inside_a_block_costs_extra_so_streets_win_when_the_difference_is_small() -> None:
    shortcut = way(5, "footway", [(0, 150), (100, 150)])  # bez opisu i 50 m od ulic: „wewnątrz kwartału”
    start, end = (-5, 150), (105, 150)

    cheap = route_cost(graph_of(*block(shortcut), penalty=1.0), start, end)
    penalised = route_cost(graph_of(*block(shortcut), penalty=2.0), start, end)

    assert cheap is not None
    assert penalised is not None
    assert cheap.cost_m == pytest.approx(110, abs=3)  # bez kary skrót wygrywa
    assert penalised.cost_m == pytest.approx(190, abs=3)  # z karą ×2 skrót kosztuje 210, więc idziemy ulicami
    assert not any(part.inner for part in penalised.parts)
    assert any(part.inner for part in cheap.parts)


def test_path_inside_a_block_is_still_used_when_it_is_the_only_connection() -> None:
    lone = [
        way(1, "residential", [(0, 100), (0, 150), (0, 200)]),
        way(2, "residential", [(100, 100), (100, 150), (100, 200)]),
        way(3, "footway", [(0, 150), (100, 150)]),
    ]

    route = route_cost(graph_of(*lone, penalty=2.0), (-2, 150), (102, 150))

    assert route is not None
    assert route.cost_m == pytest.approx(2 + 200 + 2, abs=3)  # 100 m ścieżki ×2 kary plus dojścia do ulic
    assert any(part.inner for part in route.parts)


def test_steps_cost_double_and_a_longer_street_can_win() -> None:
    g = graph_of(
        way(1, "residential", [(0, 0), (0, 40), (0, 80)]),
        way(2, "residential", [(120, 0), (120, 40), (120, 80)]),
        way(3, "steps", [(0, 40), (120, 40)]),  # 120 m schodów = koszt 240
        way(4, "residential", [(0, 0), (120, 0)]),  # 120 m ulicą, koszt 120
        way(5, "residential", [(0, 80), (120, 80)]),
    )

    route = route_cost(g, (0, 40), (120, 40))

    assert route is not None
    assert route.cost_m == pytest.approx(200, abs=3)  # ulicą naokoło (40 + 120 + 40) wygrywa z 240 za schody
    assert all(part.road_class != RoadClass.STEPS or part.meters < 1 for part in route.parts)


def test_points_on_the_same_street_segment_walk_along_it() -> None:
    g = graph_of(way(1, "residential", [(0, 0), (0, 400)]))
    origin, target = g.snap(*at(3, 100)), g.snap(*at(-4, 300))
    assert origin is not None
    assert target is not None
    assert origin.segment == target.segment

    route = g.route(origin, target, 1000)
    reached = g.reach(origin, 1000)

    assert route is not None
    assert route.cost_m == pytest.approx(3 + 200 + 4, abs=0.5)
    assert g.cost_to(reached, origin, target) == pytest.approx(route.cost_m, abs=0.5)
    assert len(route.points) == 2


def test_snapping_limits_and_unreachable_targets() -> None:
    g = graph_of(way(1, "residential", [(0, 0), (0, 100)]), way(2, "residential", [(500, 0), (500, 100)]))

    near = g.snap(*at(10, 50))
    assert near is not None
    assert near.distance == pytest.approx(10, abs=0.5)
    assert g.snap(*at(200, 50)) is None  # dalej niż 80 m od jakiejkolwiek ulicy
    assert g.snap(*at(200, 50), max_m=250) is not None

    a, b = g.snap(*at(0, 50)), g.snap(*at(500, 50))
    assert a is not None
    assert b is not None
    assert g.route(a, b, 5000) is None  # dwie osobne wyspy
    assert g.cost_to(g.reach(a, 5000), a, b) is None
    far = g.reach(a, 20)
    assert len(far) < 2 or all(cost <= 20 for cost in far.values())  # zasięg ogranicza wynik


def test_route_beyond_the_limit_is_not_found_and_reach_is_consistent_with_cost_to() -> None:
    g = graph_of(way(1, "residential", [(0, 0), (0, 300)]), way(2, "residential", [(0, 300), (300, 300)]))
    origin, target = g.snap(*at(0, 10)), g.snap(*at(290, 300))
    assert origin is not None
    assert target is not None

    assert g.route(origin, target, 100) is None
    full = g.route(origin, target, 1000)
    assert full is not None
    assert g.cost_to(g.reach(origin, 1000), origin, target) == pytest.approx(full.cost_m, abs=1)
    assert g.node_count == 3
    assert g.segment_count == 2


def test_graph_file_round_trip_and_error_handling(tmp_path: Path) -> None:
    data = build_graph(block(way(5, "footway", [(0, 150), (100, 150)]), way(6, "steps", [(0, 0), (0, 50)])))
    path = tmp_path / "walk.sqlite"

    write_graph(path, data, source="test", bbox=(54.3, 18.5, 54.4, 18.7))
    loaded = read_graph(path)
    meta = read_meta(path)

    assert loaded == data
    assert meta["schema_version"] == str(SCHEMA_VERSION)
    assert meta["bbox"] == "54.30000,18.50000,54.40000,18.70000"
    assert any(data.seg_inner)
    write_graph(path, GraphData(), source="pusty", bbox=(0, 0, 1, 1))  # zapis zastępuje stary plik
    assert read_graph(path).lat == []

    with pytest.raises(WalkGraphError, match="make data-walk"):
        read_meta(tmp_path / "brak.sqlite")
    with closing(sqlite3.connect(path)) as con, con:
        con.execute("UPDATE meta SET value = '999' WHERE key = 'schema_version'")
    with pytest.raises(WalkGraphError, match="wersję"):
        read_graph(path)
    (tmp_path / "zepsuty.sqlite").write_text("to nie jest baza", encoding="utf-8")
    with pytest.raises(WalkGraphError, match="Nie można odczytać"):
        read_meta(tmp_path / "zepsuty.sqlite")
    broken = tmp_path / "bez_tabel.sqlite"
    with closing(sqlite3.connect(broken)) as con:
        con.executescript(
            "CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);"
            f"INSERT INTO meta VALUES ('schema_version', '{SCHEMA_VERSION}');"
        )
    with pytest.raises(WalkGraphError, match="Nie można odczytać"):
        read_graph(broken)


def test_overpass_query_tiles_and_retries() -> None:
    bbox = (54.30, 18.50, 54.50, 18.90)
    tiles = split_bbox(bbox, 2, 2)

    query = query_for(bbox)

    assert len(tiles) == 4
    assert tiles[0] == (54.30, 18.50, pytest.approx(54.40), pytest.approx(18.70))
    assert tiles[-1][2:] == (pytest.approx(54.50), pytest.approx(18.90))
    assert "54.30000,18.50000,54.50000,18.90000" in query
    assert "out geom" in query
    assert "footway" in query
    assert "motorway" not in query

    calls: list[str] = []
    delays: list[float] = []

    def flaky(server: str, _query: str) -> dict[str, Any]:
        calls.append(server)
        if len(calls) == 1:
            raise OverpassError("502")
        if len(calls) == 2:
            return {"remark": "timeout"}
        return {"elements": [{"type": "way", "id": 1}, "śmieć"]}

    ways = fetch_ways(bbox, post=flaky, sleep=delays.append, servers=("a", "b"))

    assert ways == [{"type": "way", "id": 1}]
    assert calls == ["a", "b", "a"]  # kolejne próby zmieniają serwer
    assert len(delays) == 2

    def down(_server: str, _query: str) -> dict[str, Any]:
        raise OverpassError("brak połączenia")

    with pytest.raises(OverpassError, match="6 prób"):
        fetch_ways(bbox, post=down, sleep=lambda _s: None, servers=("a",))


def test_overpass_http_layer(monkeypatch: pytest.MonkeyPatch) -> None:
    class Reply(io.BytesIO):
        def __enter__(self) -> "Reply":
            return self

        def __exit__(self, *_: object) -> None:
            return None

    seen: list[Any] = []

    def ok(request: Any, **_: object) -> Reply:
        seen.append(request)
        return Reply(b'{"elements": []}')

    monkeypatch.setattr("urllib.request.urlopen", ok)
    assert _http_post("https://x", "zapytanie") == {"elements": []}
    assert b"data=zapytanie" in seen[0].data

    monkeypatch.setattr("urllib.request.urlopen", lambda *_, **__: Reply(b"[1]"))
    with pytest.raises(OverpassError, match="Nieoczekiwana"):
        _http_post("https://x", "q")

    def offline(*_: object, **__: object) -> None:
        raise urllib.error.URLError("brak sieci")

    monkeypatch.setattr("urllib.request.urlopen", offline)
    with pytest.raises(OverpassError, match="brak sieci"):
        _http_post("https://x", "q")


def test_build_command_uses_stop_area_caches_tiles_and_deduplicates_ways(
    tmp_path: Path, timetable_db: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fetched: list[Any] = []
    shared = way(1, "residential", [(0, 0), (0, 100)])  # ta sama droga w obu kafelkach

    def fetch(tile: Any) -> list[dict[str, Any]]:
        fetched.append(tile)
        return [shared, way(2 + len(fetched), "footway", [(10 * len(fetched), 0), (10 * len(fetched), 50)])]

    args = ["--db", str(tmp_path / "walk.sqlite"), "--cache-dir", str(tmp_path / "osm"), "--timetable-db"]
    args += [str(timetable_db), "--tiles", "2x1"]

    assert main(args, fetch=fetch) == 0
    first = capsys.readouterr().out
    graph = read_graph(tmp_path / "walk.sqlite")

    assert len(fetched) == 2
    assert len(graph.seg_u) == 3  # wspólna droga tylko raz, plus po jednej własnej na kafelek
    assert "Gotowe" in first
    assert "ODbL" in first
    south, _west, north, _east = split_bbox(stops_bbox(timetable_db), 1, 1)[0]
    assert south < 54.35 < north  # obszar obejmuje przystanki testowego rozkładu z marginesem

    assert main(args, fetch=fetch) == 0  # drugi raz z zapisanych kafelków, bez pobierania
    assert len(fetched) == 2
    assert main([*args, "--refresh"], fetch=fetch) == 0
    assert len(fetched) == 4


def test_build_command_reports_problems_without_a_traceback(
    tmp_path: Path, timetable_db: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    common = ["--db", str(tmp_path / "walk.sqlite"), "--cache-dir", str(tmp_path / "osm")]

    def nothing(_tile: Any) -> list[dict[str, Any]]:
        return []

    def broken(_tile: Any) -> list[dict[str, Any]]:
        raise OverpassError("serwer niedostępny")

    assert main([*common, "--timetable-db", str(tmp_path / "brak.sqlite")], fetch=nothing) == 1
    assert main([*common, "--bbox", "1,2,3"], fetch=nothing) == 1
    assert main([*common, "--bbox", "54.4,18.5,54.3,18.6"], fetch=nothing) == 1
    assert main([*common, "--timetable-db", str(timetable_db), "--tiles", "zle"], fetch=nothing) == 1
    assert main([*common, "--timetable-db", str(timetable_db), "--tiles", "0x2"], fetch=nothing) == 1
    assert main([*common, "--bbox", "54.3,18.5,54.4,18.6"], fetch=nothing) == 1  # brak dróg
    assert main([*common, "--bbox", "54.3,18.5,54.4,18.6", "--refresh"], fetch=broken) == 1
    empty = tmp_path / "pusty.sqlite"
    with closing(sqlite3.connect(empty)) as con, con:
        con.execute("CREATE TABLE stops (stop_id INTEGER, lat REAL, lon REAL)")
    assert main([*common, "--timetable-db", str(empty)], fetch=nothing) == 1
    errors = capsys.readouterr().err
    assert "make data" in errors
    assert "cztery liczby" in errors
    assert "południe musi być mniejsze" in errors
    assert "KOLUMNYxWIERSZE" in errors
    assert "dodatnie" in errors
    assert "Nie znaleziono dróg pieszych" in errors
    assert "serwer niedostępny" in errors
    assert "nie ma przystanków" in errors
    assert parse_bbox("54.3,18.5,54.4,18.6") == (54.3, 18.5, 54.4, 18.6)
    assert parse_tiles("3X2") == (3, 2)


def test_settings_read_walk_options_from_the_environment(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text(f"WALK_DB_PATH={tmp_path / 'inny.sqlite'}\nWALK_INNER_PENALTY=3.5\n", encoding="utf-8")

    custom = Settings.from_env(env)
    default = Settings.from_env(tmp_path / "brak.env")

    assert custom.walk_db_path == tmp_path / "inny.sqlite"
    assert custom.walk_inner_penalty == 3.5
    assert default.walk_db_path.name == "walk.sqlite"
    assert default.walk_inner_penalty == 2.0
    for text, expected in (("0.2", 1.0), ("abc", 2.0), ("", 2.0)):
        env.write_text(f"WALK_INNER_PENALTY={text}\n", encoding="utf-8")
        assert Settings.from_env(env).walk_inner_penalty == expected


def test_stops_bbox_roundtrips_through_json(timetable_db: Path) -> None:
    south, west, north, east = stops_bbox(timetable_db)

    assert json.loads(json.dumps([south, west, north, east])) == [south, west, north, east]
    assert north - south > 0.04  # rozpiętość przystanków testowych (54,35–54,40) plus margines
