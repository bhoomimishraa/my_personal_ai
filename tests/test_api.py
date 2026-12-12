"""Run with:  python -m pytest   (needs no API keys or internet)"""
import uuid

import pytest
from fastapi.testclient import TestClient

from backend import database, gemini, main
from tests.fake_db import FakeDB


@pytest.fixture
def client(monkeypatch):
    db = FakeDB()
    monkeypatch.setattr(main, "get_db", lambda: db)
    monkeypatch.setattr(gemini, "generate_answer",
                        lambda history, question, settings: f"- answer to {question} ({len(history)} earlier)")
    return TestClient(main.app)


def test_chat_history_and_delete(client):
    first = client.post("/chat", json={"question": "What is Python?"}).json()
    cid = first["conversation_id"]
    second = client.post("/chat", json={"question": "Example?", "conversation_id": cid}).json()
    assert "2 earlier" in second["answer"]
    assert client.get("/history").json()[0]["title"] == "What is Python?"
    assert [m["role"] for m in client.get(f"/history/{cid}").json()] == ["user", "assistant"] * 2
    assert client.delete(f"/history/{cid}").status_code == 200
    assert client.get(f"/history/{cid}").status_code == 404


def test_new_conversation_takes_first_question_as_title(client):
    cid = client.post("/chat/new").json()["id"]
    client.post("/chat", json={"question": "Explain loops", "conversation_id": cid})
    assert client.get("/history").json()[0]["title"] == "Explain loops"


def test_notes_crud(client):
    note = client.post("/notes", json={"title": "Goal", "content": "Learn FastAPI"}).json()
    updated = client.put(f"/notes/{note['id']}", json={"title": "Goal", "content": "Done"}).json()
    assert updated["content"] == "Done"
    assert len(client.get("/notes").json()) == 1
    assert client.delete(f"/notes/{note['id']}").status_code == 200
    assert client.get("/notes").json() == []
    assert client.delete(f"/notes/{note['id']}").status_code == 404


def test_feedback_and_saved_responses(client):
    chat = client.post("/chat", json={"question": "Hi"}).json()
    mid = chat["message_id"]
    client.post("/feedback", json={"message_id": mid, "rating": "like"})
    client.post("/feedback", json={"message_id": mid, "rating": "dislike"})
    assert client.get(f"/history/{chat['conversation_id']}").json()[1]["rating"] == "dislike"
    client.post("/saved-responses", json={"message_id": mid})
    client.post("/saved-responses", json={"message_id": mid})
    saved = client.get("/saved-responses").json()
    assert len(saved) == 1
    assert client.delete(f"/saved-responses/{saved[0]['id']}").status_code == 200
    assert client.post("/feedback", json={"message_id": mid - 1, "rating": "like"}).status_code == 404


def test_settings_and_profile_are_merged(client):
    client.put("/settings", json={"answer_style": "Concise"})
    client.put("/settings", json={"name": "Asha"})
    current = client.get("/settings").json()
    assert (current["answer_style"], current["name"]) == ("Concise", "Asha")


def test_bad_input(client):
    assert client.post("/chat", json={"question": "   "}).status_code == 422
    assert client.post("/notes", json={"title": ""}).status_code == 422
    missing = str(uuid.uuid4())
    assert client.post("/chat", json={"question": "Hi", "conversation_id": missing}).status_code == 404


def test_gemini_failure_saves_nothing(client, monkeypatch):
    def boom(*_):
        raise RuntimeError("quota exceeded")
    monkeypatch.setattr(gemini, "generate_answer", boom)
    assert client.post("/chat", json={"question": "Hi"}).status_code == 502
    assert client.get("/history").json() == []
