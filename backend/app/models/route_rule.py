"""Reguły użytkownika przypisane do zapisanej trasy."""

from datetime import UTC, datetime

from sqlmodel import Field, SQLModel


def _now() -> datetime:
    return datetime.now(UTC)


class RouteRule(SQLModel, table=True):
    __tablename__ = "route_rule"

    id: int | None = Field(default=None, primary_key=True)
    route_id: int = Field(index=True, foreign_key="saved_route.id")
    client_id: str = Field(index=True, max_length=36)  # drugi bezpiecznik izolacji (poza trasą)
    kind: str = Field(max_length=10)  # penalty | avoid | prefer
    line: str = Field(max_length=6)
    minutes: int = 0
    from_time: str | None = Field(default=None, max_length=5)  # GG:MM
    to_time: str | None = Field(default=None, max_length=5)
    days: str = Field(default="", max_length=13)  # np. "1,2,3,4,5" (1 = poniedziałek); puste = codziennie
    note: str = Field(default="", max_length=120)
    created_at: datetime = Field(default_factory=_now)
