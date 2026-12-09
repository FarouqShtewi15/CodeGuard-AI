"""OpenAI provider (fake HTTP transport) and the Settings page API. No test talks to a real AI service."""
from __future__ import annotations

import json

import httpx
import pytest

from app.ai.base import ProviderError
from app.ai.openai_provider import OpenAIExplainer
from app.ai.service import generate_explanation
from app.config import Settings
from tests.test_ai import GOOD, ctx_for
from tests.test_api import sample_payload


def settings(**kw) -> Settings:
    base = {"openai_api_key": "sk-test", "ai_provider": "openai", "gemini_api_key": None, "anthropic_api_key": None}
    return Settings(_env_file=None, **{**base, **kw})


def transport(*responses):
    """Plays back (status, json) pairs and records the request bodies."""
    calls: list[dict] = []
    queue = list(responses)

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append({"body": json.loads(request.content), "auth": request.headers.get("authorization")})
        status, payload = queue.pop(0) if len(queue) > 1 else queue[0]
        return httpx.Response(status, json=payload)

    return httpx.Client(transport=httpx.MockTransport(handler)), calls


def ok_payload(content=GOOD, model="gpt-6.2-sol"):
    return {
        "status": "completed", "model": model,
        "output": [{"type": "message", "content": [{"type": "output_text", "text": json.dumps(content)}]}],
        "usage": {"input_tokens": 900, "output_tokens": 250},
    }


# ---------------------------------------------------------------------------- provider
def test_openai_structured_request_and_parse():
    client, calls = transport((200, ok_payload()))
    res = OpenAIExplainer(settings(), client=client).explain(ctx_for(), "en")
    assert res.content.recommendation == GOOD["recommendation"] and res.input_tokens == 900 and res.model == "gpt-6.2-sol"
    body = calls[0]["body"]
    assert calls[0]["auth"] == "Bearer sk-test"
    assert body["model"] == "gpt-6.2-sol" and body["text"]["format"]["type"] == "json_schema" and body["text"]["format"]["strict"] is True
    assert body["reasoning"] == {"effort": "low"} and body["input"][0]["role"] == "system"


def test_openai_retries_without_reasoning_when_the_model_refuses_it():
    client, calls = transport((400, {"error": {"message": "Unsupported parameter: 'reasoning'"}}), (200, ok_payload()))
    OpenAIExplainer(settings(), client=client).explain(ctx_for(), "ar")
    assert "reasoning" in calls[0]["body"] and "reasoning" not in calls[1]["body"]


@pytest.mark.parametrize(
    "status,payload,needle",
    [
        (401, {"error": {"message": "bad key"}}, "rejected"),
        (404, {"error": {"message": "no model"}}, "not found"),
        (429, {"error": {"message": "slow down"}}, "rate limit"),
        (503, {}, "temporarily unavailable"),
        (200, {"status": "incomplete", "incomplete_details": {"reason": "max_output_tokens"}}, "cut off"),
        (200, {"status": "completed", "output": [{"type": "message", "content": [{"type": "refusal", "refusal": "no"}]}]}, "declined"),
        (200, {"status": "completed", "output_text": "not json"}, "invalid"),
    ],
)
def test_openai_errors_become_readable(status, payload, needle):
    client, _ = transport((status, payload))
    with pytest.raises(ProviderError, match=needle):
        OpenAIExplainer(settings(), client=client).explain(ctx_for(), "en")


def test_openai_failure_falls_back_to_offline():
    client, _ = transport((401, {"error": {"message": "bad key"}}))
    res = generate_explanation(ctx_for(), "en", settings(), explainer=OpenAIExplainer(settings(), client=client))
    assert res.provider == "offline" and "rejected" in (res.note or "")


# ---------------------------------------------------------------------------- settings API
def test_settings_start_from_env_and_never_return_keys(client):
    r = client.get("/api/settings/ai")
    assert r.status_code == 200
    data = r.json()
    assert data["provider"] == "offline" and data["active"] == "offline" and data["editable"] is True
    assert set(data["providers"]) == {"gemini", "openai", "anthropic"}
    assert data["providers"]["openai"] == {"key_set": False, "key_source": None, "key_hint": None, "model": "gpt-6.2-sol", "default_model": "gpt-6.2-sol"}


def test_saving_a_key_switches_the_provider(client):
    r = client.put("/api/settings/ai", json={"provider": "openai", "openai": {"api_key": "  sk-proj-abcdef1234  ", "model": "gpt-6-luna"}})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["provider"] == "openai" and data["active"] == "openai"
    o = data["providers"]["openai"]
    assert o["key_set"] and o["key_source"] == "app" and o["key_hint"] == "…1234" and o["model"] == "gpt-6-luna"
    assert "sk-proj" not in r.text
    assert client.get("/api/config").json()["ai"] == {"provider": "openai", "model": "gpt-6-luna", "configured": True, "sends_code": True}

    # leaving fields out keeps them; an empty string removes the saved value
    data = client.put("/api/settings/ai", json={"openai": {"model": ""}}).json()
    assert data["providers"]["openai"]["model"] == "gpt-6.2-sol" and data["providers"]["openai"]["key_set"]
    data = client.put("/api/settings/ai", json={"openai": {"api_key": ""}}).json()
    assert not data["providers"]["openai"]["key_set"] and data["active"] == "offline"


def test_settings_validation(client):
    assert client.put("/api/settings/ai", json={"provider": "chatgpt"}).status_code == 422
    assert client.put("/api/settings/ai", json={"gemini": {"model": "bad model; drop"}}).status_code == 422
    assert client.post("/api/settings/ai/test", json={"provider": "mistral"}).status_code == 422


def test_testing_without_a_key_says_so(client):
    r = client.post("/api/settings/ai/test", json={"provider": "gemini"})
    assert r.status_code == 200 and r.json()["ok"] is False and "No API key" in r.json()["message"]


def test_explanations_use_the_saved_provider(client, monkeypatch):
    from app.ai import openai_provider

    fake, calls = transport((200, ok_payload(model="gpt-6-luna")))
    monkeypatch.setattr(openai_provider.httpx, "Client", lambda **kw: fake)
    client.put("/api/settings/ai", json={"provider": "openai", "openai": {"api_key": "sk-proj-zzzz9999", "model": "gpt-6-luna"}})
    review = client.post("/api/reviews", json=sample_payload()).json()
    exp = client.post(f"/api/reviews/{review['id']}/explanation", json={"language": "en"}).json()
    assert exp["provider"] == "openai" and exp["model"] == "gpt-6-luna" and calls[0]["auth"] == "Bearer sk-proj-zzzz9999"


def test_locked_settings_refuse_changes(client, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "ai_settings_editable", False)
    assert client.put("/api/settings/ai", json={"provider": "gemini"}).status_code == 403
    assert client.post("/api/settings/ai/test", json={"provider": "gemini"}).status_code == 403
    assert client.get("/api/settings/ai").json()["editable"] is False
