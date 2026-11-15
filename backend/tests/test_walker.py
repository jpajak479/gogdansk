"""Dojście po ulicach w wyszukiwaniu (ADR 0008, etap 2): router, przejścia, odwrót do linii prostej."""

from contextlib import closing
from pathlib import Path

import pytest

from app.services.catalog import TimetableCatalog
from app.services.geo import haversine_m, walk_seconds
from app.services.journey_search import NoStopsNearbyError, search_variants
from app.services.walk import SPEED_MS
from app.services.walk_graph import build_graph
from app.services.walk_store import write_graph
from app.services.walker import FOOTPATH_MAX_COST_M, StreetWalker, street_footpaths
from tests.helpers import DESTINATION, ORIGIN, trip, world
from tests.test_walk import at, graph_of, way

H = 3600
# Rzeka z jednym mostem: brzegi dzieli 100 m w linii prostej, ale droga mostem to 700 m.
WEST = way(1, "residential", [(-300, -50), (0, -50), (300, -50)])
EAST = way(2, "residential", [(-300, 50), (0, 50), (300, 50)])
BRIDGE = way(3, "residential", [(300, -50), (300, 50)])


def river() -> StreetWalker:
    return StreetWalker(graph_of(WEST, EAST, BRIDGE))


def test_nearby_uses_the_bridge_not_the_straight_line_and_keeps_only_reachable_stops() -> None:
    walker = river()
    stops = {1: at(0, 50), 2: at(0, -50), 3: at(-250, -50), 4: at(5000, 5000)}

    found = walker.nearby(*at(0, -50), stops)

    assert found is not None
    assert found[2] <= 2
    assert found[1] == pytest.approx(700 / SPEED_MS, abs=3)  # 560 s, a nie 100 m w linii prostej
    assert found[1] > walk_seconds(haversine_m(*at(0, -50), *at(0, 50)))
    assert found[3] == pytest.approx(250 / SPEED_MS, abs=3)
    assert 4 not in found  # daleko poza limitem 15 minut


def test_nearby_returns_none_far_from_streets_and_keeps_a_stop_off_the_network_with_a_straight_estimate() -> (
    None
):
    walker = river()
    assert walker.nearby(*at(0, 5000), {1: at(0, 50)}) is None
    found = walker.nearby(*at(0, -50), {7: at(0, -140)})  # słupek 90 m od ulicy: poza siecią
    assert found == {7: walk_seconds(haversine_m(*at(0, -50), *at(0, -140)))}


def test_nearby_keeps_the_forty_closest_stops() -> None:
    long_street = way(9, "residential", [(0, 0), (0, 1000)])
    walker = StreetWalker(graph_of(long_street))
    stops = {i: at(0, 20 * i) for i in range(1, 51)}

    found = walker.nearby(*at(0, 0), stops)

    assert found is not None
    assert len(found) == 40
    assert set(found) == set(range(1, 41))


def test_between_reports_whether_streets_were_used() -> None:
    walker = river()
    seconds, by_streets = walker.between(at(0, -50), at(0, 50))
    assert by_streets
    assert seconds == pytest.approx(700 / SPEED_MS, abs=3)
    seconds, by_streets = walker.between(at(0, -50), at(0, 6000))
    assert not by_streets
    assert seconds == walk_seconds(haversine_m(*at(0, -50), *at(0, 6000)))


def test_street_footpaths_replace_straight_estimates_and_drop_pairs_without_a_short_way() -> None:
    walker = river()
    stops = {1: at(0, -50), 2: at(250, -50), 3: at(0, 50), 4: at(0, -140)}
    straight = {1: [(2, 111), (3, 80), (4, 70)], 2: [(1, 111)], 3: [(1, 80)], 4: [(1, 70)]}

    refined = street_footpaths(walker, straight, stops)

    assert refined[1][0] == (2, pytest.approx(250 / SPEED_MS, abs=3))
    assert all(other != 3 for other, _ in refined[1])  # most daje 700 m > 500 m: przejścia nie ma
    assert refined[4] == [(1, 70)]  # słupek poza siecią zostaje z szacunkiem
    assert FOOTPATH_MAX_COST_M == 500


