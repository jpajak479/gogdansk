from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import __version__
from app.config import BACKEND_DIR, DEFAULT_CORS_ORIGINS, Settings, read_env_file
from app.main import create_app


def make_client(settings: Settings | None = None) -> TestClient:
    return TestClient(create_app(settings))


def test_health_returns_ok_version_and_timetable_state(tmp_path: Path, timetable_db: Path) -> None:
    with_timetable = make_client(Settings(timetable_db_path=timetable_db)).get("/api/v1/health")
    without = make_client(Settings(timetable_db_path=tmp_path / "brak.sqlite")).get("/api/v1/health")

    assert with_timetable.status_code == 200
    assert with_timetable.json() == {"status": "ok", "version": __version__, "timetable_available": True}
    assert without.json() == {"status": "ok", "version": __version__, "timetable_available": False}


def test_stopping_the_server_closes_the_user_database(tmp_path: Path) -> None:
    app = create_app(Settings(database_url=f"sqlite:///{tmp_path / 'u.sqlite'}"))
    with TestClient(app) as client:
        client.get("/api/v1/routes", headers={"X-Client-Id": "11111111-1111-4111-8111-111111111111"})
        assert app.state.db._engine is not None

    assert app.state.db._engine is None  # lifespan wywołał `dispose()`


def test_cors_allows_configured_origin() -> None:
    settings = Settings(cors_origins=("http://example.test",))

    response = make_client(settings).get("/api/v1/health", headers={"Origin": "http://example.test"})

    assert response.headers["access-control-allow-origin"] == "http://example.test"


def test_cors_rejects_unknown_origin() -> None:
    response = make_client().get("/api/v1/health", headers={"Origin": "http://evil.test"})

    assert "access-control-allow-origin" not in response.headers


def test_settings_default_origins(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CORS_ORIGINS", raising=False)

    assert Settings.from_env().cors_origins == DEFAULT_CORS_ORIGINS


def test_settings_origins_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", " http://a.test , http://b.test ,")

    assert Settings.from_env().cors_origins == ("http://a.test", "http://b.test")


def test_default_paths_are_anchored_to_the_backend_directory(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TIMETABLE_DB_PATH", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)

    settings = Settings.from_env()

    assert settings.timetable_db_path.is_absolute()
    assert settings.timetable_db_path == BACKEND_DIR / "data" / "timetable.sqlite"
    assert settings.database_url == f"sqlite:///{BACKEND_DIR / 'data' / 'app.sqlite'}"
    assert (BACKEND_DIR / "pyproject.toml").exists()


def test_paths_can_be_overridden_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TIMETABLE_DB_PATH", "/srv/t.sqlite")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///x.db")

    settings = Settings.from_env()

    assert str(settings.timetable_db_path) == "/srv/t.sqlite"
    assert settings.database_url == "sqlite:///x.db"


# --- plik .env --------------------------------------------------------------------------------------


def test_env_file_supplies_defaults(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("CORS_ORIGINS", "LIVE_DATA", "GEOCODER", "TIMETABLE_DB_PATH"):
        monkeypatch.delenv(name, raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "# komentarz\n\nCORS_ORIGINS=http://a.test\nexport LIVE_DATA=0\nGEOCODER='off'\n"
        'TIMETABLE_DB_PATH="/srv/t.sqlite"\nbez-znaku-rownosci\n',
        encoding="utf-8",
    )

    settings = Settings.from_env(env_file)

    assert settings.cors_origins == ("http://a.test",)
    assert settings.live_enabled is False
    assert settings.geocoder_enabled is False
    assert str(settings.timetable_db_path) == "/srv/t.sqlite"


def test_environment_wins_over_env_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("LIVE_DATA=0\n", encoding="utf-8")
    monkeypatch.setenv("LIVE_DATA", "1")

    assert Settings.from_env(env_file).live_enabled is True


def test_missing_env_file_is_ignored(tmp_path: Path) -> None:
    assert read_env_file(tmp_path / "brak.env") == {}
    assert Settings.from_env(tmp_path / "brak.env").cors_origins  # bez pliku działają same zmienne środowiska


def test_read_env_file_strips_inline_comments_on_unquoted_values(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "GEMINI_THINKING_LEVEL=low   # minimal | low | medium | high\n"
        'QUOTED="a # b"\n'
        "WITH_HASH_NO_SPACE=abc#123\n",
        encoding="utf-8",
    )
    parsed = read_env_file(env_file)
    assert parsed["GEMINI_THINKING_LEVEL"] == "low"
    assert parsed["QUOTED"] == "a # b"
    assert parsed["WITH_HASH_NO_SPACE"] == "abc#123"
