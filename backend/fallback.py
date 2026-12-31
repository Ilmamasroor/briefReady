"""Rule-based fallback extraction for BriefReady.

Produces a validated ModelOutput when Gemini is unavailable, unconfigured, or
fails. Uses only deterministic pattern matching against the client request and
never invents requirements.
"""
from __future__ import annotations

import re

from models import Item, ModelOutput, Option

TBD = "To be confirmed"

# Exact vague-word list from the BriefReady technical specification.
VAGUE_WORDS: tuple[str, ...] = (
    "modern",
    "simple",
    "quickly",
    "soon",
    "ASAP",
    "nice",
    "professional",
    "user-friendly",
)

# Subset of VAGUE_WORDS that specifically express unclear timing/deadlines.
_DEADLINE_VAGUE_WORDS: frozenset[str] = frozenset({"quickly", "soon", "asap"})

_VAGUE_WORD_PATTERNS: dict[str, re.Pattern[str]] = {
    word: re.compile(rf"(?<!\w){re.escape(word)}(?!\w)", re.IGNORECASE)
    for word in VAGUE_WORDS
}

_NUMBER_WORDS = (
    r"one|two|three|four|five|six|seven|eight|nine|ten|"
    r"eleven|twelve|fifteen|twenty"
)

_PAGES_COUNT_PATTERN = re.compile(
    rf"\b(?:\d+|{_NUMBER_WORDS})[-\s]+pages?\b",
    re.IGNORECASE,
)

_NAMED_PAGE_NAMES = (
    r"home|about(?:\s+us)?|services?|products?|pricing|portfolio|gallery|"
    r"blog|faq|contact(?:\s+us)?|shop|store|cart|checkout|landing|terms|privacy"
)

_SINGLE_NAMED_PAGE_PATTERN = re.compile(
    rf"\b(?:{_NAMED_PAGE_NAMES})\s+page\b",
    re.IGNORECASE,
)

# Excludes feature-only words like "store"/"cart"/"shop"/"checkout" unless
# followed by "page" (handled by _SINGLE_NAMED_PAGE_PATTERN).
_LIST_PAGE_NAMES = (
    r"home|about(?:\s+us)?|services?|products?|pricing|portfolio|gallery|"
    r"blog|faq|contact(?:\s+us)?|landing|terms|privacy"
)

_PAGE_LIST_PATTERN = re.compile(
    rf"\b(?:{_LIST_PAGE_NAMES})(?:\s*(?:,|/|&|\band\b)\s*(?:{_LIST_PAGE_NAMES}))+\b",
    re.IGNORECASE,
)

_FEATURES_PATTERN = re.compile(
    r"\b(?:"
    r"(?:a\s+)?contact\s+form|enquir(?:y|ies)\s+form|inquir(?:y|ies)\s+form|"
    r"lead\s+form|quote\s+form|online\s+store|e-?commerce|"
    r"shopping\s+cart|cart|checkout|payment\s+gateway|(?:online\s+)?payments?|"
    r"upi|stripe|razorpay|paypal|"
    r"sign[-\s]?up|log[-\s]?in|auth(?:entication)?|user\s+accounts?|"
    r"booking|appointments?|calendar|search|filters?|blog|gallery|"
    r"newsletter|live\s+chat|chatbot|chat|whatsapp(?:\s+button|\s+integration)?|"
    r"admin\s+panel|admin\s+dashboard|dashboard|analytics|cms|"
    r"multilingual|dark\s+mode|reviews?|notifications?|google\s+maps|"
    r"catalog(?:ue)?|inventory|wishlist|order\s+tracking|forms?"
    r")\b",
    re.IGNORECASE,
)

