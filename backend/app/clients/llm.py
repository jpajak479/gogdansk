"""Neutralny interfejs modelu językowego dla asystenta głosowego (implementacja: `app/clients/gemini.py`).

Asystent zna tylko te typy, więc dostawcę można wymienić bez zmian w logice, a testy podstawiają
fałszywy model, który zwraca zaplanowane wywołania narzędzi (bez sieci i bez klucza).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol


class LlmUnavailableError(Exception):
    """Model nie odpowiada, odrzucił zapytanie albo zwrócił nieoczekiwaną odpowiedź."""


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]  # JSON Schema (podzbiór rozumiany przez wywoływanie funkcji)


@dataclass(frozen=True)
class ToolCall:
    name: str
    args: dict[str, Any]


@dataclass(frozen=True)
class UserTurn:
    text: str
    audio: bytes | None = None
    mime_type: str = "audio/wav"


@dataclass(frozen=True)
class ModelTurn:
    text: str = ""
    calls: tuple[ToolCall, ...] = ()
    # Oryginalna treść odpowiedzi dostawcy, odsyłana bez zmian w historii (Gemini wymaga np. podpisów myśli).
    raw: Any = None


@dataclass(frozen=True)
class ToolResults:
    results: tuple[tuple[str, dict[str, Any]], ...]  # (nazwa narzędzia, wynik)


Message = UserTurn | ModelTurn | ToolResults


class LlmClient(Protocol):
    def generate(self, system: str, history: Sequence[Message], tools: Sequence[ToolSpec]) -> ModelTurn:
        """Kolejna odpowiedź modelu; zgłasza `LlmUnavailableError`, gdy usługa zawiedzie."""
        ...
