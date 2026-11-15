"""Informacje o aplikacji i o zakresie ważności rozkładu."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app import __version__
from app.api.deps import get_catalog
from app.schemas.api import MetaOut
from app.services.catalog import TimetableCatalog, TimetableUnavailableError

router = APIRouter(tags=["system"])


@router.get("/meta", response_model=MetaOut)
def meta(catalog: Annotated[TimetableCatalog, Depends(get_catalog)]) -> MetaOut:
    try:
        info = catalog.meta()
    except TimetableUnavailableError:
        return MetaOut(version=__version__, timetable_available=False)
    return MetaOut(
        version=__version__,
        timetable_available=True,
        first_date=info.first_date,
        last_date=info.last_date,
        stops=info.stops,
        routes=info.routes,
    )
