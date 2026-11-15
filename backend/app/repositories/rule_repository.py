"""Dostęp do reguł użytkownika. Zapytania zawsze obejmują `client_id` i trasę."""

from collections.abc import Sequence
from datetime import time

from sqlalchemy import ColumnElement
from sqlmodel import Session, col, delete, func, select

from app.models.route_rule import RouteRule
from app.services.rules import Rule

MAX_RULES_PER_ROUTE = 20


def to_domain(rule: RouteRule) -> Rule:
    def parse(value: str | None) -> time | None:
        return None if value is None else time.fromisoformat(value)

    return Rule(
        kind=rule.kind,
        line=rule.line,
        minutes=rule.minutes,
        from_time=parse(rule.from_time),
        to_time=parse(rule.to_time),
        days=frozenset(int(d) for d in rule.days.split(",") if d),
        note=rule.note,
    )


class RuleRepository:
    def __init__(self, session: Session, client_id: str) -> None:
        self._session = session
        self._client_id = client_id

    def _scope(self, route_id: int) -> tuple[ColumnElement[bool], ColumnElement[bool]]:
        return (col(RouteRule.client_id) == self._client_id, col(RouteRule.route_id) == route_id)

    def list(self, route_id: int) -> Sequence[RouteRule]:
        statement = select(RouteRule).where(*self._scope(route_id)).order_by(col(RouteRule.id))
        return self._session.exec(statement).all()

    def count(self, route_id: int) -> int:
        statement = select(func.count()).select_from(RouteRule).where(*self._scope(route_id))
        return int(self._session.exec(statement).one())

    def get(self, route_id: int, rule_id: int) -> RouteRule | None:
        statement = select(RouteRule).where(*self._scope(route_id), RouteRule.id == rule_id)
        return self._session.exec(statement).first()

    def add(self, rule: RouteRule) -> RouteRule:
        rule.client_id = self._client_id
        return self.save(rule)

    def save(self, rule: RouteRule) -> RouteRule:
        self._session.add(rule)
        self._session.commit()
        self._session.refresh(rule)
        return rule

    def delete(self, rule: RouteRule) -> None:
        self._session.delete(rule)
        self._session.commit()

    def delete_for_route(self, route_id: int) -> None:
        self._session.exec(delete(RouteRule).where(*self._scope(route_id)))
        self._session.commit()