# Negation trigger phrases (supports ASCII ' and curly ’ apostrophes).
_NEGATION_TRIGGER_PATTERN = re.compile(
    r"\b(?:"
    r"(?:do|does|did|will|would|should|can|could)\s+not\s+"
    r"(?:need|want|require|include|add|build|have)|"
    r"(?:don|doesn|didn|won|wouldn|shouldn|can|couldn)['\u2019]t\s+"
    r"(?:need|want|require|include|add|build|have)|"
    r"no\s+need\s+(?:for|of)|"
    r"not\s+(?:looking\s+for|needing|wanting|requiring|including)|"
    r"without|exclude|excluding|skip|"
    r"no|not(?!\s+(?:sure|certain|decided|clear)\b)"
    r")\b",
    re.IGNORECASE,
)

_NEGATION_END_PATTERN = re.compile(
    r"[.!?;:\n]|"
    r"(?:,\s*|\s+)(?:"
    r"but|however|although|though|except|instead|just|only|with|"
    r"(?:we|i|you|they|it)\s+(?:need|want|require|do\s+need|do\s+want|prefer|"
    r"would\s+like|['\u2019]d\s+like|also\s+need|also\s+want|have|"
    r"will\s+provide)|"
    r"(?:include|add|build|create|keep)\b"
    r")",
    re.IGNORECASE,
)

_TRAILING_NEGATION_PATTERN = re.compile(
    r"\b(?P<target>[^.!?;,\n]+?)\s+(?:is|are)\s+not\s+"
    r"(?:needed|required|wanted|included)\b",
    re.IGNORECASE,
)

_UNCERTAINTY_TRIGGER_PATTERN = re.compile(
    r"\b(?:"
    r"not\s+(?:sure|certain|decided|clear)(?:\s+(?:if|whether|about|on))?|"
    r"unsure(?:\s+(?:if|whether|about|on))?|"
    r"uncertain(?:\s+(?:if|whether|about|on))?|"
    r"undecided(?:\s+(?:if|whether|about|on))?|"
    r"maybe|perhaps|possibly|"
    r"(?:might|may)\s+(?:need|want|add|include)|"
    r"considering(?:\s+(?:adding|including))?|"
    r"thinking\s+(?:about|of)(?:\s+(?:adding|including))?"
    r")\b",
    re.IGNORECASE,
)

_UNCERTAINTY_END_PATTERN = re.compile(
    r"[.!?;:\n]|"
    r"(?:,\s*|\s+)(?:"
    r"but|however|although|though|except|instead|definitely|certainly|"
    r"(?:we|i|you|they|it)\s+(?:do\s+need|do\s+want|really\s+need|"
    r"definitely\s+need|also\s+need|already\s+have|will\s+provide)"
    r")|"
    r",\s+(?:and\s+)?(?:we|i)\s+(?:need|want|require)",
    re.IGNORECASE,
)

_CONTENT_ASSET_PATTERN = re.compile(
    r"\b(?:"
    r"copywriting|copy|text|content|images?|photos?|photography|pictures?|"
    r"videos?|logo|branding|brand\s+kit|assets?|product\s+descriptions?|"
    r"product\s+photos?|write[-\s]?ups?|articles?"
    r")\b",
    re.IGNORECASE,
)

_CONTENT_OWNERSHIP_PATTERN = re.compile(
    r"\b(?:"
    r"i\s+(?:will|can|'ll)\s+(?:provide|send|share|supply)|"
    r"we\s+(?:will|can|'ll)\s+(?:provide|send|share|supply)|"
    r"client\s+(?:will|to)\s+(?:provide|send|share|supply)|"
    r"you\s+(?:will|can|should|'ll)\s+(?:write|create|provide|design|source)|"
    r"(?:i|we)\s+(?:already\s+)?have|our\s+(?:own\s+)?(?:copy|text|content|images?|photos?|logo|branding|assets?)|"
    r"my\s+(?:own\s+)?(?:copy|text|content|images?|photos?|logo|branding|assets?)|"
    r"ready\s+(?:copy|text|content|images?|photos?|logo)"
    r")\b",
    re.IGNORECASE,
)

_MONTHS = (
    r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?"
)

