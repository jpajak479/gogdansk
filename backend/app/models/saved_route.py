"""Tabele danych użytkownika (SQLite)."""

from datetime import UTC, datetime

from sqlmodel import Field, SQLModel


def _now() -> datetime:
    return datetime.now(UTC)


class SavedRoute(SQLModel, table=True):
    """Zapisana trasa „skąd–dokąd”, przypisana do przeglądarki przez `client_id` (UUID)."""

    __tablename__ = "saved_route"

    id: int | None = Field(default=None, primary_key=True)
    client_id: str = Field(index=True, max_length=36)
    name: str = Field(max_length=80)
    origin_label: str = Field(max_length=100)
    origin_lat: float
    origin_lon: float
    via_label: str | None = Field(default=None, max_length=100)
    via_lat: float | None = Field(default=None)
    via_lon: float | None = Field(default=None)
    destination_label: str = Field(max_length=100)
    destination_lat: float
    destination_lon: float
    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)
