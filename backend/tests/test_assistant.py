"""Asystent głosowy: pętla agenta z fałszywym modelem (bez sieci i bez klucza) oraz klient Gemini."""

import base64
import io
import json
import urllib.error
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.clients.gemini import (
    GeminiClient,
    _http_post,
    _run_gcloud,
    gcloud_token_provider,
    parse_turn,
    to_contents,
    vertex_base_url,
)
from app.clients.llm import (
    LlmUnavailableError,
    Message,
    ModelTurn,
    ToolCall,
    ToolResults,
    ToolSpec,
    UserTurn,
)
from app.config import Settings
from app.main import create_app
from app.schemas.api import PlaceOut
from app.services.assistant import MAX_STEPS, NO_RESULT_MESSAGE, Toolbox, ToolError
from app.services.catalog import TimetableCatalog
from app.services.rate_limit import MAX_KEYS, RateLimiter

PREFIX = "/api/v1"
NOW = "2026-11-13T09:50:00+01:00"
WAV = b"RIFF\x24\x00\x00\x00WAVEfmt "


class FakeLlm:
    """Zwraca kolejne zaplanowane odpowiedzi i zapamiętuje, co dostał."""

    def __init__(self, script: Sequence[ModelTurn | Exception]) -> None:
        self.script = list(script)
        self.calls: list[tuple[str, list[Message]]] = []

    def generate(self, system: str, history: Sequence[Message], tools: Sequence[ToolSpec]) -> ModelTurn:
        self.calls.append((system, list(history)))
        step = self.script[min(len(self.calls), len(self.script)) - 1]
        if isinstance(step, Exception):
            raise step
        return step


def turn(*calls: tuple[str, dict[str, Any]], text: str = "") -> ModelTurn:
    return ModelTurn(text, tuple(ToolCall(name, args) for name, args in calls))


def tool_results(history: list[Message]) -> list[tuple[str, dict[str, Any]]]:
    return [result for m in history if isinstance(m, ToolResults) for result in m.results]


@pytest.fixture
def make_api(tmp_path: Path, timetable_db: Path):
    created: list[TestClient] = []

    def make(llm: FakeLlm | None = None, demo_url: str | None = None) -> TestClient:
        settings = Settings(
            database_url=f"sqlite:///{tmp_path / 'user.sqlite'}",
            timetable_db_path=timetable_db,
            assistant_demo_url=demo_url,
        )
        app = create_app(settings, clock=lambda: datetime.fromisoformat(NOW), llm_client=llm)
        client = TestClient(app)
        created.append(client)
        return client

    yield make
    for client in created:
        client.app.state.db.dispose()  # type: ignore[attr-defined]


def test_without_key_the_assistant_is_disabled_with_instructions(make_api) -> None:
    api = make_api(demo_url="https://example.test/gogdansk")

    status = api.get(f"{PREFIX}/assistant").json()
    response = api.post(f"{PREFIX}/assistant", json={"text": "z dworca na politechnikę"})

    assert status == {"enabled": False, "provider": "gemini", "demo_url": "https://example.test/gogdansk"}
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "assistant_disabled"
    assert "backend/.env" in response.json()["error"]["message"]


def test_agent_finds_places_plans_and_proposes_with_times_from_our_planner(make_api) -> None:
    llm = FakeLlm(
        [
            turn(("search_places", {"query": "Dworzec"}), ("search_places", {"query": "Politechnika"})),
            turn(("plan_trip", {"from_id": "p1", "to_id": "p2"})),
            turn(
                (
                    "propose_trips",
                    {
                        "heard": "z dworca na politechnikę",
                        "message": "Mam jedną dobrą opcję.",
                        "proposals": [
                            {
                                "from_id": "p1",
                                "to_id": "p2",
                                "label": "Politechnika",
                                "reason": "Bez przesiadki.",
                            }
                        ],
                    },
                )
            ),
        ]
    )
    api = make_api(llm)

    body = api.post(
        f"{PREFIX}/assistant", json={"audio_base64": base64.b64encode(WAV).decode(), "mime_type": "audio/wav"}
    ).json()

    assert body["kind"] == "proposals"
    assert body["heard"] == "z dworca na politechnikę"
    [proposal] = body["proposals"]
    assert proposal["origin"]["label"].startswith("Dworzec")
    assert proposal["destination"]["label"].startswith("Politechnika")
    assert proposal["summary"]["lines"] == ["10"]
    assert proposal["summary"]["arrive_at"].startswith("2026-11-13T10:20")
    assert proposal["summary"]["source"] == "scheduled"
    first_user = llm.calls[0][1][0]
    assert isinstance(first_user, UserTurn)
    assert first_user.audio == WAV  # nagranie trafia do modelu bez zmian
    plan = dict(tool_results(llm.calls[2][1]))["plan_trip"]
    assert plan["found"] is True
    assert plan["arrive_at"] == "10:20"  # model widzi czasy z planera, nie wymyśla ich


