"""Token OAuth z klucza konta usługi Google (plik JSON), bez nowych zależności.

Serwer (np. VPS) nie ma `gcloud` ani zalogowanego użytkownika, więc loguje się kontem usługi: podpisujemy
asercję JWT (RS256) kluczem prywatnym z pliku i wymieniamy ją na token dostępu (`urn:ietf:params:oauth:
grant-type:jwt-bearer`). RSA nie ma w bibliotece standardowej, dlatego podpis robi `openssl` (jest na każdym
serwerze). Klucz prywatny trafia na chwilę do pliku tymczasowego z dostępem tylko dla procesu i jest usuwany.
"""

import base64
import json
import os
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.clients.llm import LlmUnavailableError

SCOPE = "https://www.googleapis.com/auth/cloud-platform"
GRANT_TYPE = "urn:ietf:params:oauth:grant-type:jwt-bearer"
ASSERTION_TTL_S = 3600
REFRESH_MARGIN_S = 300  # odnawiamy token 5 minut przed końcem ważności
TIMEOUT_S = 20

Sign = Callable[[str, bytes], bytes]
PostForm = Callable[[str, dict[str, str]], dict[str, Any]]


def load_key(path: str | Path) -> dict[str, str]:
    """Dane klucza konta usługi z pliku JSON; błędny plik to `LlmUnavailableError` (bez treści pliku)."""
    try:
        info = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise LlmUnavailableError(
            f"Nie można odczytać klucza konta usługi: {type(error).__name__}"
        ) from error
    needed = ("client_email", "private_key", "token_uri")
    if not isinstance(info, dict) or any(not isinstance(info.get(name), str) for name in needed):
        raise LlmUnavailableError("Plik klucza konta usługi nie ma pól client_email, private_key i token_uri")
    return {name: info[name] for name in needed}


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def sign_rs256(private_key_pem: str, message: bytes) -> bytes:
    """Podpis RSA-SHA256 przez `openssl dgst`; klucz tylko w krótkotrwałym pliku (uprawnienia 0600)."""
    descriptor, key_path = tempfile.mkstemp(prefix="sa-", suffix=".pem")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(private_key_pem)
        done = subprocess.run(
            ["openssl", "dgst", "-sha256", "-sign", key_path],
            input=message,
            capture_output=True,
            timeout=TIMEOUT_S,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise LlmUnavailableError(f"Nie można podpisać asercji (openssl): {type(error).__name__}") from error
    finally:
        Path(key_path).unlink(missing_ok=True)
    if done.returncode != 0 or not done.stdout:
        raise LlmUnavailableError("openssl nie podpisał asercji (zły klucz prywatny?)")
    return done.stdout


def build_assertion(info: dict[str, str], now: float, sign: Sign = sign_rs256) -> str:
    """Podpisana asercja JWT dla `token_uri` konta usługi."""
    header = _b64url(json.dumps({"alg": "RS256", "typ": "JWT"}).encode())
    claims = _b64url(
        json.dumps(
            {
                "iss": info["client_email"],
                "scope": SCOPE,
                "aud": info["token_uri"],
                "iat": int(now),
                "exp": int(now) + ASSERTION_TTL_S,
            }
        ).encode()
    )
    signing_input = f"{header}.{claims}"
    return f"{signing_input}.{_b64url(sign(info['private_key'], signing_input.encode('ascii')))}"


def _post_form(url: str, form: dict[str, str]) -> dict[str, Any]:
    request = urllib.request.Request(
        url,
        data=urllib.parse.urlencode(form).encode("ascii"),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
            data = json.load(response)
    except urllib.error.HTTPError as error:
        raise LlmUnavailableError(f"Logowanie kontem usługi nie powiodło się (HTTP {error.code})") from error
    except (OSError, ValueError) as error:
        raise LlmUnavailableError(f"Logowanie kontem usługi nie powiodło się: {error}") from error
    if not isinstance(data, dict):
        raise LlmUnavailableError("Nieoczekiwana odpowiedź serwera tokenów")
    return data


def service_account_token_provider(
    path: str | Path,
    sign: Sign = sign_rs256,
    post_form: PostForm = _post_form,
    clock: Callable[[], float] = time.time,
) -> Callable[[], str]:
    """Token dostępu konta usługi, pamiętany do 5 minut przed wygaśnięciem (odnawiany sam, bez `gcloud`)."""
    cached: list[tuple[float, str]] = []  # (czas wygaśnięcia, token)

    def provide() -> str:
        now = clock()
        if cached and now < cached[0][0] - REFRESH_MARGIN_S:
            return cached[0][1]
        info = load_key(path)
        reply = post_form(
            info["token_uri"],
            {"grant_type": GRANT_TYPE, "assertion": build_assertion(info, now, sign)},
        )
        token = reply.get("access_token")
        lifetime = reply.get("expires_in")
        if not isinstance(token, str) or not token:
            raise LlmUnavailableError("Serwer tokenów nie zwrócił access_token")
        cached[:] = [(now + (lifetime if isinstance(lifetime, int) else ASSERTION_TTL_S), token)]
        return token

    return provide
