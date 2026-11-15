"""Profil dojścia pieszo: które drogi OSM są dla pieszych i ile „kosztuje” ich przejście (ADR 0008).

Profil jest zachowawczy: przyjmujemy to, co z natury publiczne (ulice, chodniki, przejścia, ciągi piesze),
a wykluczamy drogi jawnie prywatne, podjazdy i uliczki parkingowe. Ścieżki wewnątrz kwartałów nie są
zakazane (OSM nie zna statusu własności, a zakaz odcina osiedla od przystanków), tylko dostają karę
przy ładowaniu grafu.
"""

from collections.abc import Mapping
from enum import IntEnum

STEP_FACTOR = 2.0  # schody są wolniejsze: koszt jak dla dwa razy dłuższego odcinka
PRIVATE_ACCESS = frozenset(
    {
        "private",
        "no",
        "customers",
        "delivery",
        "permit",
        "emergency",
        "destination",
        "agricultural",
        "forestry",
    }
)
FOOT_ALLOWED = frozenset({"yes", "designated", "permissive"})
FOOT_FORBIDDEN = frozenset({"no", "private", "use_sidepath"})
STREETS = frozenset(
    {
        "residential",
        "living_street",
        "unclassified",
        "tertiary",
        "tertiary_link",
        "secondary",
        "secondary_link",
        "primary",
        "primary_link",
    }
)
SIDEWALK_LABELS = frozenset({"sidewalk", "link", "traffic_island"})

# Wartości `highway`, o które pytamy Overpass: wszystko, co profil może przyjąć (reszta tylko zwiększa dane).
OVERPASS_HIGHWAYS = (
    "footway|pedestrian|path|steps|living_street|residential|unclassified|tertiary|tertiary_link|"
    "secondary|secondary_link|primary|primary_link|cycleway|service|track|bridleway"
)


class RoadClass(IntEnum):
    STREET = 0
    SIDEWALK = 1
    CROSSING = 2
    ALLEY = 3
    SERVICE_FOOT = 4  # `service` z jawnym `foot=yes/designated/permissive`
    FOOTWAY = 5  # `footway` bez opisu: często chodnik, czasem ścieżka między budynkami
    PATH = 6
    STEPS = 7
    CYCLEWAY_FOOT = 8
    TRACK_FOOT = 9


# Klasy, wzdłuż których chodzi się „po ulicy”: punkt odniesienia dla oznaczania ścieżek wewnątrz kwartału.
STREET_LIKE = frozenset({RoadClass.STREET, RoadClass.SIDEWALK, RoadClass.CROSSING, RoadClass.ALLEY})
# Klasy, które mogą być ścieżką wewnątrz kwartału (gdy leżą daleko od ulicy).
INNER_CANDIDATES = frozenset({RoadClass.FOOTWAY, RoadClass.PATH})


def classify(tags: Mapping[str, str]) -> tuple[RoadClass, float] | None:
    """Klasa drogi i mnożnik kosztu albo `None`, gdy pieszy tędy nie idzie."""
    highway = tags.get("highway")
    foot = tags.get("foot")
    if foot in FOOT_FORBIDDEN or tags.get("indoor") == "yes":
        return None
    if tags.get("access") in PRIVATE_ACCESS and foot not in FOOT_ALLOWED:
        return None
    if highway == "steps":
        return RoadClass.STEPS, STEP_FACTOR
    if highway in ("footway", "pedestrian", "path"):
        return _pedestrian_way(highway, tags.get("footway")), 1.0
    if highway in STREETS:
        return RoadClass.STREET, 1.0
    if highway == "cycleway":
        return (RoadClass.CYCLEWAY_FOOT, 1.0) if foot in FOOT_ALLOWED else None
    if highway == "service":
        if foot in FOOT_ALLOWED:
            return RoadClass.SERVICE_FOOT, 1.0
        return (RoadClass.ALLEY, 1.0) if tags.get("service") == "alley" else None
    if highway in ("track", "bridleway") and foot in FOOT_ALLOWED:
        return RoadClass.TRACK_FOOT, 1.0
    return None


def _pedestrian_way(highway: str, label: str | None) -> RoadClass:
    if label == "crossing":
        return RoadClass.CROSSING
    if highway == "pedestrian" or label in SIDEWALK_LABELS:
        return RoadClass.SIDEWALK
    return RoadClass.FOOTWAY if highway == "footway" else RoadClass.PATH
