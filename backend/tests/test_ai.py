"""The Claude path is exercised with a fake client — tests never call the real API."""
from __future__ import annotations

import json
from types import SimpleNamespace

import anthropic
import httpx2 as httpx  # the anthropic SDK is built on httpx2
import pytest

from app.ai.anthropic_provider import AnthropicExplainer, ProviderError
from app.ai.context import build_context
from app.ai.offline import explain_offline
from app.ai.prompts import system_prompt, user_message
from app.ai.service import generate_explanation, provider_status
from app.analysis.engine import analyze
from app.analysis.samples import SAMPLES_BY_ID
from app.analysis.types import FileInput
from app.config import Settings

GOOD = {
    "headline": "Do not merge: charge() breaks a caller.",
    "summary": "The signature changed.",
    "what_changed": ["`charge` now needs `currency`."],
    "risks": [{"title": "Broken caller", "detail": "x", "severity": "high", "location": "app/notifications.py:6"}],
    "review_checklist": ["Fix the caller"],
    "suggested_tests": ["Test retry_failed_payment"],
    "recommendation": "block",
    "confidence_note": "Static analysis.",
}


def ctx_for(sample_id="payments-refactor", send_code=True):
    result = analyze([FileInput(**f) for f in SAMPLES_BY_ID[sample_id]["files"]])
    analysis = {
        "metrics": result.metrics.model_dump(mode="json"), "risk": result.risk.model_dump(mode="json"),
        "impact": result.impact.model_dump(mode="json"), "focus": [f.model_dump(mode="json") for f in result.focus],
    }
    findings = [
        {"rule_id": f.rule_id, "title": f.title, "severity": f.severity, "confidence": f.confidence, "file_path": f.file,
         "line": f.line, "symbol": f.symbol, "message": f.message, "snippet": f.snippet, "lifecycle": f.lifecycle}
        for f in result.findings
    ]
    files = [
        {"path": fr.path, "change_type": fr.change_type, "lines_added": fr.lines_added, "lines_removed": fr.lines_removed,
         "symbols": fr.symbols.model_dump(mode="json"),
         "before": next((f["before"] for f in SAMPLES_BY_ID[sample_id]["files"] if f["path"] == fr.path), None),
         "after": next((f["after"] for f in SAMPLES_BY_ID[sample_id]["files"] if f["path"] == fr.path), None)}
        for fr in result.files
    ]
    return build_context(title="t", analysis=analysis, findings=findings, files=files, send_code=send_code)


def settings(**kw) -> Settings:
    base = {"anthropic_api_key": "sk-test", "ai_provider": "auto", "anthropic_model": "claude-opus-5-5"}
    return Settings(_env_file=None, **{**base, **kw})


class FakeMessages:
    def __init__(self, outcome, calls):
        self.outcome, self.calls = outcome, calls

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


def fake_client(outcome):
    calls: list[dict] = []
    return SimpleNamespace(messages=FakeMessages(outcome, calls), beta=SimpleNamespace(messages=FakeMessages(outcome, calls))), calls


def response(text=None, stop_reason="end_turn", **extra):
    return SimpleNamespace(
        stop_reason=stop_reason, stop_details=extra.get("stop_details"), model="claude-opus-5-5",
        content=[SimpleNamespace(type="text", text=text if text is not None else json.dumps(GOOD))],
        usage=SimpleNamespace(input_tokens=1200, output_tokens=300),
    )


# ------------------------------------------------------------------------ context


def test_context_is_compact_and_evidence_only():
    ctx = ctx_for()
    assert ctx["risk"]["level"] == "critical" and ctx["broken_references"] and ctx["introduced_findings"]
    text = json.dumps(ctx, default=str)
    assert len(text) < 30_000
    assert ctx["diff_excerpts"] and any("charge" in d["diff"] for d in ctx["diff_excerpts"])


def test_send_code_false_removes_source_from_the_context():
    ctx = ctx_for(send_code=False)
    assert "diff_excerpts" not in ctx
    assert all(f["code"] is None for f in ctx["introduced_findings"])


def test_prompt_frames_code_as_untrusted_and_sets_language():
    assert "untrusted" in system_prompt("en") and "Arabic" in system_prompt("ar")
    msg = user_message(ctx_for())
    assert msg.startswith("<analysis>") and "<diff>" in msg and "</diff>" in msg


# ---------------------------------------------------------------------- Anthropic


