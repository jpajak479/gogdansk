"""Logowanie kluczem konta usługi: asercja JWT, podpis RSA przez openssl i odnawianie tokenu (bez sieci)."""

import base64
import io
import json
import shutil
import subprocess
import urllib.error
from pathlib import Path
from typing import Any

import pytest

from app.clients.llm import LlmUnavailableError
from app.clients.service_account import (
    GRANT_TYPE,
    _post_form,
    build_assertion,
    load_key,
    service_account_token_provider,
    sign_rs256,
)
from app.config import Settings
from app.main import create_app

INFO = {
    "client_email": "asystent@projekt.iam.gserviceaccount.com",
    "private_key": "NIE-PRAWDZIWY-KLUCZ",
    "token_uri": "https://oauth2.example/token",
}
needs_openssl = pytest.mark.skipif(shutil.which("openssl") is None, reason="brak openssl")


def write_key(path: Path, **changes: object) -> Path:
    path.write_text(json.dumps({**INFO, "type": "service_account", **changes}), encoding="utf-8")
    return path


def decode(part: str) -> dict[str, Any]:
    return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))


def fake_sign(private_key: str, message: bytes) -> bytes:
    assert private_key == INFO["private_key"]
    return b"PODPIS"


def test_assertion_has_the_claims_google_expects() -> None:
    assertion = build_assertion(INFO, now=1_000.9, sign=fake_sign)

    header, claims, signature = assertion.split(".")
    assert decode(header) == {"alg": "RS256", "typ": "JWT"}
    assert decode(claims) == {
        "iss": INFO["client_email"],
        "scope": "https://www.googleapis.com/auth/cloud-platform",
        "aud": INFO["token_uri"],
        "iat": 1000,
        "exp": 4600,
    }
    assert base64.urlsafe_b64decode(signature + "==") == b"PODPIS"


@needs_openssl
def test_signature_made_by_openssl_verifies_with_the_public_key(tmp_path: Path) -> None:
    private, public, sig, message = (tmp_path / n for n in ("k.pem", "p.pem", "s.bin", "m.txt"))
    subprocess.run(["openssl", "genrsa", "-out", str(private), "2048"], check=True, capture_output=True)
    subprocess.run(
        ["openssl", "rsa", "-in", str(private), "-pubout", "-out", str(public)],
        check=True,
        capture_output=True,
    )

    signature = sign_rs256(private.read_text(encoding="utf-8"), b"naglowek.tresc")
    sig.write_bytes(signature)
    message.write_bytes(b"naglowek.tresc")
    ok = subprocess.run(
        ["openssl", "dgst", "-sha256", "-verify", str(public), "-signature", str(sig), str(message)],
        capture_output=True,
        text=True,
        check=False,
    )
    message.write_bytes(b"zmieniona.tresc")
    broken = subprocess.run(
        ["openssl", "dgst", "-sha256", "-verify", str(public), "-signature", str(sig), str(message)],
        capture_output=True,
        text=True,
        check=False,
    )

    assert "Verified OK" in ok.stdout
    assert broken.returncode != 0


@needs_openssl
def test_signing_with_a_broken_key_is_reported_without_leaking_it() -> None:
    with pytest.raises(LlmUnavailableError, match="zły klucz prywatny") as error:
        sign_rs256("-----BEGIN PRIVATE KEY-----\nSEKRET\n-----END PRIVATE KEY-----", b"x")
    assert "SEKRET" not in str(error.value)


