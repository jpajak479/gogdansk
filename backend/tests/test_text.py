import pytest

from app.services.text import plural


@pytest.mark.parametrize(
    ("count", "expected"),
    [
        (0, "0 wariantów"),
        (1, "1 wariant"),
        (2, "2 warianty"),
        (4, "4 warianty"),
        (5, "5 wariantów"),
        (12, "12 wariantów"),
        (14, "14 wariantów"),
        (22, "22 warianty"),
        (25, "25 wariantów"),
        (112, "112 wariantów"),
    ],
)
def test_plural_follows_polish_rules(count: int, expected: str) -> None:
    assert plural(count, "wariant", "warianty", "wariantów") == expected


def test_duration_matches_the_clocks_the_passenger_sees() -> None:
    from datetime import datetime

    from app.services.units import ceil_minutes, clock_minutes_between

    leave = datetime.fromisoformat("2026-11-14T07:41:05+01:00")
    arrive = datetime.fromisoformat("2026-11-14T08:35:23+01:00")

    assert clock_minutes_between(leave, arrive) == 54  # 07:41 → 08:35 na karcie
    assert ceil_minutes(61) == 2  # dojście pieszo: szacunek w górę
