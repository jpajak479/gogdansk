"""Połączenie z bazą danych użytkownika (SQLite), tworzone leniwie przy pierwszym użyciu."""

import threading
from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import Engine, inspect, text
from sqlmodel import Session, SQLModel, create_engine

import app.models.route_rule
import app.models.saved_route  # noqa: F401

_VIA_COLUMNS = (
    ("via_label", "VARCHAR(100)"),
    ("via_lat", "FLOAT"),
    ("via_lon", "FLOAT"),
)


def _ensure_via_columns(engine: Engine) -> None:
    existing = {col["name"] for col in inspect(engine).get_columns("saved_route")}
    missing = [col for col in _VIA_COLUMNS if col[0] not in existing]
    if not missing:
        return
    with engine.begin() as conn:
        for name, col_type in missing:
            conn.execute(text(f"ALTER TABLE saved_route ADD COLUMN {name} {col_type}"))


class Database:
    def __init__(self, url: str) -> None:
        self._url = url
        self._engine: Engine | None = None
        self._lock = threading.Lock()

    @property
    def engine(self) -> Engine:
        with self._lock:
            if self._engine is None:
                if self._url.startswith("sqlite:///") and not self._url.endswith(":memory:"):
                    Path(self._url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
                self._engine = create_engine(self._url, connect_args={"check_same_thread": False})
                SQLModel.metadata.create_all(self._engine)
                _ensure_via_columns(self._engine)
            return self._engine

    def dispose(self) -> None:
        """Zamyka połączenia (używane w testach i przy zatrzymaniu aplikacji)."""
        with self._lock:
            if self._engine is not None:
                self._engine.dispose()
                self._engine = None

    def session(self) -> Iterator[Session]:
        with Session(self.engine) as session:
            yield session