def test_signing_reports_a_missing_openssl(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(*_: object, **__: object) -> None:
        raise FileNotFoundError("openssl")

    monkeypatch.setattr("subprocess.run", missing)
    with pytest.raises(LlmUnavailableError, match="openssl"):
        sign_rs256("klucz", b"x")


def test_key_file_is_validated(tmp_path: Path) -> None:
    assert load_key(write_key(tmp_path / "ok.json")) == INFO
    with pytest.raises(LlmUnavailableError, match="Nie można odczytać"):
        load_key(tmp_path / "brak.json")
    (tmp_path / "zly.json").write_text("{nie json", encoding="utf-8")
    with pytest.raises(LlmUnavailableError, match="JSONDecodeError"):
        load_key(tmp_path / "zly.json")
    with pytest.raises(LlmUnavailableError, match="private_key"):
        load_key(write_key(tmp_path / "niepelny.json", private_key=None))
    (tmp_path / "lista.json").write_text("[1]", encoding="utf-8")
    with pytest.raises(LlmUnavailableError, match="client_email"):
        load_key(tmp_path / "lista.json")


def test_token_is_fetched_cached_and_renewed_before_it_expires(tmp_path: Path) -> None:
    key_file = write_key(tmp_path / "klucz.json")
    now = [1_000.0]
    posts: list[tuple[str, dict[str, str]]] = []

    def post(url: str, form: dict[str, str]) -> dict[str, Any]:
        posts.append((url, form))
        return {"access_token": f"token-{len(posts)}", "expires_in": 3600}

    provider = service_account_token_provider(key_file, sign=fake_sign, post_form=post, clock=lambda: now[0])

    assert (provider(), provider()) == ("token-1", "token-1")  # drugi raz z pamięci
    now[0] = 1_000.0 + 3600 - 301  # jeszcze przed marginesem odnowienia
    assert provider() == "token-1"
    now[0] = 1_000.0 + 3600 - 299  # za pięć minut wygasa: odnawiamy
    assert provider() == "token-2"
    url, form = posts[0]
    assert url == INFO["token_uri"]
    assert form["grant_type"] == GRANT_TYPE
    assert form["assertion"].count(".") == 2


def test_token_reply_without_access_token_is_an_error(tmp_path: Path) -> None:
    key_file = write_key(tmp_path / "klucz.json")
    provider = service_account_token_provider(key_file, sign=fake_sign, post_form=lambda *_: {"blad": 1})

    with pytest.raises(LlmUnavailableError, match="access_token"):
        provider()


def test_token_endpoint_errors_are_reported_without_request_details(monkeypatch: pytest.MonkeyPatch) -> None:
    def http_error(*_: object, **__: object) -> None:
        raise urllib.error.HTTPError("https://x", 400, "Bad", {}, io.BytesIO(b"{}"))  # type: ignore[arg-type]

    monkeypatch.setattr("urllib.request.urlopen", http_error)
    with pytest.raises(LlmUnavailableError, match="HTTP 400"):
        _post_form("https://x", {"assertion": "SEKRET"})

    def offline(*_: object, **__: object) -> None:
        raise OSError("brak sieci")

    monkeypatch.setattr("urllib.request.urlopen", offline)
    with pytest.raises(LlmUnavailableError, match="brak sieci"):
        _post_form("https://x", {})


def test_token_endpoint_success_and_non_object_reply(monkeypatch: pytest.MonkeyPatch) -> None:
    class Reply(io.BytesIO):
        def __enter__(self) -> "Reply":
            return self

        def __exit__(self, *_: object) -> None:
            return None

    sent: list[Any] = []

    def ok(request: Any, **_: object) -> Reply:
        sent.append(request)
        return Reply(b'{"access_token": "t", "expires_in": 3599}')

    monkeypatch.setattr("urllib.request.urlopen", ok)
    assert _post_form("https://x", {"a": "b c"})["access_token"] == "t"
    assert sent[0].data == b"a=b+c"

    monkeypatch.setattr("urllib.request.urlopen", lambda *_, **__: Reply(b"[1]"))
    with pytest.raises(LlmUnavailableError, match="Nieoczekiwana"):
        _post_form("https://x", {})


def test_settings_enable_the_assistant_with_a_service_account_key(tmp_path: Path) -> None:
    key_file = write_key(tmp_path / "klucz.json")
    env = tmp_path / ".env"
    env.write_text(
        "GEMINI_BACKEND=vertex\nGEMINI_AUTH=service_account\nGOOGLE_CLOUD_PROJECT=moj-projekt\n"
        f"GOOGLE_APPLICATION_CREDENTIALS={key_file}\n",
        encoding="utf-8",
    )

    settings = Settings.from_env(env)

    assert settings.gemini_auth == "service_account"
    assert settings.google_application_credentials == str(key_file)
    assert create_app(settings).state.llm is not None
    no_file = Settings(gemini_auth="service_account", google_cloud_project="moj-projekt")
    no_project = Settings(gemini_auth="service_account", google_application_credentials=str(key_file))
    assert create_app(no_file).state.llm is None  # bez pliku klucza nie ma czym się zalogować
    assert create_app(no_project).state.llm is None  # Vertex AI wymaga projektu
