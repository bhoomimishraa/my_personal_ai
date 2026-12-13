"""Run with:  python -m pytest   (needs no API keys or internet)"""
import uuid

import pytest
from fastapi import Header, HTTPException
from fastapi.testclient import TestClient

from backend import auth, gemini, main
from tests.fake_db import FakeDB


def fake_user(authorization: str = Header("")):
    """Stands in for Supabase Auth: the token is simply the user's name."""
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "Please log in")
    name = authorization.removeprefix("Bearer ")
    return {"id": name, "email": f"{name}@example.com"}


@pytest.fixture
def client(monkeypatch):
    db = FakeDB()
    monkeypatch.setattr(main, "get_db", lambda: db)
    monkeypatch.setattr(gemini, "generate_answer",
                        lambda history, question, settings: f"- answer to {question} ({len(history)} earlier)")
    main.app.dependency_overrides[auth.current_user] = fake_user
    yield TestClient(main.app, headers={"Authorization": "Bearer alice"})
    main.app.dependency_overrides.clear()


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


def test_every_data_endpoint_requires_login(client):
    some = str(uuid.uuid4())
    public = {"/health", "/auth/signup", "/auth/login", "/auth/refresh"}
    main.app.dependency_overrides.clear()  # use the real login check
    checked = 0
    for path, methods in client.app.openapi()["paths"].items():
        if path in public:
            continue
        url = path.replace("{conversation_id}", some).replace("{note_id}", some).replace("{saved_id}", some)
        for method in methods:
            body = {"question": "q", "title": "t", "message_id": 1, "rating": "like"}
            response = TestClient(main.app).request(method.upper(), url, json=body)
            assert response.status_code == 401, (method, path)
            checked += 1
    assert checked >= 15


def test_users_cannot_reach_each_others_data(client):
    bob = {"Authorization": "Bearer bob"}
    chat = client.post("/chat", json={"question": "secret plan"}).json()
    cid, mid = chat["conversation_id"], chat["message_id"]
    note = client.post("/notes", json={"title": "private"}).json()
    saved = client.post("/saved-responses", json={"message_id": mid}).json()
    client.put("/settings", json={"name": "Alice"})

    assert client.get("/history", headers=bob).json() == []
    assert client.get("/notes", headers=bob).json() == []
    assert client.get("/saved-responses", headers=bob).json() == []
    assert client.get("/settings", headers=bob).json()["name"] == ""
    attempts = [
        client.get(f"/history/{cid}", headers=bob),
        client.delete(f"/history/{cid}", headers=bob),
        client.post("/chat", json={"question": "hi", "conversation_id": cid}, headers=bob),
        client.put(f"/notes/{note['id']}", json={"title": "hacked"}, headers=bob),
        client.delete(f"/notes/{note['id']}", headers=bob),
        client.delete(f"/saved-responses/{saved['id']}", headers=bob),
        client.post("/feedback", json={"message_id": mid, "rating": "like"}, headers=bob),
        client.post("/saved-responses", json={"message_id": mid}, headers=bob),
    ]
    assert [r.status_code for r in attempts] == [404] * len(attempts)
    assert client.get("/notes").json()[0]["title"] == "private"
    assert len(client.get(f"/history/{cid}").json()) == 2
