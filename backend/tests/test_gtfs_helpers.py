import math
import random

import pytest

from app.services.geo import haversine_m
from app.services.gtfs_import import (
    GtfsImportError,
    _batches,
    base_stop_name,
    build_footpaths,
    parse_gtfs_time,
    parse_trip_id_parts,
)


@pytest.mark.parametrize(
    ("text", "seconds"),
    [("00:00:00", 0), ("06:05:09", 21_909), ("24:00:00", 86_400), ("25:10:00", 90_600)],
)
def test_parse_gtfs_time(text: str, seconds: int) -> None:
    assert parse_gtfs_time(text) == seconds


@pytest.mark.parametrize("text", ["", "7:5", "12:61:00", "abc", "12:00"])
def test_parse_gtfs_time_rejects_invalid(text: str) -> None:
    with pytest.raises(GtfsImportError):
        parse_gtfs_time(text)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Wrzeszcz PKP 05", "Wrzeszcz PKP"),
        ("  Politechnika 02  ", "Politechnika"),
        ("Rondo 1", "Rondo 1"),
        ("Św. Wojciech", "Św. Wojciech"),
        ("Dworzec Główny", "Dworzec Główny"),
    ],
)
def test_base_stop_name_strips_only_two_digit_pole_number(name: str, expected: str) -> None:
    assert base_stop_name(name) == expected


def test_parse_trip_id_extracts_date_start_and_trip_number() -> None:
    assert parse_trip_id_parts("199202611131859_12_199-07", "199") == ("20261113", 18 * 3600 + 59 * 60, 12)


def test_parse_trip_id_does_not_confuse_routes_sharing_a_prefix() -> None:
    assert parse_trip_id_parts("100202611131006_11_100-01", "10") is None


def test_parse_trip_id_returns_none_for_unknown_format() -> None:
    assert parse_trip_id_parts("nietypowy-kurs", "20") is None


def test_build_footpaths_links_only_close_stops_in_both_directions() -> None:
    stops = [(1, 54.3500, 18.6400), (2, 54.3502, 18.6405), (3, 54.3700, 18.6100)]

    paths = build_footpaths(stops, max_meters=300)

    assert sorted((a, b) for a, b, _ in paths) == [(1, 2), (2, 1)]
    assert all(0 < meters <= 300 for _, _, meters in paths)


def test_build_footpaths_finds_neighbours_across_grid_cells() -> None:
    # Dwa przystanki ~50 m od siebie, po różnych stronach granicy komórki siatki (0.004°).
    stops = [(1, 54.3999, 18.6400), (2, 54.4003, 18.6400)]

    assert {(a, b) for a, b, _ in build_footpaths(stops)} == {(1, 2), (2, 1)}


def test_build_footpaths_skips_neighbours_beyond_the_limit() -> None:
    # Sąsiednie komórki siatki, ale ok. 400 m od siebie.
    stops = [(1, 54.3500, 18.6400), (2, 54.3536, 18.6400)]

    assert build_footpaths(stops, max_meters=300) == []


def test_batches_split_rows_and_keep_remainder() -> None:
    assert list(_batches(iter(range(5)), size=2)) == [[0, 1], [2, 3], [4]]


def test_batches_have_no_empty_tail_for_exact_multiples() -> None:
    assert list(_batches(iter(range(4)), size=2)) == [[0, 1], [2, 3]]


def test_build_footpaths_finds_east_west_pairs_close_to_the_limit() -> None:
    # Na szerokości Gdańska 0,004° długości to tylko ok. 260 m: para oddalona o ok. 280 m w osi
    # wschód-zachód leży w sąsiedniej, a przy stałej siatce 0,004° w odległej o dwie komórce.
    lon_step = 280 / (111_320 * math.cos(math.radians(54.35)))
    stops = [(1, 54.35, 18.0), (2, 54.35, 18.0 + lon_step)]

    paths = build_footpaths(stops, max_meters=300)

    assert {(a, b) for a, b, _ in paths} == {(1, 2), (2, 1)}
    assert all(278 <= meters <= 282 for _, _, meters in paths)


def test_build_footpaths_matches_brute_force_on_random_points() -> None:
    rng = random.Random(7)
    stops = [(i, 54.30 + rng.random() * 0.06, 18.50 + rng.random() * 0.12) for i in range(1, 400)]

    got = {(a, b) for a, b, _ in build_footpaths(stops, max_meters=300)}
    expected = {
        (a[0], b[0])
        for a in stops
        for b in stops
        if a[0] != b[0] and haversine_m(a[1], a[2], b[1], b[2]) <= 300
    }

    assert got == expected
    assert len(expected) > 20  # test ma sens tylko, gdy w losowych danych są jakieś pary


def test_build_footpaths_of_nothing_is_empty() -> None:
    assert build_footpaths([]) == []


def test_parse_trip_id_parts_returns_date_start_and_number() -> None:
    from app.services.gtfs_import import parse_trip_id_parts

    assert parse_trip_id_parts("199202611131859_12_199-07", "199") == ("20261113", 18 * 3600 + 59 * 60, 12)
    assert parse_trip_id_parts("nietypowy", "199") is None