def test_unknown_place_id_goes_back_to_the_model_as_an_error(make_api) -> None:
    invented = {
        "heard": "x",
        "message": "m",
        "proposals": [{"from_id": "p99", "to_id": "p1", "label": "a", "reason": "b"}],
    }
    llm = FakeLlm(
        [
            turn(("propose_trips", invented)),
            turn(
                (
                    "ask_user",
                    {"heard": "x", "question": "Skąd jedziesz?", "options": ["Dworzec", "", "Wrzeszcz"]},
                )
            ),
        ]
    )

    body = make_api(llm).post(f"{PREFIX}/assistant", json={"text": "jadę tam"}).json()

    assert body["kind"] == "question"
    assert body["question"] == "Skąd jedziesz?"
    assert body["options"] == ["Dworzec", "Wrzeszcz"]
    [(name, result)] = tool_results(llm.calls[1][1])
    assert name == "propose_trips"
    assert "Nieznany identyfikator" in result["error"]


def test_unknown_tool_is_refused_and_the_loop_stops_after_the_step_limit(make_api) -> None:
    llm = FakeLlm([turn(("delete_routes", {}))])

    body = make_api(llm).post(f"{PREFIX}/assistant", json={"text": "usuń moje trasy"}).json()

    assert body == {
        "kind": "none",
        "heard": "",
        "message": NO_RESULT_MESSAGE,
        "question": None,
        "options": [],
        "proposals": [],
    }
    assert len(llm.calls) == MAX_STEPS
    assert "Nie ma narzędzia" in tool_results(llm.calls[1][1])[0][1]["error"]


def test_text_only_answer_and_empty_question_are_handled(make_api) -> None:
    text_only = make_api(FakeLlm([turn(text="Nie rozumiem.")])).post(
        f"{PREFIX}/assistant", json={"text": "hej"}
    )
    empty_question = FakeLlm([turn(("ask_user", {"heard": "", "question": " "})), turn(text="")])
    second = make_api(empty_question).post(f"{PREFIX}/assistant", json={"text": "hej"}).json()

    assert text_only.json()["message"] == "Nie rozumiem."
    assert second["message"] == NO_RESULT_MESSAGE
    assert "Pytanie nie może być puste" in tool_results(empty_question.calls[1][1])[0][1]["error"]


