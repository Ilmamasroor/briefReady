"""Shared schema for BriefReady. Change only after telling the team."""
from typing import Literal

from pydantic import BaseModel


class Option(BaseModel):
    id: str                  # "a", "b"
    label: str               # "1 week"
    explanation: str         # one plain line
    adds: list[str] = []     # checklist lines gained
    defers: list[str] = []   # checklist lines moved to Later


class Item(BaseModel):
    id: str
    category: Literal["deliverable", "feature", "constraint", "date", "responsibility"]
    label: str               # "Deadline"
    status: Literal["confirmed", "unclear", "missing"]
    value: str               # or "To be confirmed"
    quote: str | None = None
    source: Literal["request", "client_reply", "client_choice"] | None = None
    question: str | None = None
    options: list[Option] = []
    selected_option: str | None = None
    priority: Literal[1, 2, 3] = 2   # 1 = ask first


class ChecklistLine(BaseModel):
    id: str
    text: str
    state: Literal["included", "to_be_confirmed", "later"]
    item_id: str


class ModelOutput(BaseModel):
    """What extract() and fallback() return."""
    summary: str
    items: list[Item]


class Brief(ModelOutput):
    """What the API returns; the backend adds these fields."""
    request_text: str
    checklist: list[ChecklistLine]
    mode: Literal["ai", "fallback"]
