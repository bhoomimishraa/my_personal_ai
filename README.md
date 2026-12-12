# My Personal AI – Intelligent AI Assistant

Streamlit frontend, FastAPI backend, Google Gemini, Supabase database.

## Setup (Python 3.10+)

1. **Database:** create a project at supabase.com, open **SQL Editor**, paste `supabase/schema.sql`, click **Run**.
2. **Keys:** copy `.env.example` to `.env` and fill in:
   - `GEMINI_API_KEY` from Google AI Studio (aistudio.google.com)
   - `SUPABASE_URL` (the project URL, `https://xxxx.supabase.co`)
   - `SUPABASE_SECRET_KEY` (Project Settings > API Keys > Secret key, starts `sb_secret_`)
3. **Install**

       python -m venv .venv
       .venv\Scripts\activate          # Windows
       source .venv/bin/activate       # macOS / Linux
       pip install -r requirements.txt

## Run (two terminals, both in this folder with .venv active)

    uvicorn backend.main:app --reload
    streamlit run frontend/app.py

- App: http://localhost:8501
- API docs: http://127.0.0.1:8000/docs

## Tests (no keys needed)

    pip install pytest httpx
    python -m pytest

## Structure

    backend/    main.py (endpoints), gemini.py, database.py, schemas.py, config.py
    frontend/   app.py (pages), api.py (calls to the backend)
    supabase/   schema.sql
    tests/      API and Gemini request tests

## Endpoints

All endpoints in the project spec, plus `DELETE /saved-responses/{id}`,
`GET /settings`, `PUT /settings` (settings and profile) and `GET /health`.

## Common problems

| Error | Fix |
|---|---|
| Cannot reach the backend | Start Uvicorn first |
| `... is missing` in the Uvicorn log | Fill in `.env`, then restart Uvicorn |
| Gemini 404 (model not found) or 429 (quota) | Change `GEMINI_MODEL` in `.env` to a model your key can use |
| Supabase "permission denied" or "table not found" | Run `schema.sql`; use the secret key, not the publishable key |

## Limits

- Single user with no login. Run it on your own computer. Add authentication before putting it online.
- Never commit `.env` or share the Supabase secret key.
- Voice input (optional in the spec) is not included.
- Notes are stored and managed only; the chatbot does not read them.

## Live Demo

https://mypersonalai-feyjx62dupcqurtjcwaykf.streamlit.app/