_DEADLINE_CONCRETE_PATTERN = re.compile(
    rf"\b(?:"
    rf"(?:within|in|over|by)?\s*(?:\d+|{_NUMBER_WORDS})\s+(?:business\s+|working\s+)?(?:days?|weeks?|months?)|"
    rf"\d{{1,2}}\s+(?:{_MONTHS})(?:\s*,?\s*\d{{4}})?|"
    rf"(?:{_MONTHS})\s+\d{{1,2}}(?:st|nd|rd|th)?(?:\s*,?\s*\d{{4}})?|"
    rf"\d{{4}}-\d{{2}}-\d{{2}}|"
    rf"\d{{1,2}}/\d{{1,2}}(?:/\d{{2,4}})?|"
    rf"(?:by|before|on|next)\s+(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|week|month|quarter|weekend|end\s+of\s+(?:the\s+)?(?:week|month|year)|q[1-4])"
    r")\b",
    re.IGNORECASE,
)

_DEADLINE_PHRASE_PATTERN = re.compile(
    r"\b(?:deadline|due\s+date|launch\s+date|go[-\s]?live|deliver\s+by|target\s+date)\b",
    re.IGNORECASE,
)

_DONE_PATTERN = re.compile(
    r"\b(?:"
    r"definition\s+of\s+done|acceptance\s+criteria|done\s+when|complete\s+when|"
    r"ready\s+when|deployed?|live\s+on|hosted\s+on|launched|pushed\s+to|"
    r"handed\s+over|hand[-\s]?off|hand[-\s]?over|staging|production|"
    r"mobile[-\s]?responsive|responsive|tested|cross[-\s]?browser|"
    r"client\s+approval|sign[-\s]?off|approved|seo[-\s]?ready|wcag|accessible"
    r")\b",
    re.IGNORECASE,
)

_MAX_SPAN_QUOTE_LEN = 140


def _validate_request(request_text: str) -> str:
    """Validate client input consistently with the API's HTTP 400 rule."""
    if not isinstance(request_text, str) or not request_text.strip():
        raise ValueError("Request text must not be empty.")
    return request_text


def _span_quote(text: str, matches: list[re.Match[str]]) -> str:
    """Return an exact verbatim substring from text covering matches."""
    first = matches[0]
    last = matches[-1]
    if last.end() - first.start() <= _MAX_SPAN_QUOTE_LEN:
        start, end = first.start(), last.end()
        quote = text[start:end]
        # Include immediately following closing parenthesis when a span starts
        # inside or covers an opening parenthesis (e.g. "five pages (Home, ...)").
        while end < len(text) and text[end] == ")" and quote.count("(") > quote.count(")"):
            end += 1
            quote = text[start:end]
        return quote.strip()
    return text[first.start() : first.end()]


def _overlaps_any(match: re.Match[str], spans: list[tuple[int, int]]) -> bool:
    """Return True if match overlaps any (start, end) character span."""
    return any(not (match.end() <= start or match.start() >= end) for start, end in spans)


def _find_negated_spans(text: str) -> list[tuple[int, int]]:
    """Find (start, end) spans in text covered by explicit negation phrases."""
    spans: list[tuple[int, int]] = [
        match.span() for match in _TRAILING_NEGATION_PATTERN.finditer(text)
    ]

    triggers = [
        trigger
        for trigger in _NEGATION_TRIGGER_PATTERN.finditer(text)
        if not _overlaps_any(trigger, spans)
    ]

    for idx, trigger in enumerate(triggers):
        search_start = trigger.end()
        # Cap search at the start of the next negation trigger so consecutive
        # clauses like "No blog, no payments" stay cleanly separated.
        search_end = triggers[idx + 1].start() if idx + 1 < len(triggers) else len(text)
        boundary = _NEGATION_END_PATTERN.search(text, search_start, search_end)
        end = boundary.start() if boundary else search_end
        # Trim trailing whitespace and punctuation (commas, dashes, etc.).
        while end > trigger.start() and text[end - 1] in " \t\r\n,;-–—":
            end -= 1
        if end > trigger.end():
            spans.append((trigger.start(), end))

    spans.sort(key=lambda pair: pair[0])
    return spans


