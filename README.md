# BriefReady
 
Turns one vague client message into an editable brief that separates **Confirmed**, **Unclear** and **Missing**, quotes the client's own words and offers either-or choices.
 
Built by team Neural Knights for CodePulse 48.
 
- Live app: https://brief-ready-dusky-nine.vercel.app
- Backend health: https://briefready-so41.onrender.com/health (the free server may take a minute to wake)
 
## How it works
 
Browser -> `POST /api/analyze` -> Groq -> Gemini if Groq fails -> rule-based fallback if both fail -> quote check -> checklist.
 
The AI proposes points. Our code shows a point as Confirmed only if its quote is found in the client's message.
 
## Stack
 
React (Vite) on Vercel; Python FastAPI and Pydantic on Render; Groq (`openai/gpt-oss-120b`) and Google Gemini. No database.
 
## Run locally
 
Backend:
 
    cd backend
    python -m venv .venv
    .venv\Scripts\activate        (macOS/Linux: source .venv/bin/activate)
    pip install -r requirements.txt
    uvicorn main:app --reload
 
Frontend, in a second terminal:
 
    cd frontend
    npm install
    npm run dev
 
Open http://localhost:5173.
 
Tests: `python -m pytest -q` in `backend` (unset AI keys first), `npm test` in `frontend`.
 
## Settings
 
| Variable | Where | Purpose |
|---|---|---|
| `GROQ_API_KEY`, `GEMINI_API_KEY` | backend | AI access; without them the fallback answers |
| `AI_PROVIDER` | backend | `groq` or `gemini`: which is tried first |
| `GROQ_MODEL`, `GEMINI_MODEL` | backend | optional model override |
| `ALLOWED_ORIGIN` | backend | frontend address allowed to call the API |
| `VITE_API_URL` | frontend | backend address |
 
## Not finished
 
The client reply round (`/api/reply`) is not built yet.
 
## AI disclosure
 
Claude wrote much of the backend code and tests. Claude Code was used to design and build the frontend. Antigravity was used for code in the AI extraction part. The product itself calls Groq and Gemini models.
 
## Team
 
Ilma Masroor (Team Lead), Muneeba Tahir, Fatima Khan, Mubashshira Mansuri.
 
