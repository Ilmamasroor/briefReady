"""BriefReady API."""
import importlib
import logging
import os

from dotenv import load_dotenv

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from checklist import build_checklist
from models import Brief, Item, ModelOutput, Option
from verify import verify

load_dotenv()

MAX_CHARS = 4000

app = FastAPI(title="BriefReady API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.getenv("ALLOWED_ORIGIN", "http://localhost:5173").rstrip("/")],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


class AnalyzeRequest(BaseModel):
    text: str


def _load(module: str):
    """Return module.<module> (extract or fallback) if that file exists yet."""
    try:
        return getattr(importlib.import_module(module), module)
    except ModuleNotFoundError as error:
        if error.name != module:
            raise  # a missing package is a real error
        return None


def _sample() -> ModelOutput:
    """TEMPORARY data for building the screens. Delete before submitting."""
    return ModelOutput(summary="SAMPLE DATA: website request", items=[
        Item(id="1", category="deliverable", label="Website", status="confirmed",
             value="A website", quote="website", priority=2),
        Item(id="2", category="date", label="Deadline", status="unclear",
             value="To be confirmed", quote="quickly", priority=1,
             question="When must it be live?",
             options=[Option(id="a", label="1 week", explanation="Core pages only", defers=["Blog"]),
                      Option(id="b", label="4 weeks", explanation="Room for the full list", adds=["Blog"])]),
    ])


def _analyse(text: str) -> tuple[ModelOutput, str]:
    extract, fallback = _load("extract"), _load("fallback")
    if extract:
        try:
            return extract(text), "ai"
        except Exception as error:  # any model failure
            logging.warning("extract failed: %s", type(error).__name__)
            if not fallback:
                raise
    if fallback:
        return fallback(text), "fallback"
    return _sample(), "fallback"


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/api/analyze", response_model=Brief)
def analyze(body: AnalyzeRequest):
    text = body.text.strip()
    if not text:
        return JSONResponse({"error": "Paste a request first"}, status_code=400)
    if len(text) > MAX_CHARS:
        return JSONResponse({"error": "Request is too long"}, status_code=413)
    try:
        output, mode = _analyse(text)
    except Exception as error:
        logging.error("analysis failed: %s", type(error).__name__)
        return JSONResponse({"error": "Analysis failed, please try again"}, status_code=502)
    checked = verify(text, output)
    return Brief(**checked.model_dump(), request_text=text,
                 checklist=build_checklist(checked.items), mode=mode)
