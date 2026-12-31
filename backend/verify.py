"""Code-side rules: nothing is shown as confirmed or unclear without a real quote."""
import re

from models import Item, ModelOutput

TBC = "To be confirmed"

VAGUE_WORDS = ["modern", "simple", "quickly", "soon", "asap", "nice",
               "professional", "user-friendly"]

# label, category, priority, words that show the topic is already covered, question
REQUIRED = [
    ("Pages", "deliverable", 1, ("page", "screen"), "Which pages do you need?"),
    ("Features", "feature", 1, ("feature", "function"), "What must people be able to do on it?"),
    ("Content", "responsibility", 2, ("content", "text", "image", "photo"), "Who will provide the text and images?"),
    ("Deadline", "date", 1, ("deadline", "date", "timeline"), "When must it be ready?"),
    ("Definition of done", "constraint", 2, ("done", "acceptance", "success"), "How will we know the work is finished?"),
]

_QUOTES = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"'})


def find_quote(text: str, quote: str | None) -> str | None:
    """Return the exact words from text that match quote, or None."""
    if not quote or not quote.strip():
        return None
    haystack = text.translate(_QUOTES)  # same length, so positions still line up
    words = quote.translate(_QUOTES).split()
    pattern = r"\s+".join(re.escape(w) for w in words)
    if words[0][0].isalnum():
        pattern = r"(?<!\w)" + pattern
    if words[-1][-1].isalnum():
        pattern += r"(?!\w)"
    match = re.search(pattern, haystack, re.IGNORECASE)
    bare = quote.translate(_QUOTES).strip()
    if not match and len(bare) > 2 and bare[0] == bare[-1] and bare[0] in chr(34) + chr(39):
        return find_quote(text, bare[1:-1])  # the model added quote marks
    return text[match.start():match.end()] if match else None


def _check(text: str, item: Item) -> Item:
    quote = None if item.status == "missing" else find_quote(text, item.quote)
    status = item.status if quote else "missing"
    return item.model_copy(update={
        "status": status,
        "quote": quote,
        "source": "request" if quote else None,
        "value": item.value if status == "confirmed" else TBC,
        "selected_option": None,  # only the user can choose
    })


def verify(text: str, out: ModelOutput) -> ModelOutput:
    items = [_check(text, i) for i in out.items]

    # Vague words the model did not flag
    for word in VAGUE_WORDS:
        found = find_quote(text, word)
        flagged = any(i.status == "unclear" and find_quote(i.quote or "", word) for i in items)
        if found and not flagged:
            items.append(Item(
                id="", category="constraint", label=f'Meaning of "{found}"',
                status="unclear", value=TBC, quote=found, source="request",
                question=f'What do you mean by "{found}"?'))

    # Topics nobody mentioned
    covered = " ".join(f"{i.label} {i.quote or ''}" for i in items).lower()
    for label, category, priority, keywords, question in REQUIRED:
        # any listed feature covers "Features", whatever its label (e.g. "Enquiry form")
        has_feature = category == "feature" and any(i.category == "feature" for i in items)
        if not has_feature and not any(re.search(rf"\b{k}", covered) for k in keywords):
            items.append(Item(
                id="", category=category, label=label, status="missing",
                value=TBC, question=question, priority=priority))

    items.sort(key=lambda i: i.priority)
    items = [i.model_copy(update={"id": f"i{n}"}) for n, i in enumerate(items, 1)]
    return ModelOutput(summary=out.summary, items=items)
