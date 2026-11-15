"""Konfiguracja aplikacji odczytywana ze zmiennych środowiskowych."""

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

# Ścieżki domyślne są liczone od katalogu `backend/`, a nie od katalogu roboczego procesu.
BACKEND_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BACKEND_DIR / "data"
DEFAULT_CORS_ORIGINS = ("http://localhost:5173", "http://127.0.0.1:5173")
DEFAULT_TIMETABLE_DB = DATA_DIR / "timetable.sqlite"
DEFAULT_WALK_DB = DATA_DIR / "walk.sqlite"  # graf pieszy z OSM (`make data-walk`)
DEFAULT_SHAPES_DB = DATA_DIR / "shapes.sqlite"  # przebieg tras po ulicach (`make data-shapes`)
DEFAULT_DATABASE_URL = f"sqlite:///{DATA_DIR / 'app.sqlite'}"
DEFAULT_ENV_FILE = BACKEND_DIR / ".env"
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
_FALSE = {"0", "false", "no", "off"}


def read_env_file(path: Path) -> dict[str, str]:
    """Pary `KLUCZ=wartość` z pliku `.env` (dopuszczalne: komentarze `#`, puste linie, `export`, cudzysłowy).

    Nie zmienia `os.environ`: wartości z pliku są domyślne dla zmiennych, których nie ustawiono w powłoce.
    """
    if not path.is_file():
        return {}
    values: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip().removeprefix("export ").strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        else:
            value = re.split(r"\s+#", value, maxsplit=1)[0].strip()
        if key:
            values[key] = value
    return values


def _count(value: str | None, default: int) -> int:
    """Nieujemna liczba całkowita ze zmiennej środowiska; brak lub błędna wartość to `default`."""
    try:
        return max(0, int(value)) if value is not None and value.strip() else default
    except ValueError:
        return default


def _penalty(value: str | None, default: float) -> float:
    """Mnożnik kary co najmniej 1 ze zmiennej środowiska; brak lub błędna wartość to `default`."""
    try:
        return max(1.0, float(value)) if value is not None and value.strip() else default
    except ValueError:
        return default


def _auth(value: str) -> Literal["api_key", "gcloud", "service_account"]:
    mode = value.strip().lower()
    if mode == "gcloud":
        return "gcloud"
    return "service_account" if mode == "service_account" else "api_key"


