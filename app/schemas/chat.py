from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.documents import Category


class SearchRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    query: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=20)
    category: Category | None = None
    document_id: UUID | None = None


class ChatRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    question: str = Field(min_length=1, max_length=2000)
    conversation_id: UUID | None = None


class Answer(BaseModel):
    answer: str
    references: list[int]
