"""Dostęp do zapisanych tras. Każde zapytanie jest ograniczone do jednego `client_id`."""

from collections.abc import Sequence
from datetime import UTC, datetime

from sqlmodel import Session, col, func, select

from app.models.saved_route import SavedRoute

MAX_ROUTES_PER_CLIENT = 50


class RouteRepository:
    def __init__(self, session: Session, client_id: str) -> None:
        self._session = session
        self._client_id = client_id

    def list(self) -> Sequence[SavedRoute]:
        statement = select(SavedRoute).where(SavedRoute.client_id == self._client_id)
        return self._session.exec(statement.order_by(col(SavedRoute.created_at), col(SavedRoute.id))).all()

    def count(self) -> int:
        statement = (
            select(func.count()).select_from(SavedRoute).where(SavedRoute.client_id == self._client_id)
        )
        return int(self._session.exec(statement).one())

    def get(self, route_id: int) -> SavedRoute | None:
        statement = select(SavedRoute).where(
            SavedRoute.id == route_id, SavedRoute.client_id == self._client_id
        )
        return self._session.exec(statement).first()

    def add(self, route: SavedRoute) -> SavedRoute:
        route.client_id = self._client_id
        self._session.add(route)
        self._session.commit()
        self._session.refresh(route)
        return route

    def save(self, route: SavedRoute) -> SavedRoute:
        route.updated_at = datetime.now(UTC)
        self._session.add(route)
        self._session.commit()
        self._session.refresh(route)
        return route

    def delete(self, route: SavedRoute) -> None:
        self._session.delete(route)
        self._session.commit()
