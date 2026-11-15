from datetime import datetime
from pathlib import Path

import pytest

from app.services import catalog as catalog_module
from app.services.catalog import (
    OutsideTimetableError,
    TimetableCatalog,
    TimetableUnavailableError,
    normalize,
)
from app.services.journey_service import WARSAW, local_datetime, to_warsaw


@pytest.fixture
def catalog(timetable_db: Path) -> TimetableCatalog:
    return TimetableCatalog(timetable_db)


@pytest.mark.parametrize(
    ("text", "expected"),
    [("Łódź Główna", "lodz glowna"), ("  ŻÓŁĆ  ", "zolc"), ("Wrzeszcz PKP", "wrzeszcz pkp")],
)
def test_normalize_removes_polish_diacritics(text: str, expected: str) -> None:
    assert normalize(text) == expected


def test_missing_database_is_reported(tmp_path: Path) -> None:
    with pytest.raises(TimetableUnavailableError, match="make data"):
        TimetableCatalog(tmp_path / "none.sqlite").meta()


def test_meta_is_read_once_and_cached(catalog: TimetableCatalog) -> None:
    first = catalog.meta()

    assert catalog.meta() is first
    assert (first.first_date, first.last_date, first.stops, first.routes) == ("20261113", "20261114", 4, 2)


def test_search_orders_prefix_before_word_start_before_substring(catalog: TimetableCatalog) -> None:
    names = [g.name for g in catalog.search_stops("a")]  # „Daleko”, „Dworzec”, „Politechnika” zawierają „a”

    assert names == ["Daleko", "Politechnika"]  # „Dworzec” nie zawiera „a”
    assert [g.name for g in catalog.search_stops("po")] == ["Politechnika"]
    assert catalog.search_stops("zzz") == []
    assert catalog.search_stops("   ") == []


def test_search_matches_the_start_of_a_later_word() -> None:
    from app.services.catalog import StopGroup

    groups = [
        StopGroup("Stary Rynek", 0, 0, (1,), normalize("Stary Rynek")),
        StopGroup("Rynek", 0, 0, (2,), normalize("Rynek")),
        StopGroup("Pryncypalna", 0, 0, (3,), normalize("Pryncypalna")),
    ]

    class Fake(TimetableCatalog):
        def _stop_groups(self) -> list[StopGroup]:
            return groups

    names = [g.name for g in Fake(Path("unused")).search_stops("ryn")]

    assert names == ["Rynek", "Stary Rynek", "Pryncypalna"]


def test_search_limit_is_applied(catalog: TimetableCatalog) -> None:
    assert len(catalog.search_stops("o", limit=1)) == 1


def test_route_info_distinguishes_tram_from_bus_and_falls_back(catalog: TimetableCatalog) -> None:
    assert (catalog.route_info("10").short_name, catalog.route_info("10").kind) == ("10", "bus")
    assert catalog.route_info("20").kind == "tram"
    assert catalog.route_info("nieznana").short_name == "nieznana"


def test_headsign_lookup(catalog: TimetableCatalog) -> None:
    assert catalog.headsign("10202611131006_11_10-01") == "Politechnika"
    assert catalog.headsign("nie-ma") == ""


def test_timetable_outside_range_is_rejected(catalog: TimetableCatalog) -> None:
    with pytest.raises(OutsideTimetableError) as error:
        catalog.timetable("20261201")

    assert (error.value.first_date, error.value.last_date) == ("20261113", "20261114")


def test_timetables_are_cached_and_old_days_are_evicted(
    catalog: TimetableCatalog, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(catalog_module, "TIMETABLE_CACHE_SIZE", 1)

    first = catalog.timetable("20261113")
    assert catalog.timetable("20261113") is first
    catalog.timetable("20261114")

    assert catalog.timetable("20261113") is not first  # wypchnięty z cache i wczytany ponownie


def test_to_warsaw_handles_missing_naive_and_aware_times() -> None:
    now = datetime.fromisoformat("2026-11-13T09:00:00+00:00")

    assert to_warsaw(None, now).hour == 10
    assert to_warsaw(datetime(2026, 11, 13, 7, 30), now).hour == 7
    assert to_warsaw(datetime.fromisoformat("2026-11-13T07:30:00+00:00"), now).hour == 8


def test_local_datetime_rolls_over_past_midnight() -> None:
    moment = local_datetime("20261113", 25 * 3600 + 10 * 60)

    assert (moment.day, moment.hour, moment.minute) == (14, 1, 10)
    assert moment.tzinfo == WARSAW
