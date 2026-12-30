from fastapi.testclient import TestClient

from main import app
from models import Item, ModelOutput
from verify import verify

client = TestClient(app)


def analyze(text):
    return client.post("/api/analyze", json={"text": text})


def test_health():
    assert client.get("/health").json() == {"ok": True}


def test_empty_and_too_long():
    assert analyze("   ").status_code == 400
    assert analyze("a" * 4001).status_code == 413


def test_vague_request():
    items = analyze("Build a modern website quickly").json()["items"]
    unclear = {i["quote"] for i in items if i["status"] == "unclear"}
    assert {"modern", "quickly"} <= unclear
    assert any(i["label"] == "Pages" and i["status"] == "missing" for i in items)


def test_invented_quote_becomes_missing():
    fake = Item(id="x", category="feature", label="Payments", status="confirmed",
                value="Online payments", quote="accept card payments")
    result = verify("Build a website", ModelOutput(summary="s", items=[fake]))
    item = next(i for i in result.items if i.label == "Payments")
    assert (item.status, item.quote, item.value) == ("missing", None, "To be confirmed")


def test_quote_matching_ignores_case_and_spacing():
    real = Item(id="x", category="deliverable", label="Shop", status="confirmed",
                value="Online shop", quote="online shop")
    result = verify("I need an Online   Shop.", ModelOutput(summary="s", items=[real]))
    assert next(i for i in result.items if i.label == "Shop").quote == "Online   Shop"


def test_named_feature_covers_features_topic():
    form = Item(id="x", category="feature", label="Enquiry form", status="confirmed",
                value="Enquiry form", quote="enquiry form")
    result = verify("Include an enquiry form", ModelOutput(summary="s", items=[form]))
    assert not any(i.label == "Features" for i in result.items)
