"""„Moje trasy”: zapisane trasy skąd–dokąd (CRUD) i warianty przejazdu dla zapisanej trasy."""

from collections.abc import Callable
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from app.api.deps import get_catalog, get_clock, get_live, get_route_repository, get_rule_repository
from app.api.journeys import run_plan
from app.clients.ztm_live import ZtmLiveClient
from app.errors import ApiError
from app.models.saved_route import SavedRoute
from app.repositories.route_repository import MAX_ROUTES_PER_CLIENT, RouteRepository
from app.repositories.rule_repository import RuleRepository, to_domain
from app.schemas.api import JourneysOut, PlaceIn, RouteIn, RouteOut
from app.services.catalog import TimetableCatalog

router = APIRouter(prefix="/routes", tags=["routes"])
Repository = Annotated[RouteRepository, Depends(get_route_repository)]


def to_out(route: SavedRoute) -> RouteOut:
    assert route.id is not None
    via = (
        PlaceIn(label=route.via_label, lat=route.via_lat, lon=route.via_lon)
        if route.via_label is not None and route.via_lat is not None and route.via_lon is not None
        else None
    )
    return RouteOut(
        id=route.id,
        name=route.name,
        origin=PlaceIn(label=route.origin_label, lat=route.origin_lat, lon=route.origin_lon),
        via=via,
        destination=PlaceIn(
            label=route.destination_label, lat=route.destination_lat, lon=route.destination_lon
        ),
        created_at=route.created_at,
        updated_at=route.updated_at,
    )


def fields(data: RouteIn) -> dict[str, str | float | None]:
    """Kolumny `SavedRoute` z danych wejściowych (bez `client_id`, który ustawia repozytorium)."""
    return {
        "name": data.name,
        "origin_label": data.origin.label,
        "origin_lat": data.origin.lat,
        "origin_lon": data.origin.lon,
        "via_label": data.via.label if data.via is not None else None,
        "via_lat": data.via.lat if data.via is not None else None,
        "via_lon": data.via.lon if data.via is not None else None,
        "destination_label": data.destination.label,
        "destination_lat": data.destination.lat,
        "destination_lon": data.destination.lon,
    }


def load(repository: RouteRepository, route_id: int) -> SavedRoute:
    route = repository.get(route_id)
    if route is None:
        raise ApiError(404, "route_not_found", "Nie ma takiej trasy")
    return route


@router.get("", response_model=list[RouteOut])
def list_routes(repository: Repository) -> list[RouteOut]:
    return [to_out(route) for route in repository.list()]


@router.post("", response_model=RouteOut, status_code=201)
def create_route(data: RouteIn, repository: Repository) -> RouteOut:
    if repository.count() >= MAX_ROUTES_PER_CLIENT:
        raise ApiError(409, "route_limit", f"Można zapisać najwyżej {MAX_ROUTES_PER_CLIENT} tras")
    return to_out(repository.add(SavedRoute.model_validate({"client_id": "", **fields(data)})))


@router.get("/{route_id}", response_model=RouteOut)
def get_route(route_id: int, repository: Repository) -> RouteOut:
    return to_out(load(repository, route_id))


@router.put("/{route_id}", response_model=RouteOut)
def update_route(route_id: int, data: RouteIn, repository: Repository) -> RouteOut:
    route = load(repository, route_id)
    route.sqlmodel_update(fields(data))
    return to_out(repository.save(route))


@router.delete("/{route_id}", status_code=204)
def delete_route(
    route_id: int,
    repository: Repository,
    rules: Annotated[RuleRepository, Depends(get_rule_repository)],
) -> Response:
    route = load(repository, route_id)
    rules.delete_for_route(route_id)
    repository.delete(route)
    return Response(status_code=204)


@router.get("/{route_id}/journeys", response_model=JourneysOut)
def route_journeys(
    route_id: int,
    repository: Repository,
    rules: Annotated[RuleRepository, Depends(get_rule_repository)],
    catalog: Annotated[TimetableCatalog, Depends(get_catalog)],
    clock: Annotated[Callable[[], datetime], Depends(get_clock)],
    live: Annotated[ZtmLiveClient | None, Depends(get_live)],
    depart_at: datetime | None = None,
    window: Annotated[int, Query(ge=10, le=120, description="Okno w minutach")] = 45,
) -> JourneysOut:
    """Warianty przejazdu dla zapisanej trasy."""
    route = load(repository, route_id)
    via = (route.via_lat, route.via_lon) if route.via_lat is not None and route.via_lon is not None else None
    return run_plan(
        catalog,
        (route.origin_lat, route.origin_lon),
        (route.destination_lat, route.destination_lon),
        depart_at,
        window,
        clock(),
        live,
        [to_domain(rule) for rule in rules.list(route_id)],
        via=via,
    )