def test_search_falls_back_to_straight_line_stops_when_walker_cannot_place_the_origin() -> None:
    tt = world([trip("t", [1, 3], [8 * H, 8 * H + 600], "A")], {1: ORIGIN, 3: DESTINATION})

    class Stub:
        def nearby(self, lat, lon, candidates):  # type: ignore[no-untyped-def]
            return None  # punkt poza siecią: wracamy do linii prostej

        def between(self, a, b):  # type: ignore[no-untyped-def]
            return 1234, True

    plain = search_variants(tt, ORIGIN, DESTINATION, start=8 * H - 300)
    stubbed = search_variants(tt, ORIGIN, DESTINATION, start=8 * H - 300, walker=Stub())

    assert stubbed.origin_stops == plain.origin_stops  # odwrót do linii prostej: te same przystanki
    assert plain.walk_only_seconds != 1234
    assert stubbed.walk_only_seconds == 1234


def test_search_uses_street_times_for_sources() -> None:
    tt = world([trip("t", [1, 3], [8 * H, 8 * H + 600], "A")], {1: ORIGIN, 3: DESTINATION})

    class Slow:
        def nearby(self, lat, lon, candidates):  # type: ignore[no-untyped-def]
            near = {i: p for i, p in candidates.items() if haversine_m(lat, lon, *p) < 500}
            return dict.fromkeys(near, 600)  # pół kilometra „naokoło”: 10 minut

        def between(self, a, b):  # type: ignore[no-untyped-def]
            return 100, True

    result = search_variants(tt, ORIGIN, DESTINATION, start=8 * H - 900, walker=Slow())

    [variant, *_] = result.variants
    assert variant.leave_time == 8 * H - 600  # trzeba wyjść 10 min wcześniej: dojście po „ulicach” trwa 600 s


def test_search_without_stops_in_either_mode_still_reports_no_stops_nearby() -> None:
    tt = world([trip("t", [1, 3], [8 * H, 8 * H + 600], "A")], {1: ORIGIN, 3: DESTINATION})

    class Nothing:
        def nearby(self, lat, lon, candidates):  # type: ignore[no-untyped-def]
            return {}

        def between(self, a, b):  # type: ignore[no-untyped-def]
            return 1, True

    with pytest.raises(NoStopsNearbyError):
        search_variants(tt, (54.5, 18.9), DESTINATION, start=8 * H, walker=Nothing())


def write_river(path: Path) -> Path:
    write_graph(path, build_graph([WEST, EAST, BRIDGE]), "test", (54.3, 18.5, 54.4, 18.7))
    return path


def test_catalog_loads_the_street_walker_lazily_and_survives_missing_or_broken_files(
    tmp_path: Path, timetable_db: Path
) -> None:
    assert TimetableCatalog(timetable_db).walker() is None
    assert TimetableCatalog(timetable_db, walk_path=tmp_path / "brak.sqlite").walker() is None
    broken = tmp_path / "zepsuty.sqlite"
    broken.write_text("to nie jest graf")
    assert TimetableCatalog(timetable_db, walk_path=broken).walker() is None
    good = TimetableCatalog(timetable_db, walk_path=write_river(tmp_path / "walk.sqlite"))
    assert isinstance(good.walker(), StreetWalker)
    assert good.walker() is good.walker()  # wczytany raz


def test_catalog_timetable_gets_street_footpaths_only_with_a_graph(
    tmp_path: Path, timetable_db: Path
) -> None:
    plain = TimetableCatalog(timetable_db).timetable("20261113")
    with_graph = TimetableCatalog(timetable_db, walk_path=write_river(tmp_path / "walk.sqlite"))
    refined = with_graph.timetable("20261113")

    assert plain.footpaths  # przystanki 1 i 2 (Dworzec) leżą blisko siebie
    # Graf testowy leży gdzie indziej niż przystanki: nic nie przyklejono, więc zostaje szacunek.
    assert refined.footpaths == plain.footpaths
    assert with_graph.timetable("20261114").footpaths is refined.footpaths  # policzone raz dla wszystkich dni


