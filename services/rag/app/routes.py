"""RAG service API routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.database import get_db

from .config import settings
from .schemas import (
    ChatRequest,
    Conversation,
    ConversationDeleteResponse,
    ConversationSummary,
    FeedbackRequest,
    FeedbackResponse,
)
from .service import RAGService

router = APIRouter(tags=["chat"])

_rag_service = RAGService(settings)


@router.post("/api/v1/chat")
async def chat(
    body: ChatRequest,
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Send a message and get a streamed response via SSE."""
    return StreamingResponse(
        _rag_service.chat_stream(body, db),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get(
    "/api/v1/chat/conversations",
    response_model=list[ConversationSummary],
)
async def list_conversations(
    project_id: uuid.UUID = Query(..., description="Project ID to list conversations for"),
    db: AsyncSession = Depends(get_db),
) -> list[ConversationSummary]:
    """List conversations for a project."""
    return await _rag_service.list_conversations(project_id, db)


@router.get(
    "/api/v1/chat/conversations/{conversation_id}",
    response_model=Conversation,
)
async def get_conversation(
    conversation_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> Conversation:
    """Get a conversation with all messages."""
    try:
        return await _rag_service.get_conversation(conversation_id, db)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conversation not found: {conversation_id}",
        ) from exc


@router.delete(
    "/api/v1/chat/conversations/{conversation_id}",
    response_model=ConversationDeleteResponse,
)
async def delete_conversation(
    conversation_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> ConversationDeleteResponse:
    """Delete a conversation."""
    await _rag_service.delete_conversation(conversation_id, db)
    return ConversationDeleteResponse(conversation_id=conversation_id)


@router.post(
    "/api/v1/chat/conversations/{conversation_id}/feedback",
    response_model=FeedbackResponse,
)
async def submit_feedback(
    conversation_id: uuid.UUID,
    body: FeedbackRequest,
    db: AsyncSession = Depends(get_db),
) -> FeedbackResponse:
    """Submit feedback on an AI response."""
    return await _rag_service.submit_feedback(
        conversation_id=conversation_id,
        message_id=body.message_id,
        rating=body.rating,
        comment=body.comment,
        db=db,
    )