def _find_uncertain_spans(
    text: str,
    negated_spans: list[tuple[int, int]] | None = None,
) -> list[tuple[int, int]]:
    """Find (start, end) spans in text expressing uncertain requirements."""
    negated = negated_spans or []
    triggers = [
        trigger
        for trigger in _UNCERTAINTY_TRIGGER_PATTERN.finditer(text)
        if not _overlaps_any(trigger, negated)
    ]
    spans: list[tuple[int, int]] = []

    for idx, trigger in enumerate(triggers):
        search_start = trigger.end()
        search_end = triggers[idx + 1].start() if idx + 1 < len(triggers) else len(text)
        boundary = _UNCERTAINTY_END_PATTERN.search(text, search_start, search_end)
        end = boundary.start() if boundary else search_end
        while end > trigger.start() and text[end - 1] in " \t\r\n,;-–—":
            end -= 1
        if end > trigger.end():
            spans.append((trigger.start(), end))

    spans.sort(key=lambda pair: pair[0])
    return spans


def _extract_uncertain_items(
    text: str,
    uncertain_spans: list[tuple[int, int]],
    page_spans: list[tuple[int, int]],
) -> list[Item]:
    """Build unclear items for tentatively mentioned features or named pages."""
    items: list[Item] = []
    for start, end in uncertain_spans:
        span_text = text[start:end]
        uncertain_pages: list[str] = []
        uncertain_features: list[str] = []
        seen: set[str] = set()

        for pattern, bucket in (
            (_SINGLE_NAMED_PAGE_PATTERN, uncertain_pages),
            (_FEATURES_PATTERN, uncertain_features),
        ):
            for match in pattern.finditer(text, start, end):
                if pattern is _FEATURES_PATTERN and _overlaps_any(match, page_spans):
                    continue
                cleaned = re.sub(
                    r"^(?:a|an)\s+", "", match.group(0).strip(), flags=re.IGNORECASE
                )
                key = cleaned.lower()
                if cleaned and key not in seen:
                    seen.add(key)
                    bucket.append(cleaned)

        all_names = uncertain_pages + uncertain_features
        if not all_names:
            continue

        joined = ", ".join(all_names)
        category = "deliverable" if uncertain_pages and not uncertain_features else "feature"
        items.append(
            Item(
                id=f"item_uncertain_{len(items) + 1}",
                category=category,
                label=f"Uncertain: {joined}",
                status="unclear",
                value=TBD,
                quote=span_text,
                source="request",
                question=f"Should we include {joined} in the first release?",
                options=[
                    Option(
                        id="a",
                        label="Include in launch",
                        explanation=f"Build {joined} as part of the initial scope.",
                        adds=[joined],
                        defers=[],
                    ),
                    Option(
                        id="b",
                        label="Defer to phase 2",
                        explanation=f"Launch without {joined} first and add it later.",
                        adds=[],
                        defers=[joined],
                    ),
                    Option(
                        id="c",
                        label="Skip completely",
                        explanation=f"Leave {joined} out of scope for now.",
                        adds=[],
                        defers=[],
                    ),
                ],
                priority=2,
            )
        )
    return items


def _extract_exclusion_items(
    text: str,
    negated_spans: list[tuple[int, int]],
    page_spans: list[tuple[int, int]],
) -> list[Item]:
    """Build confirmed constraint items for explicitly excluded features/pages."""
    items: list[Item] = []
    for start, end in negated_spans:
        span_text = text[start:end]
        excluded_names: list[str] = []
        seen: set[str] = set()

        for pattern in (_SINGLE_NAMED_PAGE_PATTERN, _FEATURES_PATTERN):
            for match in pattern.finditer(text, start, end):
                # Skip a bare feature name if it belongs to a named page
                # (e.g., "gallery" inside "gallery page") inside this same span.
                if pattern is _FEATURES_PATTERN and _overlaps_any(match, page_spans):
                    continue
                cleaned = re.sub(r"^(?:a|an)\s+", "", match.group(0).strip(), flags=re.IGNORECASE)
                key = cleaned.lower()
                if cleaned and key not in seen:
                    seen.add(key)
                    excluded_names.append(cleaned)

        if not excluded_names:
            continue

        joined = ", ".join(excluded_names)
        items.append(
            Item(
                id=f"item_exclusion_{len(items) + 1}",
                category="constraint",
                label=f"Excluded: {joined}",
                status="confirmed",
                value=f"Not required: {joined}",
                quote=span_text,
                source="request",
                question=None,
                options=[],
                priority=3,
            )
        )
    return items


