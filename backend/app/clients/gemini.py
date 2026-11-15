"""Klient Google Gemini (REST `generateContent`) z wywoływaniem funkcji i nagraniem głosu na wejściu.

Klucz idzie w nagłówku `x-goog-api-key`, a nie w adresie, żeby nie trafiał do logów serwerów pośrednich.
Vertex AI nie przyjmuje zwykłych kluczy API (tylko tokeny OAuth), więc w tym trybie token bierzemy z `gcloud`.
Do usługi wysyłamy tylko to, co dostaje asystent: nagranie lub tekst użytkownika, wyniki naszych narzędzi
i instrukcję systemową. Bez nowych zależności: wystarcza `urllib`.
"""

import base64
import json
import subprocess
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from typing import Any

from app.clients.llm import (
    LlmUnavailableError,
    Message,
    ModelTurn,
    ToolCall,
    ToolResults,
    ToolSpec,
    UserTurn,
)

AI_STUDIO_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
TIMEOUT_S = 25
TEMPERATURE = 0.2
TOKEN_TTL_S = 45 * 60  # token OAuth z gcloud jest ważny godzinę
GCLOUD_TIMEOUT_S = 20

Post = Callable[[str, dict[str, str], bytes], dict[str, Any]]
RunGcloud = Callable[[], str]


def vertex_base_url(project: str | None, location: str = "global") -> str:
    """Adres modeli Gemini w Vertex AI (rozliczanie z konta Google Cloud, np. kredytów wersji próbnej).

    Wymaga tokenu OAuth (konto z rolą użytkownika Vertex AI), a nie zwykłego klucza API.
    Bez projektu zwracamy adres trybu ekspresowego, który przyjmuje tylko klucze z rejestracji w tym trybie.
    """
    host = "aiplatform.googleapis.com" if location == "global" else f"{location}-aiplatform.googleapis.com"
    if not project:
        return f"https://{host}/v1/publishers/google/models"
    return f"https://{host}/v1/projects/{project}/locations/{location}/publishers/google/models"