def test_location_previous_question_and_tool_argument_errors(make_api) -> None:
    llm = FakeLlm(
        [
            turn(
                ("search_places", {"query": "Politechnika"}),
                ("search_places", {"query": "x"}),
                ("search_places", {"query": "zzzzzz"}),
                ("plan_trip", {"from_id": "here", "to_id": "here"}),
                ("plan_trip", {"from_id": "p2", "to_id": "p1", "depart_in_minutes": 999}),
                ("propose_trips", {"heard": "", "message": "", "proposals": []}),
                ("propose_trips", {"heard": "", "message": "", "proposals": ["zle"]}),
            ),
            turn(
                (
                    "propose_trips",
                    {
                        "heard": "na politechnikę",
                        "message": "",
                        "proposals": [
                            {"from_id": "here", "to_id": "p1", "label": "", "reason": "r"},
                            {"from_id": "here", "to_id": "p1", "label": "dubel", "reason": "r"},
                        ],
                    },
                )
            ),
        ]
    )
    api = make_api(llm)

    body = api.post(
        f"{PREFIX}/assistant",
        json={
            "text": "na politechnikę",
            "here": {"lat": 54.3501, "lon": 18.6402},
            "previous": {"heard": "jadę", "question": "Dokąd?"},
        },
    ).json()

    system, history = llm.calls[0]
    assert "Lokalizacja użytkownika: dostępna" in system
    user = history[0]
    assert isinstance(user, UserTurn)
    assert "Dopytałeś: «Dokąd?»" in user.text
    assert "«na politechnikę»" in user.text
    results = tool_results(llm.calls[1][1])
    found = results[0][1]["places"][0]
    assert found["id"] == "p1"
    assert found["distance_from_user_m"] > 1000
    assert "co najmniej 2 znaki" in results[1][1]["error"]
    assert results[2][1]["places"] == []
    assert "to samo miejsce" in results[3][1]["error"]
    assert (
        "Nieznany identyfikator" in results[4][1]["error"]
    )  # p2 nie istnieje: drugie wyszukiwanie było puste
    assert "co najmniej jedną" in results[5][1]["error"]
    assert "obiektem" in results[6][1]["error"]
    assert body["kind"] == "proposals"
    assert body["message"] == "Oto propozycje tras."
    [proposal] = body["proposals"]  # dubel tej samej trasy jest pomijany
    assert proposal["label"].startswith("Politechnika")  # pusta etykieta → nazwa celu
    assert proposal["origin"]["label"] == "Moja lokalizacja"


def test_plan_without_stops_nearby_or_connection_is_reported_to_the_model(make_api) -> None:
    llm = FakeLlm(
        [
            turn(("search_places", {"query": "Politechnika"}), ("search_places", {"query": "Daleko"})),
            turn(
                ("plan_trip", {"from_id": "here", "to_id": "p1"}),
                ("plan_trip", {"from_id": "p2", "to_id": "p1"}),
            ),
            turn(text=""),
        ]
    )

    make_api(llm).post(f"{PREFIX}/assistant", json={"text": "test", "here": {"lat": 54.0, "lon": 17.0}})

    results = tool_results(llm.calls[2][1])
    assert "Brak przystanków ZTM" in results[2][1]["error"]
    assert results[3][1] == {"found": False, "note": "W najbliższych 45 min brak połączenia."}


def test_request_validation_and_model_outage(make_api) -> None:
    api = make_api(FakeLlm([LlmUnavailableError("Gemini HTTP 500")]))

    bad_audio = api.post(f"{PREFIX}/assistant", json={"audio_base64": "nie-base64!"})
    empty_audio = api.post(f"{PREFIX}/assistant", json={"audio_base64": ""})
    nothing = api.post(f"{PREFIX}/assistant", json={})
    outage = api.post(f"{PREFIX}/assistant", json={"text": "z dworca"})

    assert bad_audio.json()["error"]["code"] == "invalid_audio"
    assert empty_audio.json()["error"]["code"] == "invalid_audio"
    assert nothing.json()["error"]["code"] == "empty_request"
    assert (outage.status_code, outage.json()["error"]["code"]) == (503, "assistant_unavailable")
    assert api.get(f"{PREFIX}/assistant").json()["enabled"] is True


def test_gemini_request_shape_keeps_the_key_out_of_the_url() -> None:
    sent: list[tuple[str, dict[str, str], dict[str, Any]]] = []

    def post(url: str, headers: dict[str, str], body: bytes) -> dict[str, Any]:
        sent.append((url, headers, json.loads(body)))
        return {
            "candidates": [{"content": {"parts": [{"functionCall": {"name": "ask_user", "args": {"q": 1}}}]}}]
        }

    client = GeminiClient("tajny-klucz", "gemini-test", post=post)
    history: list[Message] = [
        UserTurn("tekst", WAV),
        ModelTurn("", (ToolCall("search_places", {"query": "a"}),)),
        ToolResults((("search_places", {"places": []}),)),
    ]

    reply = client.generate("system", history, [ToolSpec("t", "opis", {"type": "object"})])

    url, headers, body = sent[0]
    assert url.endswith("/models/gemini-test:generateContent")
    assert "tajny-klucz" not in url
    assert headers["x-goog-api-key"] == "tajny-klucz"
    assert client.model == "gemini-test"
    assert body["systemInstruction"] == {"parts": [{"text": "system"}]}
    assert body["contents"][0]["parts"][0]["inlineData"]["data"] == base64.b64encode(WAV).decode()
    assert body["contents"][1] == {
        "role": "model",
        "parts": [{"functionCall": {"name": "search_places", "args": {"query": "a"}}}],
    }
    assert body["contents"][2]["parts"][0]["functionResponse"] == {
        "name": "search_places",
        "response": {"places": []},
    }
    assert body["tools"][0]["functionDeclarations"][0]["name"] == "t"
    assert body["toolConfig"] == {"functionCallingConfig": {"mode": "ANY"}}
    assert reply.calls == (ToolCall("ask_user", {"q": 1}),)
    # Odpowiedź modelu wraca do historii w oryginalnej postaci (np. z podpisami myśli Gemini).
    assert to_contents([reply])[0] == reply.raw


