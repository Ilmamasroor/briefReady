import json

import httpx

import extract_groq as groq
import main
from models import ModelOutput


def reply(status, content):
    body = {"choices": [{"message": {"content": content}}]}
    return lambda *a, **k: httpx.Response(status, json=body)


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
