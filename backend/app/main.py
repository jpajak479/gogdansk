"""Punkt wejścia API: fabryka aplikacji FastAPI z konfiguracją CORS, błędami i routerami."""

import threading
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.api import assistant, health, journeys, meta, places, routes, rules, stops, vehicles
from app.clients.gemini import AI_STUDIO_BASE, GeminiClient, gcloud_token_provider, vertex_base_url
from app.clients.geocoder import Geocoder
from app.clients.llm import LlmClient
from app.clients.service_account import service_account_token_provider
from app.clients.ztm_live import ZtmLiveClient
from app.config import Settings
from app.database import Database
from app.errors import UnexpectedErrorMiddleware, register_error_handlers
from app.services.catalog import TimetableCatalog
from app.services.rate_limit import RateLimiter

API_PREFIX = "/api/v1"


def _gemini(settings: Settings) -> GeminiClient | None:
    """Klient Gemini z konfiguracji: bez klucza asystent jest wyłączony."""
    if settings.gemini_auth in ("gcloud", "service_account"):
        if not settings.google_cloud_project:
            return None  # Vertex AI z tokenem wymaga projektu
        if settings.gemini_auth == "service_account":
            if not settings.google_application_credentials:
                return None  # bez pliku klucza nie ma czym się zalogować
            provider = service_account_token_provider(settings.google_application_credentials)
        else:
            provider = gcloud_token_provider()
        base = vertex_base_url(settings.google_cloud_project, settings.vertex_location)
        return GeminiClient(
            "",
            settings.gemini_model,
            base_url=base,
            token_provider=provider,
            thinking_level=settings.gemini_thinking_level,
        )
    if not settings.gemini_api_key:
        return None
    base = (
        vertex_base_url(settings.google_cloud_project, settings.vertex_location)
        if settings.gemini_backend == "vertex"
        else AI_STUDIO_BASE
    )
    return GeminiClient(
        settings.gemini_api_key,
        settings.gemini_model,
        base_url=base,
        thinking_level=settings.gemini_thinking_level,
    )


def create_app(
    settings: Settings | None = None,
    clock: Callable[[], datetime] | None = None,
    live_client: ZtmLiveClient | None = None,
    geocoder: Geocoder | None = None,
    llm_client: LlmClient | None = None,
) -> FastAPI:
    """Tworzy aplikację; `settings` pozwala testom podstawić własną konfigurację."""
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if app.state.catalog.has_street_walker():
            today = app.state.clock().astimezone(ZoneInfo("Europe/Warsaw")).strftime("%Y%m%d")
            warm = threading.Thread(target=app.state.catalog.warm_up, args=(today,), daemon=True)
            app.state.warm_up_thread = warm
            warm.start()
        yield
        thread = getattr(app.state, "warm_up_thread", None)
        if thread is not None:
            thread.join(timeout=10)  # rozgrzewka nie zostaje w tle po zamknięciu aplikacji
        app.state.catalog.close()
        app.state.db.dispose()  # zamyka połączenia z bazą użytkownika przy zatrzymaniu serwera

    app = FastAPI(title="GoGdańsk API", version=__version__, lifespan=lifespan)
    app.state.settings = settings
    app.state.clock = clock or (lambda: datetime.now(UTC))
    app.state.db = Database(settings.database_url)
    app.state.catalog = TimetableCatalog(
        settings.timetable_db_path,
        settings.shapes_db_path,
        settings.walk_db_path,
        settings.walk_inner_penalty,
    )
    app.state.live = live_client or (ZtmLiveClient() if settings.live_enabled else None)
    app.state.geocoder = geocoder or (Geocoder() if settings.geocoder_enabled else None)
    app.state.llm = llm_client or _gemini(settings)
    app.state.assistant_limiter = RateLimiter(
        settings.assistant_rate_per_minute, settings.assistant_daily_limit
    )
    # Middleware dodany później jest zewnętrzny, więc CORS obejmuje też odpowiedzi 500.
    app.add_middleware(UnexpectedErrorMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Content-Type", "X-Client-Id"],
    )
    register_error_handlers(app)
    for module in (health, meta, stops, places, routes, rules, journeys, vehicles, assistant):
        app.include_router(module.router, prefix=API_PREFIX)
    if settings.frontend_dist is not None and settings.frontend_dist.is_dir():
        # Montowane na końcu, żeby ścieżki API miały pierwszeństwo przed plikami statycznymi.
        app.mount("/", StaticFiles(directory=settings.frontend_dist, html=True), name="frontend")
    return app


app = create_app()
