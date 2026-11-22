from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from kowr_api import pola
from kowr_api.main import app


@pytest.fixture(autouse=True)
def clear_rate_limit() -> None:
    pola._requests.clear()


def request_body() -> dict[str, Any]:
    return {
        "report": {
            "area_ha": 4.2,
            "county": "kutnowski",
            "crop": "winter_wheat",
            "analysis_date": "2026-11-21",
            "terrain_mode": "overview",
            "headline": "Na polu może brakować wody.",
            "risks": ["Susza: częsty niedobór wody."],
            "limitations": ["Wyniki są szacunkowe."],
        },
        "messages": [{"role": "user", "content": "Jakie wsparcie mogę sprawdzić?"}],
    }


def test_pola_uses_report_and_returns_official_citations(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: dict[str, Any] = {}
    answer = "Sprawdź informacje ARiMR."
    url = "https://www.gov.pl/web/arimr/wsparcie"

    class FakeClient:
        def __init__(self, **_: Any) -> None:
            pass

        async def __aenter__(self) -> "FakeClient":
            return self

        async def __aexit__(self, *_: Any) -> None:
            pass

        async def post(self, endpoint: str, **kwargs: Any) -> httpx.Response:
            seen.update(kwargs)
            assert endpoint == pola.OPENAI_RESPONSES_URL
            return httpx.Response(
                200,
                request=httpx.Request("POST", endpoint),
                json={
                    "status": "completed",
                    "output": [
                        {"type": "web_search_call", "status": "completed"},
                        {
                            "type": "message",
                            "content": [
                                {
                                    "type": "output_text",
                                    "text": answer,
                                    "annotations": [
                                        {
                                            "type": "url_citation",
                                            "start_index": 8,
                                            "end_index": 24,
                                            "url": url,
                                            "title": "ARiMR",
                                        },
                                        {
                                            "type": "url_citation",
                                            "start_index": 0,
                                            "end_index": 7,
                                            "url": "https://not-gov.pl.example.com/",
                                            "title": "Nieznane",
                                        },
                                    ],
                                }
                            ],
                        },
                    ],
                },
            )

    monkeypatch.setenv("OPENAI_API_KEY", "test-secret")
    monkeypatch.setattr("kowr_api.pola.httpx.AsyncClient", FakeClient)
    with TestClient(app) as client:
        response = client.post("/api/pola/chat", json=request_body())
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["answer"] == answer
    assert result["citations"] == [
        {"start_index": 8, "end_index": 24, "url": url, "title": "ARiMR"}
    ]
    assert "test-secret" not in response.text
    assert seen["headers"]["Authorization"] == "Bearer test-secret"
    payload = seen["json"]
    assert payload["store"] is False
    assert payload["tool_choice"] == "required"
    assert payload["tools"][0]["type"] == "web_search"
    assert "gov.pl" in payload["tools"][0]["filters"]["allowed_domains"]
    assert "kutnowski" in payload["input"][0]["content"]
    assert "Susza" in payload["input"][0]["content"]
    assert payload["input"][-1]["content"] == "Jakie wsparcie mogę sprawdzić?"


def test_missing_key_and_invalid_conversation_are_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with TestClient(app) as client:
        assert client.post("/api/pola/chat", json=request_body()).status_code == 503
        body = request_body()
        body["messages"] = [{"role": "assistant", "content": "Cześć"}]
        assert client.post("/api/pola/chat", json=body).status_code == 422


@pytest.mark.parametrize(
    ("question", "tool_choice", "selected"),
    [
        ("Cześć, jak zacząć?", "auto", False),
        ("Jakie są dotacje?", "required", False),
        ("Co wiesz o mojej działce?", "auto", True),
    ],
)
def test_pola_can_chat_without_a_report(
    monkeypatch: pytest.MonkeyPatch, question: str, tool_choice: str, selected: bool
) -> None:
    sent: dict[str, Any] = {}

    class FakeClient:
        def __init__(self, **_: Any) -> None:
            pass

        async def __aenter__(self) -> "FakeClient":
            return self

        async def __aexit__(self, *_: Any) -> None:
            pass

        async def post(self, endpoint: str, **kwargs: Any) -> httpx.Response:
            sent.update(kwargs["json"])
            return httpx.Response(
                200,
                request=httpx.Request("POST", endpoint),
                json={
                    "status": "completed",
                    "output": [
                        {
                            "type": "message",
                            "content": [
                                {"type": "output_text", "text": "Podaj działkę.", "annotations": []}
                            ],
                        }
                    ],
                },
            )

    monkeypatch.setenv("OPENAI_API_KEY", "test-secret")
    monkeypatch.setattr("kowr_api.pola.httpx.AsyncClient", FakeClient)
    body: dict[str, Any] = {"messages": [{"role": "user", "content": question}]}
    if selected:
        body["parcel"] = {"number": "123/4", "precinct": "Zakrzów", "area_ha": 2.5, "crop": "maize"}
    with TestClient(app) as client:
        response = client.post("/api/pola/chat", json=body)
    assert response.status_code == 200
    assert sent["tool_choice"] == tool_choice
    assert "Brak raportu" in sent["input"][0]["content"]
    assert "nie twierdź, że posiadasz wyniki" in sent["instructions"]
    if selected:
        assert "123/4" in sent["input"][0]["content"]
        assert "Zakrzów" in sent["input"][0]["content"]


def test_limits_and_invalid_citation_urls() -> None:
    for _ in range(pola.RATE_LIMIT):
        pola._throttle("test-client")
    with pytest.raises(Exception) as error:
        pola._throttle("test-client")
    assert getattr(error.value, "status_code", None) == 429
    assert not pola._official_url("https://gov.pl.attacker.example/path")
    assert not pola._official_url("javascript:alert(1)")
    assert pola._official_url("https://www.gov.pl/web/arimr")