def test_gemini_response_parsing() -> None:
    parts = [
        {"text": "myślę", "thought": True},
        {"text": "Gotowe."},
        {"functionCall": {"name": "x", "args": "zle"}},
        "śmieć",
        {"functionCall": {"args": {}}},
    ]

    parsed = parse_turn({"candidates": [{"content": {"parts": parts}}]})
    empty = parse_turn({"candidates": [{"finishReason": "MAX_TOKENS"}]})

    assert parsed.text == "Gotowe."
    assert parsed.calls == (ToolCall("x", {}),)
    assert empty == ModelTurn("", (), {"role": "model", "parts": []})
    with pytest.raises(LlmUnavailableError):
        parse_turn({"promptFeedback": {"blockReason": "SAFETY"}})


def test_gemini_http_errors_are_reported_without_request_details(monkeypatch: pytest.MonkeyPatch) -> None:
    def http_error(*_: object, **__: object) -> None:
        body = io.BytesIO(json.dumps({"error": {"message": "API key not valid"}}).encode())
        raise urllib.error.HTTPError("https://x", 400, "Bad", {}, body)  # type: ignore[arg-type]

    monkeypatch.setattr("urllib.request.urlopen", http_error)
    with pytest.raises(LlmUnavailableError, match="Gemini HTTP 400: API key not valid"):
        _http_post("https://x", {}, b"{}")

    def not_json(*_: object, **__: object) -> None:
        raise urllib.error.HTTPError("https://x", 502, "Bad", {}, io.BytesIO(b"<html>"))  # type: ignore[arg-type]

    monkeypatch.setattr("urllib.request.urlopen", not_json)
    with pytest.raises(LlmUnavailableError, match=r"Gemini HTTP 502: $"):
        _http_post("https://x", {}, b"{}")

    def offline(*_: object, **__: object) -> None:
        raise OSError("brak sieci")

    monkeypatch.setattr("urllib.request.urlopen", offline)
    with pytest.raises(LlmUnavailableError, match="brak sieci"):
        _http_post("https://x", {}, b"{}")


def test_gemini_http_success_and_non_object_body(monkeypatch: pytest.MonkeyPatch) -> None:
    class Response(io.BytesIO):
        def __enter__(self) -> "Response":
            return self

        def __exit__(self, *_: object) -> None:
            return None

    monkeypatch.setattr("urllib.request.urlopen", lambda *_, **__: Response(b'{"candidates": []}'))
    assert _http_post("https://x", {}, b"{}") == {"candidates": []}

    monkeypatch.setattr("urllib.request.urlopen", lambda *_, **__: Response(b"[1]"))
    with pytest.raises(LlmUnavailableError, match="Nieoczekiwana"):
        _http_post("https://x", {}, b"{}")


def test_settings_read_the_gemini_key_without_exposing_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("GEMINI_API_KEY", "GEMINI_MODEL", "ASSISTANT_DEMO_URL"):
        monkeypatch.delenv(name, raising=False)
    env = tmp_path / ".env"
    env.write_text("GEMINI_API_KEY=sekret123\nASSISTANT_DEMO_URL=https://demo.test\n", encoding="utf-8")

    settings = Settings.from_env(env)
    defaults = Settings.from_env(tmp_path / "brak.env")

    assert settings.gemini_api_key == "sekret123"
    assert settings.assistant_demo_url == "https://demo.test"
    assert "sekret123" not in repr(settings)
    assert defaults.gemini_api_key == ""
    assert defaults.gemini_model == "gemini-2.5-flash"
    assert defaults.assistant_demo_url is None
    assert create_app(settings).state.llm is not None
    assert create_app(defaults).state.llm is None


