from types import SimpleNamespace

from backend import gemini


def test_request_sent_to_gemini(monkeypatch):
    seen = {}

    def fake_generate(**kwargs):
        seen.update(kwargs)
        return SimpleNamespace(text="ok")

    fake = SimpleNamespace(models=SimpleNamespace(generate_content=fake_generate))
    monkeypatch.setattr(gemini, "get_client", lambda: fake)
    history = [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}]

    assert gemini.generate_answer(history, "c", {"code_language": "Java"}) == "ok"
    assert [c.role for c in seen["contents"]] == ["user", "model", "user"]
    assert "Java" in seen["config"].system_instruction
