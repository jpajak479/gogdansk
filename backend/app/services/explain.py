"""Szablonowe (deterministyczne) wyjaśnienia wariantów: dlaczego ten wariant i skąd biorą się jego czasy."""

from datetime import datetime

from app.schemas.api import RideLegOut, VariantOut
from app.services.journey_search import (
    LABEL_BASELINE,
    LABEL_EARLIEST,
    LABEL_FEWEST_TRANSFERS,
    LABEL_LEAVE_LATER,
    LABEL_PREFERRED,
)
from app.services.units import clock_minutes_between


def _hm(moment: datetime) -> str:
    return moment.strftime("%H:%M")


def explain(variant: VariantOut, baseline: VariantOut | None) -> list[str]:
    lines: list[str] = []
    labels = set(variant.labels)
    if LABEL_LEAVE_LATER in labels and baseline is not None and baseline is not variant:
        later = clock_minutes_between(baseline.leave_at, variant.leave_at)
        lines.append(
            f"Możesz wyjść o {later} min później niż przy najbliższym odjeździe ({_hm(baseline.leave_at)}) "
            f"i dojedziesz o {_hm(variant.arrive_at)}, czyli nie później."
        )
    if LABEL_BASELINE in labels:
        lines.append(f"Najbliższy odjazd: wyjście o {_hm(variant.leave_at)}.")
    if LABEL_EARLIEST in labels:
        lines.append(f"Najwcześniejszy przyjazd spośród wariantów: {_hm(variant.arrive_at)}.")
    if LABEL_FEWEST_TRANSFERS in labels:
        lines.append(
            "Bez przesiadek." if variant.transfers == 0 else f"Najmniej przesiadek: {variant.transfers}."
        )
    if LABEL_PREFERRED in labels:
        lines.append("Zawiera linię, którą preferujesz.")
    for leg in variant.legs:
        if not isinstance(leg, RideLegOut):
            continue
        if leg.delay_seconds:
            minutes = round(leg.delay_seconds / 60)
            lines.append(
                f"Linia {leg.line}: opóźnienie {minutes:+d} min (pomiar z pojazdu); przyjazd to prognoza."
            )
        if leg.transfer_missed:
            lines.append(f"Przesiadka na linię {leg.line} jest zerwana opóźnieniem.")
        elif leg.transfer_at_risk:
            lines.append(f"Przesiadka na linię {leg.line} jest zagrożona opóźnieniem.")
    lines.extend(variant.notes)
    return lines