def test_warm_up_loads_graph_and_footpaths_and_ignores_dates_outside_the_timetable(
    tmp_path: Path, timetable_db: Path
) -> None:
    catalog = TimetableCatalog(timetable_db, walk_path=write_river(tmp_path / "walk.sqlite"))
    assert catalog.has_street_walker()

    catalog.warm_up("20300101")  # poza rozkładem: bez wyjątku
    assert catalog._footpaths is None
    catalog.warm_up("20261113")
    assert catalog._footpaths is not None

    TimetableCatalog(timetable_db).warm_up("20261113")  # bez grafu nic się nie dzieje
    assert not TimetableCatalog(timetable_db).has_street_walker()


def test_app_warms_up_the_street_walker_in_the_background(tmp_path: Path, timetable_db: Path) -> None:
    from datetime import datetime

    from fastapi.testclient import TestClient

    from app.config import Settings
    from app.main import create_app

    walk = write_river(tmp_path / "walk.sqlite")
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'u.sqlite'}", timetable_db_path=timetable_db, walk_db_path=walk
    )
    app = create_app(settings, clock=lambda: datetime.fromisoformat("2026-11-13T10:00:00+01:00"))
    with TestClient(app):
        pass  # zamknięcie aplikacji czeka na wątek rozgrzewki
    app.state.db.dispose()
    assert not app.state.warm_up_thread.is_alive()
    assert app.state.catalog._footpaths is not None  # rozgrzewka naprawdę policzyła przejścia


def test_street_path_goes_over_the_bridge_and_ends_exactly_at_the_given_points() -> None:
    walker = river()
    a, b = at(0, -50), at(0, 50)

    path = walker.path(a, b)

    assert path is not None
    assert path[0] == a
    assert path[-1] == b
    assert any(abs(lat - at(300, 0)[0]) < 1e-6 for lat, _ in path)  # przechodzi przez most
    assert walker.path(a, at(0, 6000)) is None  # punkt poza siecią


def test_walk_geometry_uses_streets_goes_through_via_when_time_matches_and_falls_back() -> None:
    from app.services.journey_service import _walk_geometry

    walker = river()
    a, b, c = at(0, -50), at(0, 50), at(300, 0)
    direct_s = walker.between(a, b)[0]
    through_s = walker.between(a, c)[0] + walker.between(c, b)[0]

    path, method = _walk_geometry(walker, a, b, direct_s, None)
    assert method == "streets"
    assert path[0] == a
    assert path[-1] == b
    via_path, via_method = _walk_geometry(walker, a, b, through_s, c)
    assert via_method == "streets"
    assert c in via_path  # kreska przechodzi przez pinezkę C
    plain_path, _ = _walk_geometry(walker, a, b, direct_s, c)  # czas wprost: C nie jest na drodze
    assert c not in plain_path
    assert _walk_geometry(walker, a, at(0, 6000), 100, None) == ([a, at(0, 6000)], "straight_line")
    assert _walk_geometry(None, a, b, 100, None) == ([a, b], "straight_line")


def test_api_walk_leg_carries_a_straight_path_without_a_graph(api) -> None:  # type: ignore[no-untyped-def]
    params = {
        "from_lat": 54.3512,
        "from_lon": 18.6405,
        "to_lat": 54.37,
        "to_lon": 18.61,
        "depart_at": "2026-11-13T06:50:00",
    }
    body = api.get("/api/v1/journeys", params=params).json()
    walks = [leg for v in body["variants"] for leg in v["legs"] if leg["type"] == "walk"]
    assert walks
    assert all(leg["method"] == "straight_line" and len(leg["path"]) == 2 for leg in walks)


def test_api_serves_the_built_frontend_next_to_the_api_when_configured(
    tmp_path: Path, timetable_db: Path
) -> None:
    from fastapi.testclient import TestClient

    from app.config import Settings
    from app.main import create_app

    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<title>GoGdańsk</title>")
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'u.sqlite'}", timetable_db_path=timetable_db, frontend_dist=dist
    )
    app = create_app(settings)
    client = TestClient(app)
    try:
        assert "GoGdańsk" in client.get("/").text
        assert client.get("/api/v1/health").status_code == 200  # API ma pierwszeństwo przed plikami
        assert client.get("/nie-ma-takiego-pliku").status_code == 404
    finally:
        app.state.db.dispose()
    missing = create_app(
        Settings(
            database_url=f"sqlite:///{tmp_path / 'u2.sqlite'}",
            timetable_db_path=timetable_db,
            frontend_dist=tmp_path / "brak",
        )
    )
    assert TestClient(missing).get("/").status_code == 404  # brak katalogu: sam API
    missing.state.db.dispose()