def test_plan_reports_a_missing_timetable_to_the_model(tmp_path: Path) -> None:
    toolbox = Toolbox(
        TimetableCatalog(tmp_path / "brak.sqlite"), None, datetime.fromisoformat(NOW), (54.35, 18.64)
    )
    toolbox.places["p1"] = PlaceOut(label="Politechnika", lat=54.37, lon=18.61, kind="stop")

    with pytest.raises(ToolError, match="Rozkład jest niedostępny"):
        toolbox.plan_trip({"from_id": "here", "to_id": "p1"})


def test_gcloud_token_is_cached_and_sent_as_bearer_instead_of_an_api_key() -> None:
    now = [0.0]
    runs: list[int] = []

    def run() -> str:
        runs.append(1)
        return f"token-{len(runs)}"

    provider = gcloud_token_provider(run, clock=lambda: now[0])
    assert (provider(), provider()) == ("token-1", "token-1")
    now[0] = 46 * 60  # po 45 minutach pobieramy nowy token
    assert provider() == "token-2"

    sent: list[tuple[str, dict[str, str]]] = []

    def post(url: str, headers: dict[str, str], body: bytes) -> dict[str, Any]:
        sent.append((url, headers))
        return {"candidates": [{"content": {"parts": [{"text": "ok"}]}}]}

    client = GeminiClient(
        "", "gemini-test", post=post, base_url=vertex_base_url("moj-projekt"), token_provider=provider
    )
    client.generate("s", [UserTurn("hej")], [])

    url, headers = sent[0]
    assert url == (
        "https://aiplatform.googleapis.com/v1/projects/moj-projekt/locations/global"
        "/publishers/google/models/gemini-test:generateContent"
    )
    assert headers["Authorization"] == "Bearer token-2"
    assert "x-goog-api-key" not in headers
    assert vertex_base_url(None, "europe-west4") == (
        "https://europe-west4-aiplatform.googleapis.com/v1/publishers/google/models"
    )


def test_gcloud_failures_are_reported_as_assistant_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    class Done:
        def __init__(self, code: int, out: str) -> None:
            self.returncode, self.stdout = code, out

    monkeypatch.setattr("subprocess.run", lambda *_, **__: Done(0, " tok \n"))
    assert _run_gcloud() == "tok"
    monkeypatch.setattr("subprocess.run", lambda *_, **__: Done(1, ""))
    with pytest.raises(LlmUnavailableError, match="gcloud auth login"):
        _run_gcloud()

    def missing(*_: object, **__: object) -> None:
        raise FileNotFoundError("gcloud")

    monkeypatch.setattr("subprocess.run", missing)
    with pytest.raises(LlmUnavailableError, match="Nie można uruchomić gcloud"):
        _run_gcloud()