def _unique_values(matches: list[re.Match[str]]) -> list[str]:
    """Deduplicate matched texts while preserving order and original casing."""
    seen: set[str] = set()
    values: list[str] = []
    for match in matches:
        raw = match.group(0).strip()
        key = raw.lower()
        if raw and key not in seen:
            seen.add(key)
            values.append(raw)
    return values


def _detect_vague_words(text: str) -> list[tuple[str, str]]:
    """Return (canonical_word, exact_quote) pairs for vague words found in text."""
    found: list[tuple[str, str]] = []
    for word, pattern in _VAGUE_WORD_PATTERNS.items():
        match = pattern.search(text)
        if match:
            found.append((word, text[match.start() : match.end()]))
    return found


def _core_options(item_key: str) -> list[Option]:
    """Fixed plain-English clarification options for each core scope check."""
    options_map: dict[str, list[Option]] = {
        "pages": [
            Option(
                id="a",
                label="Single landing page",
                explanation="All key information sits on one scrolling page.",
                adds=["Single landing page layout"],
                defers=["Multi-page navigation"],
            ),
            Option(
                id="b",
                label="Standard 3–5 pages",
                explanation="Covers essentials such as Home, About, Services, and Contact.",
                adds=["3–5 core pages", "Top navigation menu"],
                defers=["Blog or extra landing pages"],
            ),
            Option(
                id="c",
                label="Custom page list",
                explanation="We lock down an exact page count after reviewing your sitemap.",
                adds=["Agreed sitemap and page list"],
                defers=[],
            ),
        ],
        "features": [
            Option(
                id="a",
                label="Static info only",
                explanation="No forms, accounts, or interactive tools in the first release.",
                adds=["Informational sections only"],
                defers=["Interactive forms and integrations"],
            ),
            Option(
                id="b",
                label="Basic contact form",
                explanation="Visitors can submit enquiries directly from the site.",
                adds=["Contact form with email delivery"],
                defers=["Payments, accounts, or booking tools"],
            ),
            Option(
                id="c",
                label="Full interactive scope",
                explanation="Includes store, booking, login, or third-party integrations as listed.",
                adds=["Confirmed interactive feature list"],
                defers=[],
            ),
        ],
        "content": [
            Option(
                id="a",
                label="Client provides all",
                explanation="You supply final text, images, and logo before build starts.",
                adds=["Client-supplied copy and media"],
                defers=["Copywriting and stock sourcing"],
            ),
            Option(
                id="b",
                label="Shared effort",
                explanation="You send key facts and logo; we polish copy and pick stock visuals.",
                adds=["Light copy editing and stock images"],
                defers=["Custom photography"],
            ),
            Option(
                id="c",
                label="Created by team",
                explanation="We draft the text and source or create visuals for your approval.",
                adds=["Full copywriting and visual sourcing"],
                defers=[],
            ),
        ],
        "deadline": [
            Option(
                id="a",
                label="1–2 weeks",
                explanation="Fast launch suited to a small, focused scope with ready content.",
                adds=["Fast-track delivery schedule"],
                defers=["Complex features and extra revisions"],
            ),
            Option(
                id="b",
                label="3–4 weeks",
                explanation="Balanced timeline allowing design review, build, and QA.",
                adds=["Standard review and QA milestones"],
                defers=[],
            ),
            Option(
                id="c",
                label="Flexible / exact date",
                explanation="We set a firm calendar date once scope and content are confirmed.",
                adds=["Confirmed target launch date"],
                defers=[],
            ),
        ],
        "definition_of_done": [
            Option(
                id="a",
                label="Live on domain",
                explanation="Complete once deployed to your live domain and mobile-checked.",
                adds=["Production deployment", "Basic mobile check"],
                defers=["Post-launch training and maintenance"],
            ),
            Option(
                id="b",
                label="Reviewed and approved",
                explanation="Complete after staging review, agreed fixes, and written sign-off.",
                adds=["Staging review", "Client sign-off", "Agreed fixes"],
                defers=["Ongoing support retainer"],
            ),
            Option(
                id="c",
                label="Launched with handover",
                explanation="Live site plus admin access, basic guide, and cross-browser QA.",
                adds=["Live launch", "Cross-browser QA", "Handover guide"],
                defers=[],
            ),
        ],
    }
    return options_map[item_key]


