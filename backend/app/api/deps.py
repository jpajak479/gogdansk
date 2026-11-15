"""Zależności wstrzykiwane do endpointów."""

import uuid
from collections.abc import Callable, Iterator
from datetime import datetime
from typing import Annotated

from fastapi import Depends, Header, Request
from sqlmodel import Session

from app.clients.geocoder import Geocoder
from app.clients.llm import LlmClient
from app.clients.ztm_live import ZtmLiveClient
from app.config import Settings
from app.database import Database
from app.errors import ApiError
from app.repositories.route_repository import RouteRepository
from app.repositories.rule_repository import RuleRepository
from app.services.catalog import TimetableCatalog
from app.services.rate_limit import RateLimiter


def get_database(request: Request) -> Database:
    db: Database = request.app.state.db
    return db


def get_catalog(request: Request) -> TimetableCatalog:
    catalog: TimetableCatalog = request.app.state.catalog
    return catalog


def get_live(request: Request) -> ZtmLiveClient | None:
    live: ZtmLiveClient | None = request.app.state.live
    return live


def get_geocoder(request: Request) -> Geocoder | None:
    geocoder: Geocoder | None = request.app.state.geocoder
    return geocoder


def get_llm(request: Request) -> LlmClient | None:
    llm: LlmClient | None = request.app.state.llm
    return llm


def get_assistant_limiter(request: Request) -> RateLimiter:
    limiter: RateLimiter = request.app.state.assistant_limiter
    return limiter


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_clock(request: Request) -> Callable[[], datetime]:
    """Zegar aplikacji (w testach podmieniany na stały)."""
    clock: Callable[[], datetime] = request.app.state.clock
    return clock


def get_session(db: Annotated[Database, Depends(get_database)]) -> Iterator[Session]:
    yield from db.session()


def get_client_id(x_client_id: Annotated[str | None, Header()] = None) -> str:
    """Identyfikator przeglądarki (UUID) z nagłówka `X-Client-Id`; rozdziela trasy różnych użytkowników."""
    if not x_client_id:
        raise ApiError(400, "missing_client_id", "Brak nagłówka X-Client-Id")
    try:
        return str(uuid.UUID(x_client_id))
    except ValueError as error:
        raise ApiError(400, "invalid_client_id", "X-Client-Id musi być poprawnym UUID") from error


def get_route_repository(
    session: Annotated[Session, Depends(get_session)],
    client_id: Annotated[str, Depends(get_client_id)],
) -> RouteRepository:
    return RouteRepository(session, client_id)


def get_rule_repository(
    session: Annotated[Session, Depends(get_session)],
    client_id: Annotated[str, Depends(get_client_id)],
) -> RuleRepository:
    return RuleRepository(session, client_id)
