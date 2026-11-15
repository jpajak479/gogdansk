import pytest

from app.services.geo import haversine_m, walk_seconds


def test_zero_distance_for_same_point() -> None:
    assert haversine_m(54.35, 18.64, 54.35, 18.64) == 0


def test_one_degree_of_latitude_is_about_111_km() -> None:
    assert haversine_m(54.0, 18.0, 55.0, 18.0) == pytest.approx(111_195, rel=0.001)


def test_distance_is_symmetric() -> None:
    forward = haversine_m(54.352, 18.646, 54.381, 18.604)
    backward = haversine_m(54.381, 18.604, 54.352, 18.646)

    assert forward == pytest.approx(backward)


def test_walk_seconds_is_about_one_second_per_meter() -> None:
    # 4,5 km/h = 1,25 m/s, a narzut 1,25 na krzywiznę ulic je równoważy.
    assert walk_seconds(0) == 0
    assert walk_seconds(100) == 100
    assert walk_seconds(450) == 450


def test_walk_seconds_rounds_to_whole_seconds() -> None:
    assert isinstance(walk_seconds(33.3), int)
