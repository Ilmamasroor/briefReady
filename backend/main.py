"""BriefReady API."""
import logging
import os

from dotenv import load_dotenv

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from checklist import build_checklist
from extract import extract
from extract_groq import extract_groq
from fallback import fallback
from models import Brief, ModelOutput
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


def _analyse(text: str) -> tuple[ModelOutput, str]:
    providers = [("gemini", extract), ("groq", extract_groq)]
    if os.getenv("AI_PROVIDER", "gemini").strip().lower() == "groq":
        providers.reverse()  # the other one stays as the backup
    for name, run in providers:
        try:
            return run(text), "ai"
        except Exception as error:  # any model failure
            logging.warning("%s failed: %s", name, str(error)[:300])
    return fallback(text), "fallback"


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
