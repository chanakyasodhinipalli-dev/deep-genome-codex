"""Tests for RAG service routes."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from services.rag.app.main import app


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def client() -> AsyncClient:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


# ── Helpers ────────────────────────────────────────────────────────────


def _mock_db_session() -> AsyncMock:
    session = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.close = AsyncMock()
    return session


# ── Health / Readiness ─────────────────────────────────────────────────


@pytest.mark.anyio
async def test_health_endpoint(client: AsyncClient) -> None:
    """Health endpoint should return 200 with service info."""
    response = await client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["service"] == "rag"
    assert data["status"] == "healthy"


@pytest.mark.anyio
async def test_ready_endpoint(client: AsyncClient) -> None:
    """Readiness endpoint should return 200."""
    response = await client.get("/ready")
    assert response.status_code == 200


# ── Chat ───────────────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_chat_missing_body(client: AsyncClient) -> None:
    """Chat without required fields should return 422."""
    response = await client.post("/api/v1/chat", json={})
    assert response.status_code == 422


@pytest.mark.anyio
async def test_chat_missing_message(client: AsyncClient) -> None:
    """Chat without message field returns 422."""
    response = await client.post(
        "/api/v1/chat",
        json={"project_id": str(uuid.uuid4())},
    )
    assert response.status_code == 422


@pytest.mark.anyio
async def test_chat_empty_message_rejected(client: AsyncClient) -> None:
    """Chat with empty string message is rejected (min_length=1)."""
    response = await client.post(
        "/api/v1/chat",
        json={"project_id": str(uuid.uuid4()), "message": ""},
    )
    assert response.status_code == 422


@pytest.mark.anyio
async def test_chat_success_returns_sse_stream(client: AsyncClient) -> None:
    """POST /chat returns a streaming SSE response."""
    project_id = str(uuid.uuid4())

    async def fake_stream(body, db):
        yield 'event: citations\ndata: []\n\n'
        yield 'event: token\ndata: {"text": "Hemoglobin is"}\n\n'
        yield 'event: token\ndata: {"text": " a protein."}\n\n'
        yield 'event: done\ndata: {"conversation_id": "abc"}\n\n'

    with (
        patch(
            "services.rag.app.routes._rag_service.chat_stream",
            side_effect=fake_stream,
        ),
        patch("services.core.database.get_db") as mock_get_db,
    ):
        mock_get_db.return_value = _mock_db_session()
        response = await client.post(
            "/api/v1/chat",
            json={
                "project_id": project_id,
                "message": "What is hemoglobin?",
            },
        )

    assert response.status_code == 200
    assert "text/event-stream" in response.headers.get("content-type", "")
    body_text = response.text
    assert "event: citations" in body_text
    assert "event: token" in body_text
    assert "event: done" in body_text


@pytest.mark.anyio
async def test_chat_with_conversation_id(client: AsyncClient) -> None:
    """Chat can continue an existing conversation."""
    project_id = str(uuid.uuid4())
    conversation_id = str(uuid.uuid4())

    async def fake_stream(body, db):
        yield 'event: done\ndata: {}\n\n'

    with (
        patch(
            "services.rag.app.routes._rag_service.chat_stream",
            side_effect=fake_stream,
        ),
        patch("services.core.database.get_db") as mock_get_db,
    ):
        mock_get_db.return_value = _mock_db_session()
        response = await client.post(
            "/api/v1/chat",
            json={
                "project_id": project_id,
                "message": "Follow-up question",
                "conversation_id": conversation_id,
            },
        )

    assert response.status_code == 200


@pytest.mark.anyio
async def test_chat_include_flags(client: AsyncClient) -> None:
    """Chat accepts include_datasets and include_literature flags."""
    project_id = str(uuid.uuid4())

    async def fake_stream(body, db):
        yield 'event: done\ndata: {}\n\n'

    with (
        patch(
            "services.rag.app.routes._rag_service.chat_stream",
            side_effect=fake_stream,
        ),
        patch("services.core.database.get_db") as mock_get_db,
    ):
        mock_get_db.return_value = _mock_db_session()
        response = await client.post(
            "/api/v1/chat",
            json={
                "project_id": project_id,
                "message": "Search only literature",
                "include_datasets": False,
                "include_literature": True,
            },
        )

    assert response.status_code == 200


# ── Conversations ──────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_list_conversations_requires_project(client: AsyncClient) -> None:
    """Listing conversations requires a project_id query parameter."""
    response = await client.get("/api/v1/chat/conversations")
    assert response.status_code == 422


@pytest.mark.anyio
async def test_list_conversations_success(client: AsyncClient) -> None:
    """GET /conversations?project_id=... returns conversation summaries."""
    project_id = str(uuid.uuid4())
    now = datetime.now(UTC)

    from services.rag.app.schemas import ConversationSummary

    summaries = [
        ConversationSummary(
            id=uuid.uuid4(),
            project_id=uuid.UUID(project_id),
            title="Hemoglobin discussion",
            message_count=5,
            created_at=now,
            updated_at=now,
            last_message_preview="What is the molecular weight of...",
        ),
    ]

    with (
        patch(
            "services.rag.app.routes._rag_service.list_conversations",
            new=AsyncMock(return_value=summaries),
        ),
        patch("services.core.database.get_db") as mock_get_db,
    ):
        mock_get_db.return_value = _mock_db_session()
        response = await client.get(
            f"/api/v1/chat/conversations?project_id={project_id}",
        )

    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) == 1
    assert data[0]["title"] == "Hemoglobin discussion"
    assert data[0]["message_count"] == 5
    assert data[0]["last_message_preview"] is not None


@pytest.mark.anyio
async def test_list_conversations_empty(client: AsyncClient) -> None:
    """GET /conversations returns empty list when no conversations exist."""
    project_id = str(uuid.uuid4())

    with (
        patch(
            "services.rag.app.routes._rag_service.list_conversations",
            new=AsyncMock(return_value=[]),
        ),
        patch("services.core.database.get_db") as mock_get_db,
    ):
        mock_get_db.return_value = _mock_db_session()
        response = await client.get(
            f"/api/v1/chat/conversations?project_id={project_id}",
        )

    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.anyio
async def test_get_conversation_not_found(client: AsyncClient) -> None:
    """GET /conversations/{id} returns 404 for unknown conversation."""
    conversation_id = uuid.uuid4()

    with (
        patch(
            "services.rag.app.routes._rag_service.get_conversation",
            new=AsyncMock(side_effect=Exception("Not found")),
        ),
        patch("services.core.database.get_db") as mock_get_db,
    ):
        mock_get_db.return_value = _mock_db_session()
        response = await client.get(
            f"/api/v1/chat/conversations/{conversation_id}",
        )

    assert response.status_code == 404
    assert "Conversation not found" in response.json()["detail"]


@pytest.mark.anyio
async def test_get_conversation_success(client: AsyncClient) -> None:
    """GET /conversations/{id} returns conversation with messages."""
    conversation_id = uuid.uuid4()
    project_id = uuid.uuid4()
    now = datetime.now(UTC)

    from services.rag.app.schemas import ChatMessage, Conversation, MessageRole

    conv = Conversation(
        id=conversation_id,
        project_id=project_id,
        title="Hemoglobin research",
        messages=[
            ChatMessage(
                role=MessageRole.USER,
                content="What is hemoglobin?",
                created_at=now,
            ),
            ChatMessage(
                role=MessageRole.ASSISTANT,
                content="Hemoglobin is an oxygen-transport protein.",
                confidence_score=0.95,
                created_at=now,
            ),
        ],
        created_at=now,
        updated_at=now,
        message_count=2,
    )

    with (
        patch(
            "services.rag.app.routes._rag_service.get_conversation",
            new=AsyncMock(return_value=conv),
        ),
        patch("services.core.database.get_db") as mock_get_db,
    ):
        mock_get_db.return_value = _mock_db_session()
        response = await client.get(
            f"/api/v1/chat/conversations/{conversation_id}",
        )

    assert response.status_code == 200
    data = response.json()
    assert data["title"] == "Hemoglobin research"
    assert len(data["messages"]) == 2
    assert data["messages"][0]["role"] == "user"
    assert data["messages"][1]["role"] == "assistant"
    assert data["message_count"] == 2


@pytest.mark.anyio
async def test_delete_conversation_success(client: AsyncClient) -> None:
    """DELETE /conversations/{id} removes the conversation."""
    conversation_id = uuid.uuid4()

    with (
        patch(
            "services.rag.app.routes._rag_service.delete_conversation",
            new=AsyncMock(),
        ),
        patch("services.core.database.get_db") as mock_get_db,
    ):
        mock_get_db.return_value = _mock_db_session()
        response = await client.delete(
            f"/api/v1/chat/conversations/{conversation_id}",
        )

    assert response.status_code == 200
    data = response.json()
    assert data["message"] == "Conversation deleted"
    assert data["conversation_id"] == str(conversation_id)


# ── Feedback ───────────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_submit_feedback_success(client: AsyncClient) -> None:
    """POST /conversations/{id}/feedback records feedback."""
    conversation_id = uuid.uuid4()
    message_id = uuid.uuid4()
    feedback_id = uuid.uuid4()

    from services.rag.app.schemas import FeedbackResponse

    feedback_resp = FeedbackResponse(
        message="Feedback recorded",
        feedback_id=feedback_id,
    )

    with (
        patch(
            "services.rag.app.routes._rag_service.submit_feedback",
            new=AsyncMock(return_value=feedback_resp),
        ),
        patch("services.core.database.get_db") as mock_get_db,
    ):
        mock_get_db.return_value = _mock_db_session()
        response = await client.post(
            f"/api/v1/chat/conversations/{conversation_id}/feedback",
            json={
                "message_id": str(message_id),
                "rating": "thumbs_up",
                "comment": "Very helpful response!",
            },
        )

    assert response.status_code == 200
    data = response.json()
    assert data["message"] == "Feedback recorded"
    assert data["feedback_id"] == str(feedback_id)


@pytest.mark.anyio
async def test_submit_feedback_thumbs_down(client: AsyncClient) -> None:
    """Thumbs down feedback is accepted."""
    conversation_id = uuid.uuid4()
    message_id = uuid.uuid4()
    feedback_id = uuid.uuid4()

    from services.rag.app.schemas import FeedbackResponse

    feedback_resp = FeedbackResponse(
        message="Feedback recorded",
        feedback_id=feedback_id,
    )

    with (
        patch(
            "services.rag.app.routes._rag_service.submit_feedback",
            new=AsyncMock(return_value=feedback_resp),
        ),
        patch("services.core.database.get_db") as mock_get_db,
    ):
        mock_get_db.return_value = _mock_db_session()
        response = await client.post(
            f"/api/v1/chat/conversations/{conversation_id}/feedback",
            json={
                "message_id": str(message_id),
                "rating": "thumbs_down",
            },
        )

    assert response.status_code == 200


@pytest.mark.anyio
async def test_submit_feedback_missing_fields(client: AsyncClient) -> None:
    """Feedback without required fields returns 422."""
    conversation_id = uuid.uuid4()
    response = await client.post(
        f"/api/v1/chat/conversations/{conversation_id}/feedback",
        json={},
    )
    assert response.status_code == 422


@pytest.mark.anyio
async def test_submit_feedback_invalid_rating(client: AsyncClient) -> None:
    """Feedback with invalid rating value returns 422."""
    conversation_id = uuid.uuid4()
    response = await client.post(
        f"/api/v1/chat/conversations/{conversation_id}/feedback",
        json={
            "message_id": str(uuid.uuid4()),
            "rating": "five_stars",
        },
    )
    assert response.status_code == 422
