"""Endpoint sprawdzający, czy API działa."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app import __version__
from app.api.deps import get_catalog
from app.schemas.health import HealthResponse
from app.services.catalog import TimetableCatalog, TimetableUnavailableError

router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthResponse)
def health(catalog: Annotated[TimetableCatalog, Depends(get_catalog)]) -> HealthResponse:
    """Status, wersja API i to, czy jest baza rozkładu (sprawdzane bez wczytywania rozkładu do pamięci)."""
    try:
        catalog.meta()
    except TimetableUnavailableError:
        return HealthResponse(status="ok", version=__version__, timetable_available=False)
    return HealthResponse(status="ok", version=__version__, timetable_available=True)
