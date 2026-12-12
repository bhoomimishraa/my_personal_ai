from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class Request(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)


class ChatRequest(Request):
    question: str = Field(min_length=1, max_length=20000)
    conversation_id: UUID | None = None


class NoteIn(Request):
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(default="", max_length=50000)


class FeedbackIn(Request):
    message_id: int
    rating: Literal["like", "dislike"]


class SaveIn(Request):
    message_id: int


class SettingsIn(Request):
    name: str | None = Field(default=None, max_length=100)
    about: str | None = Field(default=None, max_length=1000)
    answer_style: Literal["Bullet points", "Concise", "Detailed"] | None = None
    code_language: str | None = Field(default=None, max_length=40)
