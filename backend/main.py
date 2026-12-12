import logging
from datetime import datetime, timezone
from uuid import UUID

from fastapi import FastAPI, HTTPException

from . import gemini
from .database import get_db
from .schemas import ChatRequest, FeedbackIn, NoteIn, SaveIn, SettingsIn

app = FastAPI(title="My Personal AI")
log = logging.getLogger("uvicorn.error")

HISTORY_LIMIT = 20  # earlier messages sent to Gemini as context


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def table(name: str):
    return get_db().table(name)


def first_or_404(rows: list, what: str) -> dict:
    if not rows:
        raise HTTPException(404, f"{what} not found")
    return rows[0]


def read_settings() -> dict:
    rows = table("settings").select("*").eq("id", 1).execute().data
    return rows[0] if rows else {}


@app.get("/health")
def health():
    return {"status": "ok"}


# ---------- Chat ----------

@app.post("/chat/new", status_code=201)
def new_conversation():
    return table("conversations").insert({"title": "New chat"}).execute().data[0]


@app.post("/chat")
def chat(body: ChatRequest):
    conversation, history = None, []
    if body.conversation_id:
        cid = str(body.conversation_id)
        conversation = first_or_404(
            table("conversations").select("*").eq("id", cid).execute().data, "Conversation")
        rows = (table("messages").select("role,content").eq("conversation_id", cid)
                .order("id", desc=True).limit(HISTORY_LIMIT).execute().data)
        history = rows[::-1]

    # Ask Gemini before writing anything, so a failure leaves no half-saved chat
    try:
        answer = gemini.generate_answer(history, body.question, read_settings())
    except Exception as exc:
        log.exception("Gemini request failed")
        raise HTTPException(502, f"Gemini request failed: {exc}") from exc

    title = " ".join(body.question.split())[:60]
    if conversation is None:
        conversation = table("conversations").insert({"title": title}).execute().data[0]
    else:
        changes = {"updated_at": now()}
        if not history:
            changes["title"] = title
        table("conversations").update(changes).eq("id", conversation["id"]).execute()

    cid = conversation["id"]
    saved = table("messages").insert([
        {"conversation_id": cid, "role": "user", "content": body.question},
        {"conversation_id": cid, "role": "assistant", "content": answer},
    ]).execute().data
    reply = next(m for m in saved if m["role"] == "assistant")
    return {"conversation_id": cid, "message_id": reply["id"], "answer": answer}


# ---------- History ----------

@app.get("/history")
def list_history():
    return table("conversations").select("*").order("updated_at", desc=True).limit(100).execute().data


@app.get("/history/{conversation_id}")
def get_messages(conversation_id: UUID):
    cid = str(conversation_id)
    first_or_404(table("conversations").select("id").eq("id", cid).execute().data, "Conversation")
    messages = table("messages").select("*").eq("conversation_id", cid).order("id").execute().data
    if messages:
        ids = [m["id"] for m in messages]
        rows = table("feedback").select("message_id,rating").in_("message_id", ids).execute().data
        ratings = {r["message_id"]: r["rating"] for r in rows}
        for message in messages:
            message["rating"] = ratings.get(message["id"])
    return messages


@app.delete("/history/{conversation_id}")
def delete_conversation(conversation_id: UUID):
    rows = table("conversations").delete().eq("id", str(conversation_id)).execute().data
    first_or_404(rows, "Conversation")
    return {"deleted": True}


# ---------- Notes ----------

@app.post("/notes", status_code=201)
def create_note(body: NoteIn):
    return table("notes").insert(body.model_dump()).execute().data[0]


@app.get("/notes")
def list_notes():
    return table("notes").select("*").order("updated_at", desc=True).execute().data


@app.put("/notes/{note_id}")
def update_note(note_id: UUID, body: NoteIn):
    changes = body.model_dump() | {"updated_at": now()}
    rows = table("notes").update(changes).eq("id", str(note_id)).execute().data
    return first_or_404(rows, "Note")


@app.delete("/notes/{note_id}")
def delete_note(note_id: UUID):
    first_or_404(table("notes").delete().eq("id", str(note_id)).execute().data, "Note")
    return {"deleted": True}


# ---------- Feedback and saved responses ----------

def assistant_message(message_id: int) -> dict:
    rows = (table("messages").select("id,content").eq("id", message_id)
            .eq("role", "assistant").execute().data)
    return first_or_404(rows, "AI response")


@app.post("/feedback")
def save_feedback(body: FeedbackIn):
    assistant_message(body.message_id)
    return table("feedback").upsert(body.model_dump(), on_conflict="message_id").execute().data[0]


@app.post("/saved-responses", status_code=201)
def save_response(body: SaveIn):
    message = assistant_message(body.message_id)
    row = {"message_id": message["id"], "content": message["content"]}
    return table("saved_responses").upsert(row, on_conflict="message_id").execute().data[0]


@app.get("/saved-responses")
def list_saved():
    return table("saved_responses").select("*").order("created_at", desc=True).execute().data


@app.delete("/saved-responses/{saved_id}")
def delete_saved(saved_id: UUID):
    rows = table("saved_responses").delete().eq("id", str(saved_id)).execute().data
    first_or_404(rows, "Saved response")
    return {"deleted": True}


# ---------- Settings and profile ----------

@app.get("/settings")
def get_settings():
    return read_settings()


@app.put("/settings")
def update_settings(body: SettingsIn):
    row = read_settings() | body.model_dump(exclude_none=True) | {"id": 1}
    return table("settings").upsert(row, on_conflict="id").execute().data[0]
