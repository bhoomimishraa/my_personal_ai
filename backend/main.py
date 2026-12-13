import logging
from datetime import datetime, timezone
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException

from . import auth, gemini
from .auth import current_user
from .database import get_db
from .schemas import ChatRequest, FeedbackIn, NoteIn, SaveIn, SettingsIn

app = FastAPI(title="My Personal AI")
app.include_router(auth.router)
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


# Authorization: the backend's secret key bypasses row level security, so EVERY
# query on user data must be limited to the logged-in user here.

def own_conversation(cid: str, user: dict) -> dict:
    rows = table("conversations").select("*").eq("id", cid).eq("user_id", user["id"]).execute().data
    return first_or_404(rows, "Conversation")


def read_settings(user: dict) -> dict:
    rows = table("user_settings").select("*").eq("user_id", user["id"]).execute().data
    defaults = {"name": "", "about": "", "answer_style": "Bullet points", "code_language": "Python"}
    return rows[0] if rows else defaults


@app.get("/health")
def health():
    return {"status": "ok"}


# ---------- Chat ----------

@app.post("/chat/new", status_code=201)
def new_conversation(user: dict = Depends(current_user)):
    return table("conversations").insert({"title": "New chat", "user_id": user["id"]}).execute().data[0]


@app.post("/chat")
def chat(body: ChatRequest, user: dict = Depends(current_user)):
    conversation, history = None, []
    if body.conversation_id:
        cid = str(body.conversation_id)
        conversation = own_conversation(cid, user)
        rows = (table("messages").select("role,content").eq("conversation_id", cid)
                .order("id", desc=True).limit(HISTORY_LIMIT).execute().data)
        history = rows[::-1]

    # Ask Gemini before writing anything, so a failure leaves no half-saved chat
    try:
        answer = gemini.generate_answer(history, body.question, read_settings(user))
    except Exception as exc:
        log.exception("Gemini request failed")
        raise HTTPException(502, f"Gemini request failed: {exc}") from exc

    title = " ".join(body.question.split())[:60]
    if conversation is None:
        conversation = table("conversations").insert({"title": title, "user_id": user["id"]}).execute().data[0]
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
def list_history(user: dict = Depends(current_user)):
    return table("conversations").select("*").eq("user_id", user["id"]).order("updated_at", desc=True).limit(100).execute().data


@app.get("/history/{conversation_id}")
def get_messages(conversation_id: UUID, user: dict = Depends(current_user)):
    cid = str(conversation_id)
    own_conversation(cid, user)
    messages = table("messages").select("*").eq("conversation_id", cid).order("id").execute().data
    if messages:
        ids = [m["id"] for m in messages]
        rows = table("feedback").select("message_id,rating").in_("message_id", ids).execute().data
        ratings = {r["message_id"]: r["rating"] for r in rows}
        for message in messages:
            message["rating"] = ratings.get(message["id"])
    return messages


@app.delete("/history/{conversation_id}")
def delete_conversation(conversation_id: UUID, user: dict = Depends(current_user)):
    rows = (table("conversations").delete().eq("id", str(conversation_id))
            .eq("user_id", user["id"]).execute().data)
    first_or_404(rows, "Conversation")
    return {"deleted": True}


# ---------- Notes ----------

@app.post("/notes", status_code=201)
def create_note(body: NoteIn, user: dict = Depends(current_user)):
    return table("notes").insert(body.model_dump() | {"user_id": user["id"]}).execute().data[0]


@app.get("/notes")
def list_notes(user: dict = Depends(current_user)):
    return table("notes").select("*").eq("user_id", user["id"]).order("updated_at", desc=True).execute().data


@app.put("/notes/{note_id}")
def update_note(note_id: UUID, body: NoteIn, user: dict = Depends(current_user)):
    changes = body.model_dump() | {"updated_at": now()}
    rows = (table("notes").update(changes).eq("id", str(note_id))
            .eq("user_id", user["id"]).execute().data)
    return first_or_404(rows, "Note")


@app.delete("/notes/{note_id}")
def delete_note(note_id: UUID, user: dict = Depends(current_user)):
    rows = table("notes").delete().eq("id", str(note_id)).eq("user_id", user["id"]).execute().data
    first_or_404(rows, "Note")
    return {"deleted": True}


# ---------- Feedback and saved responses ----------

def assistant_message(message_id: int, user: dict) -> dict:
    """The AI message, only if it belongs to one of this user's conversations."""
    rows = (table("messages").select("id,content,conversation_id").eq("id", message_id)
            .eq("role", "assistant").execute().data)
    message = first_or_404(rows, "AI response")
    owned = (table("conversations").select("id").eq("id", message["conversation_id"])
             .eq("user_id", user["id"]).execute().data)
    first_or_404(owned, "AI response")
    return message


@app.post("/feedback")
def save_feedback(body: FeedbackIn, user: dict = Depends(current_user)):
    assistant_message(body.message_id, user)
    return table("feedback").upsert(body.model_dump(), on_conflict="message_id").execute().data[0]


@app.post("/saved-responses", status_code=201)
def save_response(body: SaveIn, user: dict = Depends(current_user)):
    message = assistant_message(body.message_id, user)
    row = {"message_id": message["id"], "content": message["content"], "user_id": user["id"]}
    return table("saved_responses").upsert(row, on_conflict="message_id").execute().data[0]


@app.get("/saved-responses")
def list_saved(user: dict = Depends(current_user)):
    return table("saved_responses").select("*").eq("user_id", user["id"]).order("created_at", desc=True).execute().data


@app.delete("/saved-responses/{saved_id}")
def delete_saved(saved_id: UUID, user: dict = Depends(current_user)):
    rows = (table("saved_responses").delete().eq("id", str(saved_id))
            .eq("user_id", user["id"]).execute().data)
    first_or_404(rows, "Saved response")
    return {"deleted": True}


# ---------- Settings and profile ----------

@app.get("/settings")
def get_settings(user: dict = Depends(current_user)):
    return read_settings(user)


@app.put("/settings")
def update_settings(body: SettingsIn, user: dict = Depends(current_user)):
    row = read_settings(user) | body.model_dump(exclude_none=True) | {"user_id": user["id"]}
    return table("user_settings").upsert(row, on_conflict="user_id").execute().data[0]