def _vague_word_item(index: int, word: str, exact_quote: str) -> Item:
    """Create an unclear Item for a non-deadline vague word."""
    lower = word.lower()
    if lower == "modern":
        question = "What does 'modern' mean visually for this project?"
        options = [
            Option(
                id="a",
                label="Minimal and clean",
                explanation="Lots of whitespace, crisp typography, and muted colours.",
                adds=["Minimal visual style direction"],
                defers=["Heavy animations"],
            ),
            Option(
                id="b",
                label="Bold and expressive",
                explanation="Strong colours, large headlines, and subtle scroll motion.",
                adds=["Bold visual style direction", "Light animations"],
                defers=[],
            ),
            Option(
                id="c",
                label="Match reference sites",
                explanation="Follow 2–3 example websites you like.",
                adds=["Client-supplied design references"],
                defers=[],
            ),
        ]
    elif lower == "simple":
        question = "What should stay simple — the layout, the feature set, or both?"
        options = [
            Option(
                id="a",
                label="Core essentials only",
                explanation="Keep only must-have features for the first launch.",
                adds=["MVP scope focus"],
                defers=["Advanced or optional features"],
            ),
            Option(
                id="b",
                label="Simple layout, full features",
                explanation="Clean UI while still delivering all requested functionality.",
                adds=["Clean UI with full agreed features"],
                defers=[],
            ),
            Option(
                id="c",
                label="Easy to self-manage",
                explanation="Focus on simple content editing after launch.",
                adds=["Straightforward editing workflow"],
                defers=["Custom complex widgets"],
            ),
        ]
    elif lower == "user-friendly":
        question = "Which usability standards matter most for 'user-friendly'?"
        options = [
            Option(
                id="a",
                label="Mobile-first navigation",
                explanation="Easy menus, readable text, and tap-friendly buttons on phones.",
                adds=["Mobile usability checks"],
                defers=["Formal accessibility audit"],
            ),
            Option(
                id="b",
                label="Fast checkout or enquiry",
                explanation="Keep key actions to as few steps as possible.",
                adds=["Streamlined primary user flow"],
                defers=[],
            ),
            Option(
                id="c",
                label="Accessibility baseline",
                explanation="Good colour contrast, keyboard support, and clear labels.",
                adds=["Basic accessibility checks"],
                defers=["Full WCAG certification"],
            ),
        ]
    else:
        question = f"What specific criteria should define '{exact_quote}'?"
        options = [
            Option(
                id="a",
                label="Follow brand guidelines",
                explanation="Use your existing colours, fonts, and tone as the benchmark.",
                adds=["Brand-aligned styling"],
                defers=[],
            ),
            Option(
                id="b",
                label="Share reference examples",
                explanation="Provide 2–3 examples showing the standard you expect.",
                adds=["Reference-based quality benchmark"],
                defers=[],
            ),
            Option(
                id="c",
                label="Confirm during design review",
                explanation="Align on specifics during the first wireframe or mockup check.",
                adds=["Design review checkpoint"],
                defers=[],
            ),
        ]

    return Item(
        id=f"item_vague_{index}",
        category="constraint",
        label=f"Clarity on '{exact_quote}'",
        status="unclear",
        value=TBD,
        quote=exact_quote,
        source="request",
        question=question,
        options=options,
        priority=2,
    )


