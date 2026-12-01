"""Pydantic schemas for codebase intelligence, semantic search, and developer chat."""

from datetime import datetime
from pydantic import BaseModel, Field


class SemanticSearchRequest(BaseModel):
    repository_id: str
    query: str = Field(min_length=2, max_length=1000)
    top_k: int = Field(default=8, ge=1, le=25)
    language: str | None = None
    file_path_prefix: str | None = None


class SearchHitResponse(BaseModel):
    chunk_id: str
    file_path: str
    language: str | None
    chunk_type: str
    symbol_name: str | None
    start_line: int
    end_line: int
    content: str
    score: float
    match_type: str


class ConversationCreateRequest(BaseModel):
    repository_id: str | None = None
    title: str | None = Field(default="New Conversation", max_length=255)


class MessageResponse(BaseModel):
    id: str
    conversation_id: str
    role: str
    content: str
    citations: list[dict] | None = None
    prompt_tokens: int
    completion_tokens: int
    latency_ms: int | None
    created_at: datetime

    model_config = {"from_attributes": True}


class ConversationResponse(BaseModel):
    id: str
    repository_id: str | None
    title: str
    created_at: datetime
    updated_at: datetime
    messages: list[MessageResponse] = []

    model_config = {"from_attributes": True}


class ChatRequest(BaseModel):
    conversation_id: str | None = None
    repository_id: str | None = None
    message: str = Field(min_length=1, max_length=6000)


class ChatResponse(BaseModel):
    conversation_id: str
    user_message: MessageResponse
    assistant_message: MessageResponse
