import json
import sys
import types
from unittest.mock import patch

import httpx
import pytest

import extract as gemini
import extract_groq as groq
import main
from models import Item, ModelOutput


def reply(status, content):
    body = {"choices": [{"message": {"content": content}}]}
    return lambda *a, **k: httpx.Response(status, json=body)


class _FakeAPIError(Exception):
    def __init__(self, code, message="api error"):
        super().__init__(f"{code} {message}")
        self.code = code


class _FakeHttpRetryOptions:
    def __init__(self, **kwargs):
        self.attempts = kwargs.get("attempts")


class _FakeHttpOptions:
    def __init__(self, **kwargs):
        self.timeout = kwargs.get("timeout")
        self.retry_options = kwargs.get("retry_options")


def _make_fake_google(response_text=None, raise_exc=None, side_effects=None):
    captured = {"calls": 0}

    class FakeConfig:
        model_fields = {"response_json_schema": None}

        def __init__(self, **kwargs):
            captured["config"] = kwargs

    class FakeModels:
        def generate_content(self, model, contents, config):
            captured["calls"] += 1
            if side_effects is not None:
                effect = side_effects[captured["calls"] - 1]
                if isinstance(effect, BaseException):
                    raise effect
                return types.SimpleNamespace(text=effect)
            if raise_exc is not None:
                raise raise_exc
            return types.SimpleNamespace(text=response_text)

    class FakeClient:
        def __init__(self, api_key, http_options=None):
            captured["api_key"] = api_key
            captured["http_options"] = http_options
            self.models = FakeModels()

    fake_genai = types.ModuleType("google.genai")
    fake_genai.Client = FakeClient
    fake_types = types.ModuleType("google.genai.types")
    fake_types.GenerateContentConfig = FakeConfig
    fake_types.HttpOptions = _FakeHttpOptions
    fake_types.HttpRetryOptions = _FakeHttpRetryOptions
    fake_genai.types = fake_types
    fake_google = types.ModuleType("google")
    fake_google.genai = fake_genai

    return {
        "google": fake_google,
        "google.genai": fake_genai,
        "google.genai.types": fake_types,
    }, captured


def _valid_gemini_json():
    item = Item(id="i1", category="deliverable", label="Pages", status="missing", value="To be confirmed")
    return ModelOutput(summary="s", items=[item]).model_dump_json()


def test_groq_reply_is_parsed(monkeypatch):
    item = {"id": "a", "category": "feature", "label": "Blog", "status": "missing", "value": "x", "quote": "x"}
    monkeypatch.setenv("GROQ_API_KEY", "test")
    monkeypatch.setattr(httpx, "post", reply(200, json.dumps({"summary": "s", "items": [item]})))
    assert groq.extract_groq("Build a site").items[0].quote is None


def test_order_and_backup(monkeypatch):
    calls = []

    def bad(text):
        calls.append("groq")
        raise RuntimeError("down")

    def good(text):
        calls.append("gemini")
        return ModelOutput(summary="s", items=[])

    monkeypatch.setattr(main, "extract_groq", bad)
    monkeypatch.setattr(main, "extract", good)
    monkeypatch.setenv("AI_PROVIDER", "groq")
    assert main._analyse("hello")[1] == "ai" and calls == ["groq", "gemini"]


def test_both_down_uses_fallback(monkeypatch):
    def bad(text):
        raise RuntimeError("down")

    monkeypatch.setattr(main, "extract_groq", bad)
    monkeypatch.setattr(main, "extract", bad)
    assert main._analyse("Build a website")[1] == "fallback"