@dataclass(frozen=True)
class Settings:
    """Ustawienia niezmienne w trakcie działania procesu."""

    cors_origins: tuple[str, ...] = DEFAULT_CORS_ORIGINS
    database_url: str = DEFAULT_DATABASE_URL  # dane użytkownika: trasy, reguły
    timetable_db_path: Path = DEFAULT_TIMETABLE_DB  # rozkład jazdy zbudowany przez `make data`
    walk_db_path: Path = DEFAULT_WALK_DB  # graf pieszy z OSM zbudowany przez `make data-walk`
    shapes_db_path: Path = DEFAULT_SHAPES_DB
    frontend_dist: Path | None = (
        None  # zbudowany frontend serwowany przez API (wdrożenie w jednym kontenerze)
    )
    # Mnożnik kosztu ścieżek wewnątrz kwartału (ADR 0008); 1 = bez kary, większy = ulice częściej wygrywają.
    walk_inner_penalty: float = 2.0
    # Dane na żywo włącza tylko konfiguracja ze środowiska (`LIVE_DATA`, domyślnie tak); testy mają wyłączone.
    live_enabled: bool = False
    # Geokodowanie (nazwy miejsc i ulic → współrzędne) jest dodatkiem; testy mają je wyłączone.
    geocoder_enabled: bool = False
    # Asystent głosowy (Gemini) działa tylko z kluczem; bez niego `/assistant` zwraca 503.
    gemini_api_key: str = field(default="", repr=False)
    gemini_model: str = DEFAULT_GEMINI_MODEL
    # `ai_studio` (rozliczenie w AI Studio) albo `vertex` (Vertex AI, rozliczenie z konta Google Cloud).
    gemini_backend: Literal["ai_studio", "vertex"] = "ai_studio"
    # `api_key` (klucz z GEMINI_API_KEY) albo `gcloud` (token OAuth z `gcloud auth print-access-token`, tylko
    # Vertex AI; asystent działa wtedy bez klucza, na koncie zalogowanym w gcloud).
    gemini_auth: Literal["api_key", "gcloud", "service_account"] = "api_key"
    # Plik klucza konta usługi (JSON) dla `service_account`; klucz nigdy nie trafia do repozytorium.
    google_application_credentials: str | None = None
    # Limity zapytań do asystenta (każde to kilka płatnych wywołań modelu); 0 = bez limitu.
    assistant_rate_per_minute: int = 6  # na klienta
    assistant_daily_limit: int = 300  # łącznie na serwer
    google_cloud_project: str | None = None  # dla `vertex`; brak = tryb ekspresowy Vertex AI
    vertex_location: str = "global"
    gemini_thinking_level: str = "low"  # minimal | low | medium | high (tylko modele Gemini 3)
    assistant_demo_url: str | None = None  # opcjonalny link do wersji online, pokazywany przy braku klucza

    @classmethod
    def from_env(cls, env_file: Path | None = None) -> "Settings":
        """Ustawienia ze zmiennych środowiska, a dla nieustawionych z pliku `.env` (domyślnie `backend/.env`).

        Zmienne: `CORS_ORIGINS` (lista po przecinku), `DATABASE_URL`, `TIMETABLE_DB_PATH`, `LIVE_DATA`,
        `GEOCODER`, `WALK_DB_PATH`, `SHAPES_DB_PATH`, `FRONTEND_DIST`, `WALK_INNER_PENALTY`,
        `GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_BACKEND`, `GEMINI_AUTH`, `GEMINI_THINKING_LEVEL`,
        `GOOGLE_APPLICATION_CREDENTIALS`, `GOOGLE_CLOUD_PROJECT`, `VERTEX_LOCATION`,
        `ASSISTANT_RATE_PER_MINUTE`, `ASSISTANT_DAILY_LIMIT`, `ASSISTANT_DEMO_URL`.
        """
        env: Mapping[str, str] = {**read_env_file(env_file or DEFAULT_ENV_FILE), **os.environ}
        raw_origins = env.get("CORS_ORIGINS", "")
        origins = tuple(o.strip() for o in raw_origins.split(",") if o.strip())
        return cls(
            cors_origins=origins or DEFAULT_CORS_ORIGINS,
            database_url=env.get("DATABASE_URL", DEFAULT_DATABASE_URL),
            timetable_db_path=Path(env.get("TIMETABLE_DB_PATH", DEFAULT_TIMETABLE_DB)),
            walk_db_path=Path(env.get("WALK_DB_PATH", DEFAULT_WALK_DB)),
            shapes_db_path=Path(env.get("SHAPES_DB_PATH", DEFAULT_SHAPES_DB)),
            frontend_dist=Path(env["FRONTEND_DIST"]) if env.get("FRONTEND_DIST") else None,
            walk_inner_penalty=_penalty(env.get("WALK_INNER_PENALTY"), 2.0),
            live_enabled=env.get("LIVE_DATA", "1").lower() not in _FALSE,
            geocoder_enabled=env.get("GEOCODER", "1").lower() not in _FALSE,
            gemini_api_key=env.get("GEMINI_API_KEY", "").strip(),
            gemini_model=env.get("GEMINI_MODEL", "").strip() or DEFAULT_GEMINI_MODEL,
            assistant_demo_url=env.get("ASSISTANT_DEMO_URL", "").strip() or None,
            gemini_backend="vertex"
            if env.get("GEMINI_BACKEND", "").strip().lower() == "vertex"
            else "ai_studio",
            gemini_auth=_auth(env.get("GEMINI_AUTH", "")),
            google_application_credentials=env.get("GOOGLE_APPLICATION_CREDENTIALS", "").strip() or None,
            assistant_rate_per_minute=_count(env.get("ASSISTANT_RATE_PER_MINUTE"), 6),
            assistant_daily_limit=_count(env.get("ASSISTANT_DAILY_LIMIT"), 300),
            google_cloud_project=env.get("GOOGLE_CLOUD_PROJECT", "").strip() or None,
            vertex_location=env.get("VERTEX_LOCATION", "").strip() or "global",
            gemini_thinking_level=env.get("GEMINI_THINKING_LEVEL", "").strip().lower() or "low",
        )