# --- poprawki po review (14.11.2026) -----------------------------------------------------------------


def test_clip_shape_on_a_loop_keeps_the_stop_order_and_the_short_stretch() -> None:
    from app.services.shapes import clip_shape

    out = [at(0, x) for x in range(0, 1001, 100)]
    shape = [*out, *[at(20, x) for x in range(1000, -1, -100)]]  # tam i z powrotem tą samą ulicą (pętla)

    outbound = clip_shape(shape, at(0, 0), at(0, 800))
    assert outbound is not None
    assert outbound[1:-1] == out[0:9]  # krótszy fragment tam, nie dojazd przez całą pętlę

    around = clip_shape(shape, at(0, 900), at(20, 0))
    assert around is not None
    assert around[1] == out[9]
    assert around[-2] == shape[-1]  # wysiadanie na końcu pętli, po powrocie


def test_clip_shape_for_two_stops_at_the_same_vertex_returns_the_vertex_between_them() -> None:
    from app.services.shapes import clip_shape

    shape = [at(0, 0), at(0, 500), at(0, 1000)]
    board, alight = at(5, 498), at(-5, 502)

    assert clip_shape(shape, board, alight) == [board, shape[1], alight]


def test_nearby_with_a_street_walker_that_finds_nothing_means_no_stops_not_a_straight_line_guess() -> None:
    tt = world([trip("t", [1, 3], [8 * H, 8 * H + 600], "A")], {1: ORIGIN, 3: DESTINATION})

    class Nothing:
        def nearby(self, lat, lon, candidates):  # type: ignore[no-untyped-def]
            return {}  # punkt w sieci, ale żaden przystanek nie jest osiągalny w 15 minut

        def between(self, a, b):  # type: ignore[no-untyped-def]
            return 1, True

    with pytest.raises(NoStopsNearbyError):
        search_variants(tt, ORIGIN, DESTINATION, start=8 * H, walker=Nothing())


def test_between_beyond_the_street_limit_is_not_replaced_by_a_short_straight_estimate() -> None:
    from app.services.walker import BETWEEN_MAX_S

    long_street = way(9, "residential", [(0, 0), (0, 2000), (0, 4000)])
    walker = StreetWalker(graph_of(long_street))
    a, b = at(0, 0), at(0, 3500)  # 3,5 km po ulicy: ponad limitem 3 km

    seconds, by_streets = walker.between(a, b)

    assert not by_streets
    assert seconds > BETWEEN_MAX_S  # wołający odrzuca „idź pieszo” (limit 40 min)
    assert walker.path(a, b) is None


def test_walk_geometry_ties_prefer_via_and_work_without_a_graph() -> None:
    from app.services.journey_service import _walk_geometry

    a, c, b = at(0, 0), at(0, 100), at(0, 200)  # C leży dokładnie na drodze A→B
    seconds = walk_seconds(haversine_m(*a, *b))

    path, method = _walk_geometry(None, a, b, seconds, c)

    assert method == "straight_line"
    assert path == [a, c, b]  # remis czasu: pinezka C jest na kresce, także bez grafu
    assert _walk_geometry(river(), a, b, seconds, None)[0][0] == a


def test_nearby_stops_rank_by_street_time_and_drop_stops_beyond_the_walking_limit(
    timetable_db: Path,
) -> None:
    from datetime import datetime

    from app.services.stop_board import nearby_stops

    class StreetCatalog(TimetableCatalog):
        def walker(self):  # type: ignore[no-untyped-def]
            class Stub:
                def nearby(self, lat, lon, candidates):  # type: ignore[no-untyped-def]
                    return {2: 100}  # stop 2 jest bliżej po ulicach; stop 1 (linia prosta) za rzeką

                def between(self, a, b):  # type: ignore[no-untyped-def]
                    return 1, True

                def path(self, a, b):  # type: ignore[no-untyped-def]
                    return None

            return Stub()

    now = datetime.fromisoformat("2026-11-13T10:00:00+01:00")
    plain = nearby_stops(TimetableCatalog(timetable_db), 54.3500, 18.6400, 600, 6, now, now, None)
    streets = nearby_stops(StreetCatalog(timetable_db), 54.3500, 18.6400, 600, 6, now, now, None)

    assert plain[0].id == 1  # linia prosta: Dworzec 01 stoi w punkcie startu
    assert [stop.id for stop in streets] == [2]
    assert streets[0].walk_seconds == 100


