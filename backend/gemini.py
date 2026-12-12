import os
from functools import lru_cache

from google import genai
from google.genai import types

from .config import require

STYLES = {
    "Bullet points": "Explain using short headings and bullet points.",
    "Concise": "Answer in a few sentences. Add detail only if asked.",
    "Detailed": "Give a thorough, step-by-step explanation with headings and examples.",
}


@lru_cache
def get_client() -> genai.Client:
    return genai.Client(api_key=require("GEMINI_API_KEY"))


def system_prompt(settings: dict) -> str:
    lines = [
        "You are My Personal AI, a helpful and accurate assistant.",
        STYLES.get(settings.get("answer_style"), STYLES["Bullet points"]),
        "Format answers in Markdown. Put code in fenced blocks with a language tag.",
        f"When a code example helps and no language is named, use {settings.get('code_language') or 'Python'}.",
        "If you are not sure about something, say so.",
    ]
    if settings.get("name"):
        lines.append(f"The user's name is {settings['name']}.")
    if settings.get("about"):
        lines.append(f"About the user: {settings['about']}")
    return "\n".join(lines)


def generate_answer(history: list[dict], question: str, settings: dict) -> str:
    turns = history + [{"role": "user", "content": question}]
    contents = [
        types.Content(
            role="model" if turn["role"] == "assistant" else "user",
            parts=[types.Part.from_text(text=turn["content"])],
        )
        for turn in turns
    ]
    response = get_client().models.generate_content(
        model=os.getenv("GEMINI_MODEL") or "gemini-3.8-flash",
        contents=contents,
        config=types.GenerateContentConfig(system_instruction=system_prompt(settings)),
    )
    if not response.text:
        raise ValueError("Gemini returned no text (the request may have been blocked).")
    return response.text
