"""Focused tests for positive and negated requirement extraction."""
from checklist import build_checklist
from extract import SYSTEM_INSTRUCTION
from fallback import fallback
from models import ModelOutput
from verify import verify


def _by_label_prefix(items, prefix):
    return [item for item in items if item.label.startswith(prefix)]


def test_negated_blog_and_online_payments():
    text = "We do not need a blog or online payments."
    out = fallback(text)
    assert isinstance(out, ModelOutput)

    verified = verify(text, out)
    checklist = build_checklist(verified.items)

    # Blog and online payments must NOT be confirmed features or checklist inclusions.
    features = next(item for item in verified.items if item.label == "Features")
    assert features.status == "missing"
    assert features.quote is None
    assert features.value == "To be confirmed"

    included = [line.text.lower() for line in checklist if line.state == "included"]
    assert not any("blog" in line or "payment" in line for line in included)

    # Explicit exclusion must be preserved as a confirmed constraint with an exact quote.
    exclusions = _by_label_prefix(verified.items, "Excluded:")
    assert len(exclusions) == 1
    excl = exclusions[0]
    assert excl.category == "constraint"
    assert excl.status == "confirmed"
    assert excl.source == "request"
    assert excl.quote == "do not need a blog or online payments"
    assert "blog" in excl.value.lower()
    assert "online payments" in excl.value.lower()


def test_negation_variations_do_not_confirm_features():
    cases = [
        ("No blog or reviews please.", "blog"),
        ("I do not want online payments.", "online payments"),
        ("We don't need login or a newsletter.", "login"),
        ("We don\u2019t want a blog.", "blog"),
        ("Build a website without a blog or online payments.", "online payments"),
        ("Not looking for a chatbot.", "chatbot"),
        ("Blog is not needed.", "blog"),
    ]
    for text, term in cases:
        out = fallback(text)
        verified = verify(text, out)
        features = next(item for item in verified.items if item.label == "Features")
        assert features.status == "missing", f"{text!r} falsely confirmed Features: {features}"

        exclusions = _by_label_prefix(verified.items, "Excluded:")
        assert exclusions, f"{text!r} missing exclusion item"
        assert any(
            item.category == "constraint"
            and item.status == "confirmed"
            and term in item.value.lower()
            and item.quote in text
            for item in exclusions
        ), f"{text!r} did not exclude {term!r}: {exclusions}"


def test_mixed_positive_and_negative_requirements():
    cases = [
        "We do not need a blog or online payments, but we need a contact form.",
        "Build a website without a blog and with a contact form.",
        "No blog, no online payments, just a contact form.",
        "I need a site with a contact form, not a blog.",
    ]
    for text in cases:
        out = fallback(text)
        verified = verify(text, out)
        checklist = build_checklist(verified.items)

        features = next(item for item in verified.items if item.label == "Features")
        assert features.status == "confirmed", f"{text!r} missed positive feature"
        assert "contact form" in features.value.lower()
        assert "blog" not in features.value.lower()
        assert "payment" not in features.value.lower()

        included = [line.text.lower() for line in checklist if line.state == "included"]
        assert any("contact form" in line for line in included)
        assert not any("blog" in line or "payment" in line for line in included)

        exclusions = _by_label_prefix(verified.items, "Excluded:")
        assert any(
            item.category == "constraint"
            and item.status == "confirmed"
            and "blog" in item.value.lower()
            for item in exclusions
        )


def test_positive_statement_still_confirmed():
    text = "Build a website with a blog and online payments."
    out = fallback(text)
    verified = verify(text, out)

    features = next(item for item in verified.items if item.label == "Features")
    assert features.status == "confirmed"
    assert "blog" in features.value.lower()
    assert "online payments" in features.value.lower()
    assert _by_label_prefix(verified.items, "Excluded:") == []


def test_negated_named_page_not_confirmed():
    text = "We need a Home page, without a blog page."
    out = fallback(text)
    verified = verify(text, out)

    pages = next(item for item in verified.items if item.label == "Pages")
    assert pages.status == "confirmed"
    assert "home page" in pages.value.lower()
    assert "blog" not in pages.value.lower()

    features = next(item for item in verified.items if item.label == "Features")
    assert features.status == "missing"

    exclusions = _by_label_prefix(verified.items, "Excluded:")
    assert len(exclusions) == 1
    assert "blog page" in exclusions[0].value.lower()
    assert exclusions[0].quote == "without a blog page"


def test_uncertainty_not_treated_as_exclusion():
    cases = [
        ("I am not sure if I need a blog.", "blog"),
        ("We are unsure whether we need online payments.", "online payments"),
        ("Maybe we need a blog.", "blog"),
    ]
    for text, term in cases:
        out = fallback(text)
        verified = verify(text, out)
        checklist = build_checklist(verified.items)

        assert _by_label_prefix(verified.items, "Excluded:") == []

        features = next(item for item in verified.items if item.label == "Features")
        assert features.status == "missing", f"{text!r} falsely confirmed Features: {features}"

        included = [line.text.lower() for line in checklist if line.state == "included"]
        assert not any(term in line for line in included), f"{text!r} included {term!r}: {included}"

        uncertain = _by_label_prefix(verified.items, "Uncertain:")
        assert len(uncertain) == 1
        assert uncertain[0].status == "unclear"
        assert uncertain[0].value == "To be confirmed"
        assert uncertain[0].source == "request"
        assert uncertain[0].quote in text
        assert term in uncertain[0].label.lower()
        assert uncertain[0].question
        assert 2 <= len(uncertain[0].options) <= 3


def test_mixed_confirmed_and_uncertain_feature():
    text = "We need a contact form, and I am not sure if I need a blog."
    out = fallback(text)
    verified = verify(text, out)
    checklist = build_checklist(verified.items)

    features = next(item for item in verified.items if item.label == "Features")
    assert features.status == "confirmed"
    assert "contact form" in features.value.lower()
    assert "blog" not in features.value.lower()

    included = [line.text.lower() for line in checklist if line.state == "included"]
    assert any("contact form" in line for line in included)
    assert not any("blog" in line for line in included)

    assert _by_label_prefix(verified.items, "Excluded:") == []
    uncertain = _by_label_prefix(verified.items, "Uncertain:")
    assert len(uncertain) == 1
    assert uncertain[0].status == "unclear"
    assert "blog" in uncertain[0].label.lower()
    assert uncertain[0].quote == "not sure if I need a blog"


def test_uncertain_named_page_not_confirmed():
    text = "We need a Home page, maybe we need a blog page."
    out = fallback(text)
    verified = verify(text, out)

    pages = next(item for item in verified.items if item.label == "Pages")
    assert pages.status == "confirmed"
    assert "home page" in pages.value.lower()
    assert "blog" not in pages.value.lower()

    features = next(item for item in verified.items if item.label == "Features")
    assert features.status == "missing"

    uncertain = _by_label_prefix(verified.items, "Uncertain:")
    assert len(uncertain) == 1
    assert uncertain[0].category == "deliverable"
    assert uncertain[0].status == "unclear"
    assert "blog page" in uncertain[0].label.lower()
    assert uncertain[0].quote == "maybe we need a blog page"


def test_extract_system_instruction_covers_negation():
    instr = SYSTEM_INSTRUCTION.lower()
    assert "negation" in instr
    assert "do not need" in instr
    assert "do not want" in instr
    assert "without" in instr
    assert 'category="constraint"' in SYSTEM_INSTRUCTION
    assert "never mark negated" in instr