def test_shapes_errors_and_corrupt_rows_are_reported_calmly(tmp_path: Path) -> None:
    import sqlite3
    import zipfile as zf

    from app.services.shapes import ShapesError, ShapeStore, build_shapes

    headers_only = tmp_path / "h.zip"
    with zf.ZipFile(headers_only, "w") as archive:
        archive.writestr("shapes.txt", "shape_id,shape_pt_lat,shape_pt_lon,shape_pt_sequence\n")
        archive.writestr("trips.txt", "route_id,service_id,trip_id,shape_id\n")
    with pytest.raises(ShapesError):
        build_shapes(headers_only, tmp_path / "a.sqlite")
    broken = tmp_path / "b.zip"
    broken.write_text("to nie jest zip")
    with pytest.raises(ShapesError):
        build_shapes(broken, tmp_path / "b.sqlite")

    db = tmp_path / "shapes.sqlite"
    with closing(sqlite3.connect(db)) as con, con:
        con.executescript("CREATE TABLE shapes (shape_id TEXT PRIMARY KEY, pts BLOB);")
        con.executescript("CREATE TABLE trip_shape (trip_id TEXT PRIMARY KEY, shape_id TEXT);")
        con.execute("INSERT INTO shapes VALUES ('s', x'0102030405')")
        con.execute("INSERT INTO trip_shape VALUES ('t', 's')")
    with closing(ShapeStore(db)) as store:
        assert store.shape_for_trip("t") is None  # długość blobu nie jest wielokrotnością 16 B


def test_graph_file_is_written_atomically_and_overpass_does_not_sleep_after_the_last_attempt(
    tmp_path: Path,
) -> None:
    from app.clients.overpass import ATTEMPTS, OverpassError, fetch_ways
    from app.services.walk_graph import GraphData
    from app.services.walk_store import read_graph

    path = write_river(tmp_path / "walk.sqlite")
    before = read_graph(path).lat
    bad = GraphData(
        lat=[1.0], lon=[1.0], seg_u=[0], seg_v=[0], seg_length=[], seg_class=[], seg_factor=[], seg_inner=[]
    )
    with pytest.raises(ValueError, match="shorter"):
        write_graph(path, bad, "test", (0.0, 0.0, 1.0, 1.0))
    assert read_graph(path).lat == before  # stary plik cały
    assert not list(tmp_path.glob("*.tmp"))

    sleeps: list[float] = []

    def failing(server: str, query: str) -> dict:  # type: ignore[type-arg]
        raise OverpassError("503")

    with pytest.raises(OverpassError):
        fetch_ways((0.0, 0.0, 0.1, 0.1), post=failing, sleep=sleeps.append)
    assert len(sleeps) == ATTEMPTS - 1