def _run_gcloud() -> str:
    try:
        done = subprocess.run(
            ["gcloud", "auth", "print-access-token"],
            capture_output=True,
            text=True,
            timeout=GCLOUD_TIMEOUT_S,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise LlmUnavailableError(f"Nie można uruchomić gcloud: {error}") from error
    token = done.stdout.strip()
    if done.returncode != 0 or not token:
        raise LlmUnavailableError("gcloud nie zwrócił tokenu (zaloguj się: gcloud auth login)")
    return token


def gcloud_token_provider(
    run: RunGcloud = _run_gcloud, clock: Callable[[], float] = time.monotonic
) -> Callable[[], str]:
    """Token OAuth z `gcloud auth print-access-token`, pamiętany przez 45 minut."""
    cached: list[tuple[float, str]] = []

    def provide() -> str:
        if cached and clock() - cached[0][0] < TOKEN_TTL_S:
            return cached[0][1]
        token = run()
        cached[:] = [(clock(), token)]
        return token

    return provide


def _http_post(url: str, headers: dict[str, str], body: bytes) -> dict[str, Any]:
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
            data = json.load(response)
    except urllib.error.HTTPError as error:
        raise LlmUnavailableError(f"Gemini HTTP {error.code}: {_error_message(error)}") from error
    except (OSError, ValueError) as error:
        raise LlmUnavailableError(str(error)) from error
    if not isinstance(data, dict):
        raise LlmUnavailableError("Nieoczekiwana odpowiedź Gemini")
    return data


def _error_message(error: urllib.error.HTTPError) -> str:
    """Komunikat z treści błędu Gemini (np. zły klucz, nieznany model); bez treści zapytania."""
    try:
        payload = json.loads(error.read() or b"{}")
    except ValueError:
        return ""
    message = payload.get("error", {}).get("message") if isinstance(payload, dict) else None
    return message[:200] if isinstance(message, str) else ""


def to_contents(history: Sequence[Message]) -> list[dict[str, Any]]:
    """Historia rozmowy w formacie `contents` Gemini."""
    contents: list[dict[str, Any]] = []
    for message in history:
        if isinstance(message, UserTurn):
            parts: list[dict[str, Any]] = []
            if message.audio is not None:
                encoded = base64.b64encode(message.audio).decode("ascii")
                parts.append({"inlineData": {"mimeType": message.mime_type, "data": encoded}})
            if message.text:
                parts.append({"text": message.text})
            contents.append({"role": "user", "parts": parts})
        elif isinstance(message, ModelTurn):
            if isinstance(message.raw, dict):
                contents.append(message.raw)
                continue
            model_parts: list[dict[str, Any]] = [{"text": message.text}] if message.text else []
            model_parts += [{"functionCall": {"name": c.name, "args": c.args}} for c in message.calls]
            contents.append({"role": "model", "parts": model_parts})
        else:
            assert isinstance(message, ToolResults)
            contents.append(
                {
                    "role": "user",
                    "parts": [
                        {"functionResponse": {"name": name, "response": result}}
                        for name, result in message.results
                    ],
                }
            )
    return contents


def parse_turn(payload: dict[str, Any]) -> ModelTurn:
    """Tekst i wywołania funkcji z odpowiedzi; pusta odpowiedź (np. blokada treści) to błąd usługi."""
    candidates = payload.get("candidates")
    if not isinstance(candidates, list) or not candidates or not isinstance(candidates[0], dict):
        raise LlmUnavailableError("Gemini nie zwrócił odpowiedzi")
    content = candidates[0].get("content")
    parts = content.get("parts") if isinstance(content, dict) else None
    if not isinstance(parts, list):
        parts = []
    texts: list[str] = []
    calls: list[ToolCall] = []
    for part in parts:
        if not isinstance(part, dict):
            continue
        if isinstance(part.get("text"), str) and not part.get("thought"):
            texts.append(part["text"])
        call = part.get("functionCall")
        if isinstance(call, dict) and isinstance(call.get("name"), str):
            args = call.get("args")
            calls.append(ToolCall(call["name"], args if isinstance(args, dict) else {}))
    return ModelTurn(" ".join(texts).strip(), tuple(calls), raw={"role": "model", "parts": parts})


class GeminiClient:
    def __init__(
        self,
        api_key: str,
        model: str,
        post: Post = _http_post,
        base_url: str = AI_STUDIO_BASE,
        token_provider: Callable[[], str] | None = None,
        thinking_level: str | None = "low",
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._post = post
        self._base_url = base_url.rstrip("/")
        self._token_provider = token_provider
        self._thinking_level = thinking_level

    @property
    def model(self) -> str:
        return self._model

    def generate(self, system: str, history: Sequence[Message], tools: Sequence[ToolSpec]) -> ModelTurn:
        body: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": to_contents(history),
            "generationConfig": {"temperature": TEMPERATURE},
        }
        if self._thinking_level and "gemini-3" in self._model:
            # Tylko Gemini 3 (starsze modele mają inny parametr): poziom „myślenia” skraca odpowiedź ok. 2,5×.
            body["generationConfig"]["thinkingConfig"] = {"thinkingLevel": self._thinking_level}
        if tools:
            body["tools"] = [
                {
                    "functionDeclarations": [
                        {"name": t.name, "description": t.description, "parameters": t.parameters}
                        for t in tools
                    ]
                }
            ]
            # Odpowiedź końcowa to też narzędzie (propozycje albo pytanie), więc wymagamy wywołania funkcji.
            body["toolConfig"] = {"functionCallingConfig": {"mode": "ANY"}}
        headers = {"Content-Type": "application/json"}
        if self._token_provider is not None:
            headers["Authorization"] = f"Bearer {self._token_provider()}"
        else:
            headers["x-goog-api-key"] = self._api_key
        url = f"{self._base_url}/{self._model}:generateContent"
        payload = self._post(url, headers, json.dumps(body, ensure_ascii=False).encode("utf-8"))
        return parse_turn(payload)