def test_settings_build_the_vertex_client_with_gcloud_auth_and_need_a_project(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text(
        "GEMINI_BACKEND=vertex\nGEMINI_AUTH=gcloud\nGOOGLE_CLOUD_PROJECT=moj-projekt\n"
        "GEMINI_MODEL=gemini-3-flash-preview\nVERTEX_LOCATION=europe-west4\n",
        encoding="utf-8",
    )
    settings = Settings.from_env(env)

    assert (settings.gemini_backend, settings.gemini_auth) == ("vertex", "gcloud")
    assert settings.vertex_location == "europe-west4"
    client = create_app(settings).state.llm
    assert isinstance(client, GeminiClient)
    assert client.model == "gemini-3-flash-preview"
    assert create_app(Settings(gemini_auth="gcloud")).state.llm is None
    assert create_app(Settings(gemini_backend="vertex", gemini_api_key="k")).state.llm is not None


def test_via_equal_to_start_or_destination_and_boolean_minutes_are_rejected_by_the_tool(
    make_api,
) -> None:
    llm = FakeLlm(
        [
            turn(("search_places", {"query": "Dworzec"}), ("search_places", {"query": "Politechnika"})),
            turn(
                ("plan_trip", {"from_id": "p1", "to_id": "p2", "via_id": "p1"}),
                ("plan_trip", {"from_id": "p1", "to_id": "p2", "via_id": "p2"}),
                ("plan_trip", {"from_id": "p1", "to_id": "p2", "depart_in_minutes": True}),
            ),
            turn(text=""),
        ]
    )

    make_api(llm).post(f"{PREFIX}/assistant", json={"text": "test"})

    plans = tool_results(llm.calls[2][1])[2:]  # pierwsze dwa wyniki to wyszukiwania miejsc
    assert "Punkt pośredni musi różnić się" in plans[0][1]["error"]
    assert "Punkt pośredni musi różnić się" in plans[1][1]["error"]
    assert plans[2][1]["found"] is True  # `True` nie znaczy „za 1 minutę”: liczone jak „teraz”
    assert plans[2][1]["leave_at"] == "10:05"  # kurs 10:06 minus minuta dojścia, bez przesunięcia


def test_proposals_are_planned_for_the_requested_departure_time(make_api) -> None:
    def propose(minutes: object) -> dict[str, Any]:
        item = {"from_id": "p1", "to_id": "p2", "label": "P", "reason": "r", "depart_in_minutes": minutes}
        return {"heard": "x", "message": "m", "proposals": [item]}

    now = FakeLlm(
        [turn(("search_places", {"query": "Dworzec"}), ("search_places", {"query": "Politechnika"}))]
    )
    now.script.append(turn(("propose_trips", propose(0))))
    later = FakeLlm(
        [turn(("search_places", {"query": "Dworzec"}), ("search_places", {"query": "Politechnika"}))]
    )
    later.script.append(turn(("propose_trips", propose(25))))
    duplicate = FakeLlm(
        [turn(("search_places", {"query": "Dworzec"}), ("search_places", {"query": "Politechnika"}))]
    )
    both = {
        "heard": "x",
        "message": "m",
        "proposals": [
            {"from_id": "p1", "to_id": "p2", "label": "A", "reason": "r", "depart_in_minutes": 0},
            {"from_id": "p1", "to_id": "p2", "label": "B", "reason": "r", "depart_in_minutes": 25},
            {"from_id": "p1", "to_id": "p2", "label": "dubel", "reason": "r", "depart_in_minutes": 25},
            {"from_id": "p1", "to_id": "p2", "label": "zly", "reason": "r", "depart_in_minutes": True},
        ],
    }
    duplicate.script.append(turn(("propose_trips", both)))

    first = make_api(now).post(f"{PREFIX}/assistant", json={"text": "test"}).json()["proposals"][0]
    second = make_api(later).post(f"{PREFIX}/assistant", json={"text": "test"}).json()["proposals"][0]
    many = make_api(duplicate).post(f"{PREFIX}/assistant", json={"text": "test"}).json()["proposals"]

    assert first["depart_in_minutes"] == 0
    assert second["depart_in_minutes"] == 25
    assert second["summary"] is None or second["summary"]["leave_at"] > first["summary"]["leave_at"]
    assert [(p["label"], p["depart_in_minutes"]) for p in many] == [("A", 0), ("B", 25)]


def test_disabled_message_names_every_configuration_mode(make_api) -> None:
    message = make_api().post(f"{PREFIX}/assistant", json={"text": "x"}).json()["error"]["message"]

    for part in ("GEMINI_API_KEY", "service_account", "gcloud", "GOOGLE_CLOUD_PROJECT"):
        assert part in message


def test_rate_limiter_counts_per_client_per_minute_and_per_day_for_the_server() -> None:
    now = [0.0]
    limiter = RateLimiter(per_minute=2, per_day=4, clock=lambda: now[0])

    assert [limiter.check("a"), limiter.check("a")] == [None, None]
    assert limiter.check("a") == 61  # trzecie w ciągu minuty: czekaj do końca okna
    assert limiter.check("b") is None  # inny klient ma własny limit minutowy
    now[0] = 30.0
    assert limiter.check("b") is None
    assert limiter.check("c") == 86_371  # dzienny sufit serwera (4) wyczerpany przez a, a, b, b
    now[0] = 86_401.0
    assert limiter.check("a") is None  # po dobie limit się odnawia
    assert RateLimiter(per_minute=0, per_day=0).check("x") is None  # 0 = bez limitu
    assert RateLimiter(1, 0).check("x") is None


def test_rate_limiter_forgets_idle_clients() -> None:
    now = [0.0]
    limiter = RateLimiter(per_minute=1, per_day=0, clock=lambda: now[0])
    for index in range(MAX_KEYS + 1):
        limiter.check(f"klient-{index}")
    now[0] = 120.0
    limiter.check("nowy")  # po minucie cisza: wywołanie z przekroczonym rozmiarem czyści nieaktywnych
    limiter.check("nowy-2")

    assert len(limiter._by_key) <= 2


def test_assistant_endpoint_returns_429_once_the_limit_is_used_up(tmp_path: Path, timetable_db: Path) -> None:
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'user.sqlite'}",
        timetable_db_path=timetable_db,
        assistant_rate_per_minute=1,
        assistant_daily_limit=5,
    )
    llm = FakeLlm([turn(text="Nie rozumiem.")])
    api = TestClient(create_app(settings, llm_client=llm))
    headers = {"X-Client-Id": "11111111-1111-4111-8111-111111111111"}
    other = {"X-Client-Id": "22222222-2222-4222-8222-222222222222"}

    first = api.post(f"{PREFIX}/assistant", json={"text": "a"}, headers=headers)
    second = api.post(f"{PREFIX}/assistant", json={"text": "a"}, headers=headers)
    elsewhere = api.post(f"{PREFIX}/assistant", json={"text": "a"}, headers=other)
    no_header = api.post(f"{PREFIX}/assistant", json={"text": "a"})
    invalid = api.post(f"{PREFIX}/assistant", json={}, headers=other)

    assert first.status_code == 200
    assert (second.status_code, second.json()["error"]["code"]) == (429, "rate_limited")
    assert "s." in second.json()["error"]["message"]
    assert elsewhere.status_code == 200  # inny klient
    assert no_header.status_code == 200  # bez nagłówka limit liczony po adresie
    assert invalid.status_code == 422  # błędne żądanie nie zużywa limitu
    api.app.state.db.dispose()  # type: ignore[attr-defined]


