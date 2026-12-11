"""Request bodies for the API."""

from pydantic import BaseModel, Field

from backend.config import (
    DEFAULT_LANGUAGE,
    MAX_CONTEXT_CHARS,
    MAX_ITEMS_PER_REPORT,
    MAX_QUESTION_CHARS,
    MAX_TEXT_CHARS,
)


class ClassifyRequest(BaseModel):
    image: str | None = Field(default=None, description="data:image/...;base64,... URL")
    text: str | None = Field(default=None, max_length=MAX_TEXT_CHARS)
    language: str = DEFAULT_LANGUAGE
    save: bool = True  # False when re-translating a result the user already saw


class AskRequest(BaseModel):
    question: str = Field(max_length=MAX_QUESTION_CHARS)
    context: str = Field(default="", max_length=MAX_CONTEXT_CHARS)
    language: str = DEFAULT_LANGUAGE
    lat: float | None = Field(default=None, ge=-90, le=90)   # the user's saved Near me location, if any
    lng: float | None = Field(default=None, ge=-180, le=180)


class ReportRequest(BaseModel):
    bins: list[str] = Field(max_length=MAX_ITEMS_PER_REPORT)