def test_empty_groq_reply_is_rejected(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test")
    monkeypatch.setattr(httpx, "post", reply(200, json.dumps({"summary": "s", "items": []})))
    try:
        groq.extract_groq("Build a site")
    except RuntimeError:
        return
    raise AssertionError("empty items were accepted")


def test_gemini_timeout_and_sdk_retry_disabled(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    modules, captured = _make_fake_google(response_text=_valid_gemini_json())
    with patch.dict(sys.modules, modules):
        result = gemini.extract("Build a website")

    assert len(result.items) == 1
    assert captured["http_options"].timeout == gemini.REQUEST_TIMEOUT_MS == 20_000
    assert captured["http_options"].retry_options.attempts == 1
    assert captured["calls"] == 1


@pytest.mark.parametrize(
    "transient_exc",
    [
        _FakeAPIError(429, "RATE_LIMIT"),
        _FakeAPIError(503, "UNAVAILABLE"),
        TimeoutError("timed out"),
        ConnectionError("network reset"),
        httpx.ConnectTimeout("connect timed out"),
    ],
)
def test_gemini_retries_transient_error_once_with_1s_delay(monkeypatch, transient_exc):
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    modules, captured = _make_fake_google(side_effects=[transient_exc, _valid_gemini_json()])
    with patch.dict(sys.modules, modules), patch("extract.time.sleep") as mock_sleep:
        result = gemini.extract("Build a website")

    assert len(result.items) == 1
    assert captured["calls"] == 2
    assert [call.args[0] for call in mock_sleep.call_args_list] == [1.0]


@pytest.mark.parametrize(
    "transient_exc",
    [
        _FakeAPIError(429, "RATE_LIMIT"),
        _FakeAPIError(503, "UNAVAILABLE"),
        TimeoutError("timed out"),
    ],
)
def test_gemini_exhausts_two_attempts_and_raises_extraction_error(monkeypatch, transient_exc):
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    modules, captured = _make_fake_google(raise_exc=transient_exc)
    with patch.dict(sys.modules, modules), patch("extract.time.sleep") as mock_sleep:
        with pytest.raises(gemini.ExtractionError, match="API request failed"):
            gemini.extract("Build a website")

    assert captured["calls"] == 2
    assert [call.args[0] for call in mock_sleep.call_args_list] == [1.0]


@pytest.mark.parametrize(
    "non_retryable_exc",
    [
        _FakeAPIError(400, "INVALID_ARGUMENT"),
        _FakeAPIError(401, "UNAUTHENTICATED"),
        _FakeAPIError(403, "PERMISSION_DENIED"),
        _FakeAPIError(404, "NOT_FOUND"),
        _FakeAPIError(500, "INTERNAL"),
    ],
)
def test_gemini_does_not_retry_non_retryable_errors(monkeypatch, non_retryable_exc):
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    modules, captured = _make_fake_google(raise_exc=non_retryable_exc)
    with patch.dict(sys.modules, modules), patch("extract.time.sleep") as mock_sleep:
        with pytest.raises(gemini.ExtractionError, match="API request failed"):
            gemini.extract("Build a website")

    assert captured["calls"] == 1
    mock_sleep.assert_not_called()


@pytest.mark.parametrize(
    "bad_payload",
    [
        "{not json",
        json.dumps({"summary": "s", "items": [{"id": "missing_fields"}]}),
    ],
)
def test_gemini_does_not_retry_invalid_json_or_schema(monkeypatch, bad_payload):
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    modules, captured = _make_fake_google(response_text=bad_payload)
    with patch.dict(sys.modules, modules), patch("extract.time.sleep") as mock_sleep:
        with pytest.raises(gemini.ExtractionError, match="Invalid Gemini structured output"):
            gemini.extract("Build a website")

    assert captured["calls"] == 1
    mock_sleep.assert_not_called()


def test_empty_gemini_reply_is_rejected(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    modules, captured = _make_fake_google(response_text=json.dumps({"summary": "s", "items": []}))
    with patch.dict(sys.modules, modules), patch("extract.time.sleep") as mock_sleep:
        with pytest.raises(gemini.ExtractionError, match="no items"):
            gemini.extract("Build a website")

    assert captured["calls"] == 1
    mock_sleep.assert_not_called()


def test_empty_gemini_result_continues_provider_chain(monkeypatch):
    calls = []
    valid_item = Item(
        id="g1", category="deliverable", label="Pages", status="missing", value="To be confirmed"
    )

    def fake_groq(text):
        calls.append("groq")
        return ModelOutput(summary="from groq", items=[valid_item])

    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setattr(main, "extract_groq", fake_groq)

    modules, captured = _make_fake_google(response_text=json.dumps({"summary": "s", "items": []}))
    with patch.dict(sys.modules, modules):
        output, mode = main._analyse("Build a website")

    assert captured["calls"] == 1
    assert calls == ["groq"]
    assert mode == "ai"
    assert output.summary == "from groq"
    assert len(output.items) == 1

    # When Groq also fails after an empty Gemini response, fallback handles it.
    def groq_down(text):
        raise RuntimeError("groq down")

    monkeypatch.setattr(main, "extract_groq", groq_down)
    with patch.dict(sys.modules, modules):
        fb_output, fb_mode = main._analyse("Build a website")

    assert fb_mode == "fallback"
    assert len(fb_output.items) > 0