def _check_pages(text: str, negated_spans: list[tuple[int, int]] | None = None) -> Item:
    negated = negated_spans or []
    count_matches = [
        m for m in _PAGES_COUNT_PATTERN.finditer(text) if not _overlaps_any(m, negated)
    ]
    named_single_matches = [
        m for m in _SINGLE_NAMED_PAGE_PATTERN.finditer(text) if not _overlaps_any(m, negated)
    ]
    page_list_matches = [
        m for m in _PAGE_LIST_PATTERN.finditer(text) if not _overlaps_any(m, negated)
    ]

    if count_matches:
        all_matches = sorted(
            count_matches + page_list_matches + named_single_matches,
            key=lambda m: m.start(),
        )
        return Item(
            id="item_pages",
            category="deliverable",
            label="Pages",
            status="confirmed",
            value=", ".join(_unique_values(all_matches)),
            quote=_span_quote(text, all_matches),
            source="request",
            priority=1,
        )

    if named_single_matches or page_list_matches:
        matches = sorted(
            named_single_matches + page_list_matches,
            key=lambda m: m.start(),
        )
        return Item(
            id="item_pages",
            category="deliverable",
            label="Pages",
            status="confirmed",
            value=", ".join(_unique_values(matches)),
            quote=_span_quote(text, matches),
            source="request",
            priority=1,
        )

    return Item(
        id="item_pages",
        category="deliverable",
        label="Pages",
        status="missing",
        value=TBD,
        quote=None,
        source=None,
        question="Which pages or screens should be included?",
        options=_core_options("pages"),
        priority=1,
    )


def _check_features(
    text: str,
    page_list_spans: list[tuple[int, int]] | None = None,
    negated_spans: list[tuple[int, int]] | None = None,
) -> Item:
    excluded = (page_list_spans or []) + (negated_spans or [])
    matches = [
        match
        for match in _FEATURES_PATTERN.finditer(text)
        if not _overlaps_any(match, excluded)
    ]
    if matches:
        return Item(
            id="item_features",
            category="feature",
            label="Features",
            status="confirmed",
            value=", ".join(_unique_values(matches)),
            quote=_span_quote(text, matches),
            source="request",
            priority=1,
        )

    return Item(
        id="item_features",
        category="feature",
        label="Features",
        status="missing",
        value=TBD,
        quote=None,
        source=None,
        question="What specific features or functionality are needed?",
        options=_core_options("features"),
        priority=1,
    )


def _check_content(text: str) -> Item:
    ownership_matches = list(_CONTENT_OWNERSHIP_PATTERN.finditer(text))
    asset_matches = list(_CONTENT_ASSET_PATTERN.finditer(text))

    if ownership_matches:
        combined = sorted(ownership_matches + asset_matches, key=lambda m: m.start())
        return Item(
            id="item_content",
            category="responsibility",
            label="Content",
            status="confirmed",
            value=", ".join(_unique_values(combined)),
            quote=_span_quote(text, combined),
            source="request",
            priority=2,
        )

    if asset_matches:
        return Item(
            id="item_content",
            category="responsibility",
            label="Content",
            status="unclear",
            value=TBD,
            quote=_span_quote(text, asset_matches),
            source="request",
            question="Who will provide the text, images, logo, and other content?",
            options=_core_options("content"),
            priority=2,
        )

    return Item(
        id="item_content",
        category="responsibility",
        label="Content",
        status="missing",
        value=TBD,
        quote=None,
        source=None,
        question="Who will provide the text, images, logo, and other content?",
        options=_core_options("content"),
        priority=2,
    )