def test_successful_explanation_uses_structured_output_and_fallbacks():
    client, calls = fake_client(response())
    res = AnthropicExplainer(settings(), client=client).explain(ctx_for(), "en")
    assert res.content.recommendation == "block" and res.input_tokens == 1200 and res.model == "claude-opus-5-5"
    kw = calls[0]
    assert kw["model"] == "claude-opus-5-5" and kw["output_config"]["format"]["type"] == "json_schema"
    assert kw["output_config"]["effort"] == "medium"
    assert kw["fallbacks"] == "default" and kw["betas"] == ["server-side-fallback-2026-07-01"]
    assert "thinking" not in kw and "temperature" not in kw and "top_p" not in kw  # unsupported / unnecessary
    assert kw["messages"][0]["role"] == "user" and "<analysis>" in kw["messages"][0]["content"]


def test_fallbacks_are_skipped_for_models_that_do_not_support_them():
    client, calls = fake_client(response())
    AnthropicExplainer(settings(anthropic_model="claude-haiku-5-5"), client=client).explain(ctx_for(), "en")
    assert "fallbacks" not in calls[0] and "betas" not in calls[0]


def test_fallbacks_can_be_disabled():
    client, calls = fake_client(response())
    AnthropicExplainer(settings(anthropic_use_fallbacks=False), client=client).explain(ctx_for(), "ar")
    assert "fallbacks" not in calls[0]
    assert "Arabic" in calls[0]["system"]


@pytest.mark.parametrize(
    "outcome, needle",
    [
        (response(stop_reason="refusal", stop_details=SimpleNamespace(category="cyber")), "declined"),
        (response(stop_reason="max_tokens"), "cut off"),
        (response(text="not json at all"), "invalid"),
        (response(text=json.dumps({"headline": "x"})), "invalid"),
    ],
)
def test_bad_model_outputs_raise_provider_error(outcome, needle):
    client, _ = fake_client(outcome)
    with pytest.raises(ProviderError, match=needle):
        AnthropicExplainer(settings(), client=client).explain(ctx_for(), "en")


def _status_error(cls, status):
    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    return cls("boom", response=httpx.Response(status, request=req), body=None)


@pytest.mark.parametrize(
    "exc, needle",
    [
        (_status_error(anthropic.AuthenticationError, 401), "key was rejected"),
        (_status_error(anthropic.RateLimitError, 429), "rate limit"),
        (_status_error(anthropic.NotFoundError, 404), "not found"),
        (anthropic.APIConnectionError(request=httpx.Request("POST", "https://x")), "network"),
        (anthropic.APITimeoutError(request=httpx.Request("POST", "https://x")), "timed out"),
    ],
)
def test_sdk_errors_are_translated(exc, needle):
    client, _ = fake_client(exc)
    with pytest.raises(ProviderError, match=needle):
        AnthropicExplainer(settings(), client=client).explain(ctx_for(), "en")


# --------------------------------------------------------------------- the service


def test_service_uses_claude_when_configured():
    client, _ = fake_client(response())
    explainer = AnthropicExplainer(settings(), client=client)
    res = generate_explanation(ctx_for(), "en", settings(), explainer=explainer)
    assert res.provider == "anthropic" and res.note is None and res.output_tokens == 300


def test_service_falls_back_to_offline_with_a_note():
    client, _ = fake_client(_status_error(anthropic.RateLimitError, 429))
    explainer = AnthropicExplainer(settings(), client=client)
    res = generate_explanation(ctx_for(), "en", settings(), explainer=explainer)
    assert res.provider == "offline" and "rate limit" in (res.note or "") and res.content.headline


def test_service_is_offline_without_a_key_or_when_forced():
    assert provider_status(settings(anthropic_api_key=None))["provider"] == "offline"
    assert provider_status(settings(ai_provider="offline"))["provider"] == "offline"
    assert provider_status(settings())["provider"] == "anthropic"
    res = generate_explanation(ctx_for(), "en", settings(anthropic_api_key=None))
    assert res.provider == "offline"


# ----------------------------------------------------------------- offline quality


def test_offline_arabic_plurals_and_content():
    ctx = ctx_for("login-simplification")
    ar = explain_offline(ctx, "ar")
    assert "حرج" in ar.headline and "لا تدمجه" in ar.headline
    assert "مشكلة" in ar.summary or "مشكلات" in ar.summary
    assert all(isinstance(r.title, str) and r.title for r in ar.risks)
    assert ar.recommendation == "block"


def test_offline_low_risk_is_reassuring():
    ctx = ctx_for("safe-cleanup")
    en = explain_offline(ctx, "en")
    assert en.headline.startswith("Looks safe to merge") and "fixes" in en.headline
    assert en.recommendation == "approve" and en.risks == []


def test_offline_formatting_only_says_so():
    en = explain_offline(ctx_for("formatting-only"), "en")
    assert "formatting" in en.summary.lower() and "No behavioural change" in en.what_changed[0]
    ar = explain_offline(ctx_for("formatting-only"), "ar")
    assert "تنسيق" in ar.summary