def test_nearby_drops_isolated_segments_and_stops_exceeding_15_min_on_final_leg(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import app.services.walker as walker_module

    # Prosta ulica (600 m), dalej schody ×2 wypychają koszt końcowy ponad 15 min (1125 m);
    # osobny odcinek-wyspa w promieniu < 1100 m przykleja przystanek nr 1 bez dojścia od startu.
    street = way(1, "residential", [(0, 0), (0, 600)])
    stairs = way(2, "steps", [(0, 600), (0, 1200)])
    island = way(3, "residential", [(500, 0), (500, 50)])
    walker = StreetWalker(graph_of(street, stairs, island))
    stops = {1: at(500, 20), 2: at(0, 1000), 3: at(0, 100)}

    found = walker.nearby(*at(0, 0), stops)

    assert found is not None
    assert set(found) == {3}

    monkeypatch.setattr(walker_module, "SNAP_CACHE_MAX", 1)
    cached = walker.nearby(*at(0, 0), {4: at(0, 200)})
    assert cached is not None
    assert 4 in cached
    assert len(walker._stop_snaps) == 1


def test_plan_journeys_with_via_uses_street_walker_end_to_end(tmp_path: Path) -> None:
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from app.services.gtfs_import import import_gtfs
    from app.services.journey_service import plan_journeys
    from tests.conftest import write_gtfs_zip

    def osm_way(way_id: int, pts: list[tuple[float, float]]) -> dict[str, object]:
        return {
            "type": "way",
            "id": way_id,
            "nodes": [round(la * 1e6) * 10**9 + round(lo * 1e6) for la, lo in pts],
            "geometry": [{"lat": la, "lon": lo} for la, lo in pts],
            "tags": {"highway": "residential"},
        }

    # Słupki z domyślnego fixture: stop 1 = Dworzec (54.35, 18.64), stop 3 = Politechnika (54.37, 18.61).
    # Budujemy ulicę start → pinezka C → Dworzec 01 oraz osobną ulicę przy Politechnice.
    origin = (54.3485, 18.6400)
    via = (54.3492, 18.6400)
    stop_1 = (54.3500, 18.6400)
    stop_3 = (54.3700, 18.6100)
    dest = (54.3708, 18.6100)
    walk_db = tmp_path / "walk.sqlite"
    write_graph(
        walk_db,
        build_graph([osm_way(10, [origin, via, stop_1]), osm_way(11, [stop_3, dest])]),
        "test",
        (54.34, 18.60, 54.38, 18.65),
    )
    tt_db = tmp_path / "tt.sqlite"
    import_gtfs(write_gtfs_zip(tmp_path / "gtfs.zip"), tt_db)
    catalog = TimetableCatalog(tt_db, walk_path=walk_db)
    now = datetime(2026, 11, 13, 10, 0, tzinfo=ZoneInfo("Europe/Warsaw"))

    try:
        out, _, _ = plan_journeys(catalog, origin, dest, None, 60, now, via=via)
    finally:
        catalog.close()

    assert out.variants
    walks = [leg for leg in out.variants[0].legs if leg.type == "walk"]
    assert len(walks) == 2
    assert all(leg.method == "streets" for leg in walks)
    assert any(abs(pt[0] - via[0]) < 1e-4 and abs(pt[1] - via[1]) < 1e-4 for pt in walks[0].path)


def test_catalog_handles_concurrent_warm_up_lookups_and_shapes(tmp_path: Path) -> None:
    import concurrent.futures
    import threading

    from app.services.gtfs_import import import_gtfs
    from app.services.shapes import build_shapes
    from tests.conftest import write_gtfs_zip

    gtfs = write_gtfs_zip(
        tmp_path / "gtfs.zip",
        shapes__txt=(
            "shape_id,shape_pt_lat,shape_pt_lon,shape_pt_sequence\n"
            "s1,54.3500,18.6400,0\ns1,54.3600,18.6500,1\ns1,54.3700,18.6100,2\n"
        ),
    )
    tt_db = tmp_path / "tt.sqlite"
    shapes_db = tmp_path / "shapes.sqlite"
    walk_db = write_river(tmp_path / "walk.sqlite")
    import_gtfs(gtfs, tt_db)
    build_shapes(gtfs, shapes_db)
    catalog = TimetableCatalog(tt_db, shapes_path=shapes_db, walk_path=walk_db)
    barrier = threading.Barrier(6)

    def worker(idx: int) -> tuple[str, int, int]:
        barrier.wait()
        walker = catalog.walker()
        assert walker is not None
        if idx % 2 == 0:
            catalog.warm_up("20261113")
        tt = catalog.timetable("20261113")
        meta = catalog.meta()
        headsign = catalog.headsign("10202611131006_11_10-01")
        shape = catalog.ride_path("10202611131006_11_10-01", (54.35, 18.64), (54.37, 18.61))
        nearby = walker.nearby(*at(0, -50), {1: at(0, 50), 2: at(0, -50)})
        assert tt.footpaths is not None
        assert nearby is not None
        assert 2 in nearby
        assert shape is not None
        assert len(shape) == 5
        return headsign, meta.stops, len(shape)

    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(worker, range(6)))
    finally:
        catalog.close()

    assert len(set(results)) == 1
    assert results[0] == ("Politechnika", 4, 5)
