"""Schematy odpowiedzi endpointu zdrowia."""

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str  # „ok”: API odpowiada (także bez rozkładu, wtedy działają np. „Moje trasy”)
    version: str
    timetable_available: bool  # False: brak bazy rozkładu (`make data`), wyszukiwanie zwróci 503
