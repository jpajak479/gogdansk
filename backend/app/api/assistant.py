"""Asystent głosowy: wypowiedź (nagranie lub tekst) → propozycje tras albo pytanie doprecyzowujące."""

import base64
import binascii
import logging
from collections.abc import Callable
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request

from app.api.deps import (
    get_assistant_limiter,
    get_catalog,
    get_clock,
    get_geocoder,
    get_llm,
    get_settings,
)
from app.clients.geocoder import Geocoder
from app.clients.llm import LlmClient, LlmUnavailableError
from app.config import Settings
from app.errors import ApiError
from app.schemas.api import AssistantIn, AssistantOut, AssistantProposalOut, AssistantStatusOut
from app.services.assistant import AssistantRequest, run_assistant
from app.services.catalog import TimetableCatalog
from app.services.rate_limit import RateLimiter

router = APIRouter(prefix="/assistant", tags=["assistant"])
logger = logging.getLogger("app")

MAX_AUDIO_BYTES = 1_000_000
UNAVAILABLE_MESSAGE = "Asystent chwilowo nie odpowiada, spróbuj za chwilę"
DISABLED_MESSAGE = (
    "Asystent głosowy wymaga konfiguracji Gemini w pliku backend/.env: klucza GEMINI_API_KEY albo trybu "
    "Vertex AI (GEMINI_AUTH=gcloud lub service_account, GOOGLE_CLOUD_PROJECT); wzór w backend/.env.example. "
    "Po zmianie uruchom API ponownie."
)


@router.get("", response_model=AssistantStatusOut)
def assistant_status(
    llm: Annotated[LlmClient | None, Depends(get_llm)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AssistantStatusOut:
    """Czy asystent działa na tym serwerze (jest klucz) i opcjonalny link do wersji online."""
    return AssistantStatusOut(enabled=llm is not None, demo_url=settings.assistant_demo_url)


def _audio(data: AssistantIn) -> bytes | None:
    if data.audio_base64 is None:
        return None
    try:
        audio = base64.b64decode(data.audio_base64, validate=True)
    except (binascii.Error, ValueError) as error:
        raise ApiError(422, "invalid_audio", "Nagranie nie jest poprawnym base64") from error
    if not audio or len(audio) > MAX_AUDIO_BYTES:
        raise ApiError(422, "invalid_audio", "Nagranie jest puste albo za długie (maks. ok. 30 s)")
    return audio


@router.post("", response_model=AssistantOut)
def ask_assistant(
    data: AssistantIn,
    llm: Annotated[LlmClient | None, Depends(get_llm)],
    catalog: Annotated[TimetableCatalog, Depends(get_catalog)],
    geocoder: Annotated[Geocoder | None, Depends(get_geocoder)],
    clock: Annotated[Callable[[], datetime], Depends(get_clock)],
    limiter: Annotated[RateLimiter, Depends(get_assistant_limiter)],
    request: Request,
    x_client_id: Annotated[str | None, Header()] = None,
) -> AssistantOut:
    """Model rozumie wypowiedź i wybiera miejsca; czasy propozycji liczy planer (`source: scheduled`)."""
    if llm is None:
        raise ApiError(503, "assistant_disabled", DISABLED_MESSAGE)
    audio = _audio(data)
    if audio is None and not data.text:
        raise ApiError(422, "empty_request", "Nagraj wypowiedź albo wpisz tekst")
    key = x_client_id or (request.client.host if request.client else "nieznany")
    wait = limiter.check(key)
    if wait is not None:
        raise ApiError(429, "rate_limited", f"Za dużo zapytań do asystenta. Spróbuj ponownie za {wait} s.")
    assistant_request = AssistantRequest(
        text=data.text or "",
        audio=audio,
        mime_type=data.mime_type,
        here=None if data.here is None else (data.here.lat, data.here.lon),
        previous_heard=data.previous.heard if data.previous else "",
        previous_question=data.previous.question if data.previous else "",
    )
    try:
        reply = run_assistant(llm, assistant_request, catalog, geocoder, clock())
    except LlmUnavailableError as error:
        logger.warning("Asystent niedostępny: %s", error)
        raise ApiError(503, "assistant_unavailable", UNAVAILABLE_MESSAGE) from error
    return AssistantOut(
        kind=reply.kind,
        heard=reply.heard,
        message=reply.message,
        question=reply.question,
        options=list(reply.options),
        proposals=[
            AssistantProposalOut(
                label=p.label,
                reason=p.reason,
                origin=p.origin,
                via=p.via,
                destination=p.destination,
                summary=p.summary,
                depart_in_minutes=p.depart_in_minutes,
            )
            for p in reply.proposals
        ],
    )
