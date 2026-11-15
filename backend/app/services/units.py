"""Zaokrąglanie czasów pokazywanych pasażerowi."""

import math
from datetime import datetime


def ceil_minutes(seconds: float) -> int:
    """Minuty zaokrąglone w górę, dla szacunków (np. dojście pieszo): lepiej obiecać za dużo niż za mało."""
    return math.ceil(seconds / 60)


def clock_minutes_between(start: datetime, end: datetime) -> int:
    """Minuty między godzinami tak, jak widzi je pasażer na zegarze (GG:MM, sekundy obcięte).

    Godziny po opóźnieniach i dojściu pieszo mają sekundy (np. 07:41:05 → 08:35:23). Liczony z sekund
    czas dałby „07:41 → 08:35, 55 min”; liczony z pełnych minut daje spójne „54 min”.
    """
    return int(end.timestamp() // 60 - start.timestamp() // 60)