def _check_deadline(text: str, vague_found: list[tuple[str, str]]) -> Item:
    concrete_matches = list(_DEADLINE_CONCRETE_PATTERN.finditer(text))
    if concrete_matches:
        return Item(
            id="item_deadline",
            category="date",
            label="Deadline",
            status="confirmed",
            value=", ".join(_unique_values(concrete_matches)),
            quote=_span_quote(text, concrete_matches),
            source="request",
            priority=1,
        )

    deadline_vague = [
        quote for word, quote in vague_found if word.lower() in _DEADLINE_VAGUE_WORDS
    ]
    if deadline_vague:
        return Item(
            id="item_deadline",
            category="date",
            label="Deadline",
            status="unclear",
            value=TBD,
            quote=deadline_vague[0],
            source="request",
            question="What is the target launch date or timeline?",
            options=_core_options("deadline"),
            priority=1,
        )

    phrase_match = _DEADLINE_PHRASE_PATTERN.search(text)
    if phrase_match:
        return Item(
            id="item_deadline",
            category="date",
            label="Deadline",
            status="unclear",
            value=TBD,
            quote=text[phrase_match.start() : phrase_match.end()],
            source="request",
            question="What is the target launch date or timeline?",
            options=_core_options("deadline"),
            priority=1,
        )

    return Item(
        id="item_deadline",
        category="date",
        label="Deadline",
        status="missing",
        value=TBD,
        quote=None,
        source=None,
        question="What is the target launch date or timeline?",
        options=_core_options("deadline"),
        priority=1,
    )


def _check_definition_of_done(text: str) -> Item:
    matches = list(_DONE_PATTERN.finditer(text))
    if matches:
        return Item(
            id="item_done",
            category="constraint",
            label="Definition of done",
            status="confirmed",
            value=", ".join(_unique_values(matches)),
            quote=_span_quote(text, matches),
            source="request",
            priority=2,
        )

    return Item(
        id="item_done",
        category="constraint",
        label="Definition of done",
        status="missing",
        value=TBD,
        quote=None,
        source=None,
        question="What criteria define this project as complete and ready to sign off?",
        options=_core_options("definition_of_done"),
        priority=2,
    )


def _build_summary(items: list[Item]) -> str:
    confirmed = [item.label for item in items if item.status == "confirmed"]
    unclear = [item.label for item in items if item.status == "unclear"]
    missing = [item.label for item in items if item.status == "missing"]

    parts: list[str] = ["Fallback extraction completed."]
    if confirmed:
        parts.append(f"Confirmed: {', '.join(confirmed)}.")
    if unclear:
        parts.append(f"Needs clarification: {', '.join(unclear)}.")
    if missing:
        parts.append(f"Missing details: {', '.join(missing)}.")
    return " ".join(parts)


def fallback(request_text: str) -> ModelOutput:
    """Extract scope items deterministically without calling Gemini.

    Raises:
        ValueError: If request_text is empty or whitespace-only (maps to HTTP 400).
    """
    text = _validate_request(request_text)
    vague_found = _detect_vague_words(text)
    negated_spans = _find_negated_spans(text)
    uncertain_spans = _find_uncertain_spans(text, negated_spans)
    excluded_spans = negated_spans + uncertain_spans
    page_spans = [
        match.span() for match in _PAGE_LIST_PATTERN.finditer(text)
    ] + [
        match.span() for match in _SINGLE_NAMED_PAGE_PATTERN.finditer(text)
    ]

    items: list[Item] = [
        _check_pages(text, excluded_spans),
        _check_features(text, page_spans, excluded_spans),
        _check_content(text),
        _check_deadline(text, vague_found),
        _check_definition_of_done(text),
    ]

    vague_index = 1
    for word, exact_quote in vague_found:
        if word.lower() in _DEADLINE_VAGUE_WORDS:
            continue
        items.append(_vague_word_item(vague_index, word, exact_quote))
        vague_index += 1

    items.extend(_extract_exclusion_items(text, negated_spans, page_spans))
    items.extend(_extract_uncertain_items(text, uncertain_spans, page_spans))

    return ModelOutput(summary=_build_summary(items), items=items)
