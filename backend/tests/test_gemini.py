"""The Gemini path is exercised with a fake client — tests never call the real API."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from google.genai import errors as genai_errors

from app.ai.base import ProviderError
from app.ai.gemini_provider import GeminiExplainer
from app.ai.service import generate_explanation, provider_status
from app.config import Settings
from tests.test_ai import GOOD, ctx_for


def settings(**kw) -> Settings:
    base = {"gemini_api_key": "test-key", "ai_provider": "auto", "anthropic_api_key": None}
    return Settings(_env_file=None, **{**base, **kw})


class FakeModels:
    """Plays back a scripted sequence of outcomes (a response object or an exception) per call."""

    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls: list[dict] = []

    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        outcome = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def fake_client(*outcomes):
    models = FakeModels(outcomes)
    return SimpleNamespace(models=models), models


def response(text=None, finish="FinishReason.STOP", block=None, candidates=True):
    return SimpleNamespace(
        text=text if text is not None else json.dumps(GOOD),
        candidates=[SimpleNamespace(finish_reason=finish)] if candidates else [],
        prompt_feedback=SimpleNamespace(block_reason=block) if block else None,
        usage_metadata=SimpleNamespace(prompt_token_count=5700, candidates_token_count=900),
    )


def api_error(code: int, message: str = "boom"):
    cls = genai_errors.ServerError if code >= 500 else genai_errors.ClientError
    return cls(code, {"error": {"code": code, "message": message, "status": "X"}})


# ---------------------------------------------------------------- provider selection


def test_auto_takes_the_first_provider_with_a_key():
    assert settings().active_ai_provider == "gemini"
    assert settings(anthropic_api_key="sk-ant-x").active_ai_provider == "gemini"
    assert settings(gemini_api_key=None, anthropic_api_key="sk-ant-x").active_ai_provider == "anthropic"
    assert settings(gemini_api_key=None, openai_api_key="sk-x", anthropic_api_key="sk-ant-x").active_ai_provider == "openai"
    assert settings(gemini_api_key=None).active_ai_provider == "offline"
    assert settings(ai_provider="offline").active_ai_provider == "offline"
    assert settings(ai_provider="gemini", anthropic_api_key="sk-ant-x").active_ai_provider == "gemini"
    assert settings(ai_provider="anthropic").active_ai_provider == "offline"  # forced provider without a key


def test_status_reports_the_active_provider_and_model():
    assert provider_status(settings()) == {"provider": "gemini", "model": "gemini-3.5-flash-lite", "configured": True}
    assert provider_status(settings(gemini_model="gemini-x"))["model"] == "gemini-x"
    assert provider_status(settings(gemini_api_key=None))["provider"] == "offline"


def test_blank_keys_from_env_files_count_as_unset():
    s = Settings(_env_file=None, gemini_api_key="", gemini_fallback_model="")
    assert s.gemini_api_key is None and s.gemini_fallback_model is None and s.active_ai_provider == "offline"


# ------------------------------------------------------------------------- happy path


def test_successful_explanation_uses_json_schema_and_low_thinking():
    client, models = fake_client(response())
    res = GeminiExplainer(settings(), client=client).explain(ctx_for(), "en")
    assert res.content.recommendation == "block" and res.model == "gemini-3.5-flash-lite"
    assert res.input_tokens == 5700 and res.output_tokens == 900
    call = models.calls[0]
    cfg = call["config"]
    assert call["model"] == "gemini-3.5-flash-lite" and "<analysis>" in call["contents"]
    assert cfg.response_mime_type == "application/json" and cfg.response_json_schema["required"]
    assert cfg.thinking_config is not None and "LOW" in str(cfg.thinking_config.thinking_level)
    assert "untrusted" in cfg.system_instruction


def test_arabic_requests_ask_for_arabic():
    client, models = fake_client(response())
    GeminiExplainer(settings(), client=client).explain(ctx_for(), "ar")
    assert "Arabic" in models.calls[0]["config"].system_instruction


def test_thinking_level_can_be_disabled():
    client, models = fake_client(response())
    GeminiExplainer(settings(gemini_thinking_level=""), client=client).explain(ctx_for(), "en")
    assert models.calls[0]["config"].thinking_config is None


def test_model_without_thinking_support_is_retried_without_it():
    client, models = fake_client(api_error(400, "Thinking level is not supported for this model"), response())
    res = GeminiExplainer(settings(), client=client).explain(ctx_for(), "en")
    assert res.content.headline
    assert models.calls[0]["config"].thinking_config is not None and models.calls[1]["config"].thinking_config is None


# ---------------------------------------------------------------------- fallback model


def test_overloaded_primary_model_falls_back_to_the_second_model():
    client, models = fake_client(api_error(503, "high demand"), response())
    res = GeminiExplainer(settings(), client=client).explain(ctx_for(), "en")
    assert [c["model"] for c in models.calls] == ["gemini-3.5-flash-lite", "gemini-3.5-flash"]
    assert res.model == "gemini-3.5-flash"


def test_retired_model_falls_back_too():
    client, models = fake_client(api_error(404, "no longer available"), response())
    assert GeminiExplainer(settings(gemini_model="gemini-2.5-flash"), client=client).explain(ctx_for(), "en").model == "gemini-3.5-flash"


def test_auth_errors_do_not_try_another_model():
    client, models = fake_client(api_error(403, "API key not valid"))
    with pytest.raises(ProviderError, match="key was rejected"):
        GeminiExplainer(settings(), client=client).explain(ctx_for(), "en")
    assert len(models.calls) == 1


def test_fallback_can_be_disabled_and_failure_is_reported():
    client, models = fake_client(api_error(503))
    with pytest.raises(ProviderError, match="temporarily unavailable"):
        GeminiExplainer(settings(gemini_fallback_model=""), client=client).explain(ctx_for(), "en")
    assert len(models.calls) == 1


def test_both_models_failing_raises_the_last_error():
    client, models = fake_client(api_error(429, "quota"))
    with pytest.raises(ProviderError, match="rate limit"):
        GeminiExplainer(settings(), client=client).explain(ctx_for(), "en")
    assert len(models.calls) == 2


# ---------------------------------------------------------------------- bad outputs


@pytest.mark.parametrize(
    "outcome, needle",
    [
        (response(block="SAFETY"), "declined"),
        (response(candidates=False), "no answer"),
        (response(finish="FinishReason.MAX_TOKENS"), "cut off"),
        (response(finish="FinishReason.SAFETY"), "stopped early"),
        (response(text="not json"), "invalid"),
        (response(text=json.dumps({"headline": "x"})), "invalid"),
        (response(text=""), "invalid"),
    ],
)
def test_bad_model_outputs_raise_provider_error(outcome, needle):
    client, _ = fake_client(outcome)
    with pytest.raises(ProviderError, match=needle):
        GeminiExplainer(settings(gemini_fallback_model=""), client=client).explain(ctx_for(), "en")


def test_connection_and_timeout_failures_are_translated():
    class ReadTimeout(Exception):
        pass

    client, _ = fake_client(ReadTimeout("read timed out"))
    with pytest.raises(ProviderError, match="timed out"):
        GeminiExplainer(settings(gemini_fallback_model=""), client=client).explain(ctx_for(), "en")
    client, _ = fake_client(ConnectionError("dns"))
    with pytest.raises(ProviderError, match="Could not reach Gemini"):
        GeminiExplainer(settings(gemini_fallback_model=""), client=client).explain(ctx_for(), "en")


# --------------------------------------------------------------------- the service


def test_service_reports_gemini_as_the_provider():
    client, _ = fake_client(response())
    res = generate_explanation(ctx_for(), "en", settings(), explainer=GeminiExplainer(settings(), client=client))
    assert res.provider == "gemini" and res.model == "gemini-3.5-flash-lite" and res.note is None and res.output_tokens == 900


def test_service_falls_back_to_offline_with_a_note():
    client, _ = fake_client(api_error(503, "busy"))
    s = settings(gemini_fallback_model="")
    res = generate_explanation(ctx_for(), "en", s, explainer=GeminiExplainer(s, client=client))
    assert res.provider == "offline" and "temporarily unavailable" in (res.note or "") and res.content.headline


def test_service_survives_unexpected_sdk_errors():
    class Exploding:
        def explain(self, ctx, language):
            raise RuntimeError("sdk bug")

    res = generate_explanation(ctx_for(), "ar", settings(), explainer=Exploding())
    assert res.provider == "offline" and res.note and res.content.headline
