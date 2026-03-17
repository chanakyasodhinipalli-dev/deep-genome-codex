"""Pydantic v2 schemas for the RAG service."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class RetrievalMode(str, Enum):
    """Retrieval modality for multi-modal RAG."""

    LITERATURE = "literature"
    PROTEIN = "protein"
    STRUCTURE = "structure"
    DNA = "dna"
    ALL = "all"


class MessageRole(str, Enum):
    """Message roles in a conversation."""

    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class FeedbackRating(str, Enum):
    """Feedback rating options."""

    THUMBS_UP = "thumbs_up"
    THUMBS_DOWN = "thumbs_down"


# ── Chat ─────────────────────────────────────────────────────────────


class ChatRequest(BaseModel):
    """Send a message and get a streamed response."""

    project_id: uuid.UUID
    message: str = Field(..., min_length=1, max_length=10000)
    conversation_id: uuid.UUID | None = Field(
        default=None, description="Continue existing conversation; null for new"
    )
    include_datasets: bool = Field(
        default=True, description="Include user's datasets in retrieval context"
    )
    include_literature: bool = Field(
        default=True, description="Include scientific literature in retrieval context"
    )
    retrieval_mode: RetrievalMode = Field(
        default=RetrievalMode.ALL,
        description=(
            "Which modality collections to search. 'all' searches every available "
            "collection; specific modes restrict retrieval to a single modality."
        ),
    )


class Citation(BaseModel):
    """A source citation for a response."""

    index: int = Field(..., description="Citation number [1], [2], etc.")
    source_type: str = Field(..., description="literature, dataset, or tool")
    title: str
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    doi: str | None = None
    url: str | None = None
    snippet: str = Field(default="", description="Relevant text snippet from source")
    relevance_score: float = Field(default=0.0, ge=0, le=1)


class ChatMessage(BaseModel):
    """A single message in a conversation."""

    id: uuid.UUID = Field(default_factory=uuid.uuid4)
    role: MessageRole
    content: str
    citations: list[Citation] = Field(default_factory=list)
    reasoning_trace: str | None = Field(
        default=None, description="AI reasoning steps (for transparency)"
    )
    confidence_score: float | None = Field(
        default=None, ge=0, le=1, description="AI confidence in the response"
    )
    token_count: int | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now())


class Conversation(BaseModel):
    """A conversation with messages."""

    id: uuid.UUID
    project_id: uuid.UUID
    title: str
    messages: list[ChatMessage] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
    message_count: int = 0


class ConversationSummary(BaseModel):
    """Conversation list item without full messages."""

    id: uuid.UUID
    project_id: uuid.UUID
    title: str
    message_count: int
    created_at: datetime
    updated_at: datetime
    last_message_preview: str | None = None


class ConversationDeleteResponse(BaseModel):
    """Confirmation of conversation deletion."""

    message: str = "Conversation deleted"
    conversation_id: uuid.UUID


# ── Feedback ─────────────────────────────────────────────────────────


class FeedbackRequest(BaseModel):
    """Submit feedback on an AI response."""

    message_id: uuid.UUID
    rating: FeedbackRating
    comment: str | None = Field(default=None, max_length=2000)


class FeedbackResponse(BaseModel):
    """Feedback confirmation."""

    message: str = "Feedback recorded"
    feedback_id: uuid.UUID


# ── SSE events ───────────────────────────────────────────────────────


class SSEEvent(BaseModel):
    """Server-sent event for streaming chat responses."""

    event: str = Field(..., description="Event type: token, citation, done, error")
    data: str = Field(..., description="Event payload")
