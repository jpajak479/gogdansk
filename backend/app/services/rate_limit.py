"""Limit zapytań w oknie przesuwnym (w pamięci procesu), używany przy asystencie AI.

Każde zapytanie do asystenta to kilka płatnych wywołań modelu, a aplikacja nie ma logowania, więc limit chroni
kredyty: osobny dla klienta (na minutę) i wspólny dla serwera (na dobę). Reszta API pozostaje bez limitów.
"""

import threading
import time
from collections import deque
from collections.abc import Callable

MINUTE_S = 60.0
DAY_S = 86_400.0
MAX_KEYS = 10_000  # górny rozmiar pamięci kluczy; przy przekroczeniu wyrzucamy te bez świeżych zapytań


class RateLimiter:
    """`per_minute` zapytań na klucz w ciągu minuty i `per_day` w ciągu doby łącznie (0 = bez limitu)."""

    def __init__(self, per_minute: int, per_day: int, clock: Callable[[], float] = time.monotonic) -> None:
        self._per_minute = per_minute
        self._per_day = per_day
        self._clock = clock
        self._lock = threading.Lock()
        self._by_key: dict[str, deque[float]] = {}
        self._day: deque[float] = deque()

    def check(self, key: str) -> int | None:
        """Zapisuje zapytanie i zwraca `None`, a gdy limit wyczerpany: za ile sekund spróbować ponownie."""
        now = self._clock()
        with self._lock:
            self._drop_older(self._day, now - DAY_S)
            if self._per_day and len(self._day) >= self._per_day:
                return max(1, int(self._day[0] + DAY_S - now) + 1)
            recent = self._by_key.setdefault(key, deque())
            self._drop_older(recent, now - MINUTE_S)
            if self._per_minute and len(recent) >= self._per_minute:
                return max(1, int(recent[0] + MINUTE_S - now) + 1)
            recent.append(now)
            self._day.append(now)
            if len(self._by_key) > MAX_KEYS:
                self._forget_idle(now)
            return None

    @staticmethod
    def _drop_older(events: deque[float], limit: float) -> None:
        while events and events[0] <= limit:
            events.popleft()

    def _forget_idle(self, now: float) -> None:
        for key in [k for k, events in self._by_key.items() if not events or events[-1] <= now - MINUTE_S]:
            del self._by_key[key]