def test_limit_settings_come_from_the_environment_with_safe_defaults(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("ASSISTANT_RATE_PER_MINUTE=3\nASSISTANT_DAILY_LIMIT=nie-liczba\n", encoding="utf-8")

    settings = Settings.from_env(env)

    assert (settings.assistant_rate_per_minute, settings.assistant_daily_limit) == (3, 300)
    assert Settings.from_env(tmp_path / "brak.env").assistant_rate_per_minute == 6


def test_gemini_3_gets_a_thinking_level_and_other_models_do_not() -> None:
    bodies: list[dict[str, Any]] = []

    def post(url: str, headers: dict[str, str], body: bytes) -> dict[str, Any]:
        bodies.append(json.loads(body))
        return {"candidates": [{"content": {"parts": [{"functionCall": {"name": "ask_user", "args": {}}}]}}]}

    turn: list[Message] = [UserTurn("tekst", None)]
    GeminiClient("k", "gemini-3-flash-preview", post=post).generate("s", turn, [])
    GeminiClient("k", "gemini-3-flash-preview", post=post, thinking_level="minimal").generate("s", turn, [])
    GeminiClient("k", "gemini-3-flash-preview", post=post, thinking_level=None).generate("s", turn, [])
    GeminiClient("k", "gemini-2.5-flash", post=post).generate("s", turn, [])

    assert bodies[0]["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "low"}
    assert bodies[1]["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "minimal"}
    assert "thinkingConfig" not in bodies[2]["generationConfig"]
    assert "thinkingConfig" not in bodies[3]["generationConfig"]  # 2.5 ma inny parametr


def test_thinking_level_comes_from_the_environment_with_a_fast_default(tmp_path: Path) -> None:
    from app.config import Settings

    assert Settings.from_env(tmp_path / "brak.env").gemini_thinking_level == "low"
    (tmp_path / "e.env").write_text("GEMINI_THINKING_LEVEL=High\n")
    assert Settings.from_env(tmp_path / "e.env").gemini_thinking_level == "high"
