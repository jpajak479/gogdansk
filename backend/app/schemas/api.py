"""Schematy wejścia i wyjścia API (Pydantic)."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, field_validator, model_validator

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Source = Literal["scheduled", "realtime", "estimated", "user_rule"]
Clock = Annotated[str, StringConstraints(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]
Line = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[0-9A-Za-z]{1,6}$")]


class PlaceIn(BaseModel):
    label: Label
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class RouteIn(BaseModel):
    name: Name
    origin: PlaceIn
    via: PlaceIn | None = None
    destination: PlaceIn

    @model_validator(mode="after")
    def places_must_differ(self) -> "RouteIn":
        if (self.origin.lat, self.origin.lon) == (self.destination.lat, self.destination.lon):
            raise ValueError("Start i cel muszą być różnymi miejscami")
        if self.via is not None and (
            (self.via.lat, self.via.lon) == (self.origin.lat, self.origin.lon)
            or (self.via.lat, self.via.lon) == (self.destination.lat, self.destination.lon)
        ):
            raise ValueError("Punkt pośredni musi różnić się od startu i celu")
        return self


class RouteOut(BaseModel):
    id: int
    name: str
    origin: PlaceIn
    via: PlaceIn | None = None
    destination: PlaceIn
    created_at: datetime
    updated_at: datetime


class RuleIn(BaseModel):
    """Reguła użytkownika dla linii na trasie (patrz `app/services/rules.py`)."""

    kind: Literal["penalty", "avoid", "prefer"]
    line: Line
    minutes: int = Field(default=0, ge=0, le=60)
    from_time: Clock | None = None
    to_time: Clock | None = None
    days: list[int] = Field(default_factory=list)
    note: str = Field(default="", max_length=120)

    @field_validator("days")
    @classmethod
    def days_are_weekdays(cls, value: list[int]) -> list[int]:
        if any(day < 1 or day > 7 for day in value) or len(set(value)) != len(value):
            raise ValueError("Dni tygodnia to różne liczby od 1 (poniedziałek) do 7 (niedziela)")
        return sorted(value)

    @model_validator(mode="after")
    def consistent(self) -> "RuleIn":
        if (self.from_time is None) != (self.to_time is None):
            raise ValueError("Podaj obie godziny (od i do) albo żadnej")
        if self.kind == "penalty" and self.minutes < 1:
            raise ValueError("Kara wymaga co najmniej 1 minuty")
        if self.kind != "penalty":
            self.minutes = 0
        return self


class RuleOut(RuleIn):
    id: int
    route_id: int


class StopGroupOut(BaseModel):
    name: str
    lat: float
    lon: float
    stop_count: int


class StopRef(BaseModel):
    id: int
    name: str
    lat: float
    lon: float


class WalkLegOut(BaseModel):
    type: Literal["walk"] = "walk"
    from_name: str | None  # None = punkt startu
    to_name: str | None  # None = punkt celu
    minutes: int
    seconds: int
    estimated: Literal[True] = True  # dojście zawsze jest szacunkiem (po ulicach z OSM albo linia prosta)
    # Droga do narysowania (lat, lon): po ulicach albo prosta; `method` mówi, które z nich.
    path: list[tuple[float, float]] = Field(default_factory=list)
    method: Literal["streets", "straight_line"] = "straight_line"


class PathStopOut(BaseModel):
    id: int
    name: str
    lat: float
    lon: float
    at: datetime


class RideLegOut(BaseModel):
    type: Literal["ride"] = "ride"
    line: str
    route_id: str
    kind: Literal["bus", "tram"]
    headsign: str
    board: StopRef
    alight: StopRef
    departs_at: datetime
    arrives_at: datetime
    source: Source = "scheduled"  # skąd pochodzi godzina odjazdu z przystanku wsiadania
    arrival_source: Source = "scheduled"  # „estimated”: przyjazd to rozkład przesunięty o to samo opóźnienie
    delay_seconds: int | None = None
    rule_minutes: int = 0  # minuty doliczone przez regułę użytkownika (już w `arrives_at`)
    path: list[PathStopOut] = Field(default_factory=list)  # przystanki odcinka, np. do narysowania na mapie
    shape: list[tuple[float, float]] = Field(
        default_factory=list
    )  # przebieg po ulicach (lat, lon); pusty = brak danych
    transfer_at_risk: bool = False  # zapas na przesiadkę poniżej minuty
    transfer_missed: bool = False  # opóźnienie sprawia, że przesiadka jest niemożliwa
    trip_id: str
    service_date: str


class VariantOut(BaseModel):
    leave_at: datetime
    arrive_at: datetime
    duration_minutes: int
    transfers: int
    walk_minutes: int
    labels: list[str]
    notes: list[str] = Field(default_factory=list)  # co zmieniły Twoje reguły
    explanation: list[str] = Field(default_factory=list)  # krótkie wyjaśnienia wariantu (szablonowe)
    source: Source = "scheduled"
    legs: list[WalkLegOut | RideLegOut]


class JourneysOut(BaseModel):
    depart_at: datetime
    window_minutes: int
    live: bool  # czy któryś odcinek ma godzinę z danych na żywo
    live_note: str | None = None
    # Liczba reguł zapisanych przy trasie, z którymi liczono warianty; nie każda musiała zmienić wynik
    # (zmiany w konkretnych wariantach opisują `notes` i `rules_note`).
    rules_applied: int = 0
    rules_note: str | None = None
    origin_stops: int
    destination_stops: int
    walk_only_minutes: int | None
    variants: list[VariantOut]


class MetaOut(BaseModel):
    version: str
    timetable_available: bool
    first_date: str | None = None
    last_date: str | None = None
    stops: int | None = None
    routes: int | None = None


class DepartureOut(BaseModel):
    line: str
    route_id: str
    kind: Literal["bus", "tram"]
    headsign: str
    trip_id: str
    scheduled_at: datetime
    expected_at: datetime  # z opóźnieniem, jeśli jest pomiar na żywo
    delay_seconds: int | None = None
    minutes_until: int
    source: Literal["scheduled", "realtime"] = "scheduled"


class NearbyStopOut(BaseModel):
    id: int
    name: str
    lat: float
    lon: float
    distance_m: int
    walk_seconds: int  # szacunek: po ulicach (OSM, do 15 min) albo linia prosta z narzutem, gdy brak grafu
    walk_minutes: int
    lines: list[str]
    departures: list[DepartureOut]
    # Czy dla tego przystanku są dane na żywo (False: wyłączone, poza horyzontem albo awaria API ZTM).
    live: bool = False


class StopDeparturesOut(BaseModel):
    stop: StopRef
    at: datetime
    live: bool
    live_note: str | None = None
    departures: list[DepartureOut]


class VehicleOut(BaseModel):
    vehicle_id: int
    line: str
    headsign: str
    lat: float
    lon: float
    delay_seconds: int
    speed_kmh: int
    direction: int
    updated_at: datetime
    kind: Literal["bus", "tram"] | None = None  # z rozkładu; None, gdy linii nie da się dopasować


class PlaceOut(BaseModel):
    label: str
    subtitle: str = ""
    lat: float
    lon: float
    kind: Literal["stop", "place", "address"]


class PlacesOut(BaseModel):
    places: list[PlaceOut]
    geocoder_available: bool  # False = podpowiedzi tylko z przystanków ZTM (geokoder nie odpowiada)


AudioMime = Literal["audio/wav", "audio/ogg", "audio/mpeg", "audio/flac", "audio/aac"]
AssistantText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]


class Coordinates(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class AssistantPreviousIn(BaseModel):
    """Poprzednia wymiana, gdy asystent dopytał (żądania są bezstanowe)."""

    heard: AssistantText = ""
    question: AssistantText


class AssistantIn(BaseModel):
    # Nagranie WAV 16 kHz mono do ok. 30 s (base64); frontend ogranicza nagranie do 15 s.
    audio_base64: str | None = Field(default=None, max_length=1_400_000)
    mime_type: AudioMime = "audio/wav"
    text: AssistantText | None = None
    here: Coordinates | None = None  # lokalizacja użytkownika, tylko gdy ją udostępnił
    previous: AssistantPreviousIn | None = None


class ProposalSummaryOut(BaseModel):
    """Najlepszy wariant dla propozycji, policzony przez nasz planer (nie przez model)."""

    leave_at: datetime
    arrive_at: datetime
    duration_minutes: int
    transfers: int
    walk_minutes: int
    lines: list[str]
    source: Source = "scheduled"


class AssistantProposalOut(BaseModel):
    label: str
    reason: str
    origin: PlaceOut
    via: PlaceOut | None = None
    destination: PlaceOut
    summary: ProposalSummaryOut | None  # None, gdy w oknie nie ma połączenia
    depart_in_minutes: int = 0  # za ile minut od teraz liczono `summary` (0 = wyjście od razu)


class AssistantOut(BaseModel):
    kind: Literal["proposals", "question", "none"]
    heard: str  # co asystent zrozumiał z wypowiedzi (do sprawdzenia przez użytkownika)
    message: str
    question: str | None = None
    options: list[str] = Field(default_factory=list)
    proposals: list[AssistantProposalOut] = Field(default_factory=list)


class AssistantStatusOut(BaseModel):
    enabled: bool  # False = brak konfiguracji Gemini (klucz albo Vertex AI) w ustawieniach serwera
    provider: Literal["gemini"] = "gemini"
    demo_url: str | None = None  # wersja online z działającym asystentem (opcjonalnie)
