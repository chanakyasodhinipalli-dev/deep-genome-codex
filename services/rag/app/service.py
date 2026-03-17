"""RAG service business logic.

Provides hybrid retrieval-augmented generation with multi-modal search
across literature, protein, structure, and DNA collections, optional
cross-encoder reranking, and streaming Claude responses with citations.
"""

from __future__ import annotations

import json
import logging
import re
import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from typing import Any

import anthropic
from elasticsearch import AsyncElasticsearch
from qdrant_client import AsyncQdrantClient
from qdrant_client.models import ScoredPoint
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from .config import RAGSettings
from .schemas import (
    ChatMessage,
    ChatRequest,
    Citation,
    Conversation,
    ConversationSummary,
    FeedbackRating,
    FeedbackResponse,
    MessageRole,
    RetrievalMode,
)

logger = logging.getLogger(__name__)

# Keyword patterns used for automatic modality detection from user queries
_MODALITY_PATTERNS: dict[RetrievalMode, list[re.Pattern[str]]] = {
    RetrievalMode.PROTEIN: [
        re.compile(r"\b(protein|amino acid|peptide|sequence alignment|esm|uniprot|fasta protein)\b", re.I),
    ],
    RetrievalMode.STRUCTURE: [
        re.compile(r"\b(structure|3d|fold|pdb|alpha.?fold|conformation|binding site|active site|domain architecture)\b", re.I),
    ],
    RetrievalMode.DNA: [
        re.compile(r"\b(dna|nucleotide|gene|genome|promoter|exon|intron|snp|variant|crispr|codon)\b", re.I),
    ],
    RetrievalMode.LITERATURE: [
        re.compile(r"\b(paper|article|study|publication|journal|pubmed|doi|review|meta.?analysis|citation)\b", re.I),
    ],
}


class RAGService:
    """Hybrid retrieval-augmented generation with citation tracking."""

    def __init__(self, settings: RAGSettings) -> None:
        self.settings = settings
        self._qdrant: AsyncQdrantClient | None = None
        self._es: AsyncElasticsearch | None = None
        self._anthropic: anthropic.AsyncAnthropic | None = None
        self._cross_encoder: Any | None = None
        self._cross_encoder_loaded = False
        self._cross_encoder_failed = False

    async def _get_qdrant(self) -> AsyncQdrantClient:
        if self._qdrant is None:
            self._qdrant = AsyncQdrantClient(
                host=self.settings.qdrant_host,
                port=self.settings.qdrant_port,
                api_key=self.settings.qdrant_api_key or None,
            )
        return self._qdrant

    async def _get_elasticsearch(self) -> AsyncElasticsearch:
        if self._es is None:
            self._es = AsyncElasticsearch(
                hosts=[
                    {
                        "host": self.settings.elasticsearch_host,
                        "port": self.settings.elasticsearch_port,
                        "scheme": "http",
                    }
                ],
                basic_auth=("elastic", self.settings.elasticsearch_password),
            )
        return self._es

    def _get_anthropic(self) -> anthropic.AsyncAnthropic:
        if self._anthropic is None:
            self._anthropic = anthropic.AsyncAnthropic(
                api_key=self.settings.anthropic_api_key,
            )
        return self._anthropic

    def _get_cross_encoder(self) -> Any | None:
        """Lazily load the cross-encoder reranking model.

        Returns the model if available, or None if loading failed (in which
        case the service falls back to RRF ranking).
        """
        if self._cross_encoder_loaded:
            return self._cross_encoder
        if self._cross_encoder_failed:
            return None
        try:
            from sentence_transformers import CrossEncoder

            self._cross_encoder = CrossEncoder(
                self.settings.cross_encoder_model, max_length=512
            )
            self._cross_encoder_loaded = True
            logger.info("Loaded cross-encoder model: %s", self.settings.cross_encoder_model)
            return self._cross_encoder
        except Exception as exc:
            self._cross_encoder_failed = True
            logger.warning(
                "Cross-encoder model unavailable (%s). Falling back to RRF ranking.",
                exc,
            )
            return None

    # ── Hybrid retrieval ────────────────────────────────────────────

    async def _dense_search(
        self, query_embedding: list[float], collections: list[str], top_k: int
    ) -> list[dict[str, Any]]:
        """Perform dense vector search in Qdrant."""
        qdrant = await self._get_qdrant()
        all_results: list[dict[str, Any]] = []

        for collection in collections:
            try:
                results: list[ScoredPoint] = await qdrant.search(
                    collection_name=collection,
                    query_vector=query_embedding,
                    limit=top_k,
                )
                for r in results:
                    all_results.append({
                        "id": str(r.id),
                        "score": r.score,
                        "source": "dense",
                        "collection": collection,
                        **r.payload,
                    })
            except Exception:
                continue

        return sorted(all_results, key=lambda x: x["score"], reverse=True)[:top_k]

    async def _sparse_search(
        self, query: str, indices: list[str], top_k: int
    ) -> list[dict[str, Any]]:
        """Perform sparse keyword search in Elasticsearch."""
        es = await self._get_elasticsearch()
        all_results: list[dict[str, Any]] = []

        for index in indices:
            try:
                resp = await es.search(
                    index=index,
                    body={
                        "query": {
                            "multi_match": {
                                "query": query,
                                "fields": [
                                    "title^3",
                                    "abstract^2",
                                    "content",
                                    "authors",
                                    "keywords^2",
                                ],
                                "type": "best_fields",
                                "fuzziness": "AUTO",
                            }
                        },
                        "size": top_k,
                    },
                )
                for hit in resp["hits"]["hits"]:
                    all_results.append({
                        "id": hit["_id"],
                        "score": hit["_score"],
                        "source": "sparse",
                        "index": index,
                        **hit["_source"],
                    })
            except Exception:
                continue

        return sorted(all_results, key=lambda x: x["score"], reverse=True)[:top_k]

    async def _hybrid_retrieve(
        self,
        query: str,
        query_embedding: list[float],
        include_literature: bool,
        include_datasets: bool,
    ) -> list[dict[str, Any]]:
        """Combine dense and sparse retrieval with weighted fusion."""
        dense_collections: list[str] = []
        sparse_indices: list[str] = []

        if include_literature:
            dense_collections.append(self.settings.qdrant_collection_literature)
            sparse_indices.append(self.settings.elasticsearch_index_literature)
        if include_datasets:
            dense_collections.append(self.settings.qdrant_collection_datasets)
            sparse_indices.append(self.settings.elasticsearch_index_datasets)

        dense_results = await self._dense_search(
            query_embedding, dense_collections, self.settings.dense_top_k
        )
        sparse_results = await self._sparse_search(
            query, sparse_indices, self.settings.sparse_top_k
        )

        # Reciprocal rank fusion
        fused: dict[str, dict[str, Any]] = {}
        k = 60  # RRF constant

        for rank, doc in enumerate(dense_results):
            doc_id = doc["id"]
            rrf_score = self.settings.hybrid_alpha / (k + rank + 1)
            if doc_id in fused:
                fused[doc_id]["rrf_score"] += rrf_score
            else:
                fused[doc_id] = {**doc, "rrf_score": rrf_score}

        for rank, doc in enumerate(sparse_results):
            doc_id = doc["id"]
            rrf_score = (1 - self.settings.hybrid_alpha) / (k + rank + 1)
            if doc_id in fused:
                fused[doc_id]["rrf_score"] += rrf_score
            else:
                fused[doc_id] = {**doc, "rrf_score": rrf_score}

        ranked = sorted(fused.values(), key=lambda x: x["rrf_score"], reverse=True)
        return ranked[: self.settings.rerank_top_k]

    # ── Cross-encoder reranking ──────────────────────────────────────

    def _cross_encoder_rerank(
        self, query: str, documents: list[dict[str, Any]], top_k: int | None = None
    ) -> list[dict[str, Any]]:
        """Rerank documents using a cross-encoder model.

        The cross-encoder scores each (query, document) pair independently,
        producing more accurate relevance scores than bi-encoder dot products
        or RRF heuristics.

        Falls back to the input ordering (RRF) if the model is unavailable.
        """
        if not self.settings.cross_encoder_enabled or not documents:
            return documents

        cross_encoder = self._get_cross_encoder()
        if cross_encoder is None:
            return documents

        final_top_k = top_k or self.settings.cross_encoder_top_k

        # Build (query, passage) pairs for the cross-encoder
        pairs: list[list[str]] = []
        for doc in documents:
            passage = doc.get("content", doc.get("abstract", doc.get("title", "")))
            # Truncate passage to avoid exceeding model max length
            passage = passage[:1500] if passage else ""
            pairs.append([query, passage])

        try:
            scores = cross_encoder.predict(pairs)
            # Attach cross-encoder scores
            for doc, score in zip(documents, scores):
                doc["cross_encoder_score"] = float(score)

            reranked = sorted(documents, key=lambda x: x["cross_encoder_score"], reverse=True)
            return reranked[:final_top_k]
        except Exception as exc:
            logger.warning("Cross-encoder reranking failed: %s. Using RRF order.", exc)
            return documents[:final_top_k]

    # ── Modality detection ───────────────────────────────────────────

    @staticmethod
    def _detect_modalities(query: str) -> list[RetrievalMode]:
        """Detect which modalities are relevant to a user query based on keywords.

        Returns a list of detected modalities, or [RetrievalMode.ALL] if no
        specific modality keywords are found.
        """
        detected: list[RetrievalMode] = []
        for mode, patterns in _MODALITY_PATTERNS.items():
            for pattern in patterns:
                if pattern.search(query):
                    detected.append(mode)
                    break
        return detected if detected else [RetrievalMode.ALL]

    def _resolve_collections(
        self, retrieval_mode: RetrievalMode, query: str
    ) -> tuple[list[str], list[str]]:
        """Resolve which Qdrant collections and ES indices to search.

        Takes the explicit retrieval_mode from the request, optionally
        augmented by automatic modality detection from the query text.
        """
        dense_collections: list[str] = []
        sparse_indices: list[str] = []

        if retrieval_mode == RetrievalMode.ALL:
            # Auto-detect from query
            detected = self._detect_modalities(query)
            if RetrievalMode.ALL in detected:
                # No specific modality detected — search all
                modes_to_search = [
                    RetrievalMode.LITERATURE,
                    RetrievalMode.PROTEIN,
                    RetrievalMode.STRUCTURE,
                    RetrievalMode.DNA,
                ]
            else:
                modes_to_search = detected
        else:
            modes_to_search = [retrieval_mode]

        collection_map = {
            RetrievalMode.LITERATURE: (
                self.settings.qdrant_collection_literature,
                self.settings.elasticsearch_index_literature,
            ),
            RetrievalMode.PROTEIN: (
                self.settings.qdrant_collection_protein,
                None,
            ),
            RetrievalMode.STRUCTURE: (
                self.settings.qdrant_collection_structure,
                None,
            ),
            RetrievalMode.DNA: (
                self.settings.qdrant_collection_dna,
                None,
            ),
        }

        for mode in modes_to_search:
            if mode in collection_map:
                coll, idx = collection_map[mode]
                dense_collections.append(coll)
                if idx is not None:
                    sparse_indices.append(idx)

        # Always include datasets if the caller wanted them
        # (handled separately via include_datasets flag in the caller)
        return dense_collections, sparse_indices

    # ── Multi-modal retrieval ────────────────────────────────────────

    async def _multi_modal_retrieve(
        self,
        query: str,
        query_embedding: list[float],
        retrieval_mode: RetrievalMode,
        include_literature: bool,
        include_datasets: bool,
    ) -> list[dict[str, Any]]:
        """Search across protein, literature, structure, and DNA collections.

        Combines results from all relevant modalities using RRF, then
        optionally applies cross-encoder reranking for improved precision.
        """
        dense_collections, sparse_indices = self._resolve_collections(
            retrieval_mode, query
        )

        # Add dataset collections when requested (always literature-adjacent)
        if include_datasets:
            if self.settings.qdrant_collection_datasets not in dense_collections:
                dense_collections.append(self.settings.qdrant_collection_datasets)
            if self.settings.elasticsearch_index_datasets not in sparse_indices:
                sparse_indices.append(self.settings.elasticsearch_index_datasets)

        # If literature was toggled off, remove it
        if not include_literature:
            dense_collections = [
                c for c in dense_collections
                if c != self.settings.qdrant_collection_literature
            ]
            sparse_indices = [
                i for i in sparse_indices
                if i != self.settings.elasticsearch_index_literature
            ]

        # Perform dense + sparse retrieval
        dense_results = await self._dense_search(
            query_embedding, dense_collections, self.settings.dense_top_k
        )
        sparse_results = await self._sparse_search(
            query, sparse_indices, self.settings.sparse_top_k
        ) if sparse_indices else []

        # RRF fusion
        fused: dict[str, dict[str, Any]] = {}
        k = 60

        for rank, doc in enumerate(dense_results):
            doc_id = doc["id"]
            rrf_score = self.settings.hybrid_alpha / (k + rank + 1)
            if doc_id in fused:
                fused[doc_id]["rrf_score"] += rrf_score
            else:
                fused[doc_id] = {**doc, "rrf_score": rrf_score}

        for rank, doc in enumerate(sparse_results):
            doc_id = doc["id"]
            rrf_score = (1 - self.settings.hybrid_alpha) / (k + rank + 1)
            if doc_id in fused:
                fused[doc_id]["rrf_score"] += rrf_score
            else:
                fused[doc_id] = {**doc, "rrf_score": rrf_score}

        ranked = sorted(fused.values(), key=lambda x: x["rrf_score"], reverse=True)
        candidates = ranked[: self.settings.rerank_top_k]

        # Cross-encoder reranking
        reranked = self._cross_encoder_rerank(query, candidates)
        return reranked

    # ── Embedding computation ───────────────────────────────────────

    async def _compute_query_embedding(self, query: str) -> list[float]:
        """Compute embedding for a query string.

        In production, this calls the Triton Inference Server. For now
        uses a deterministic hash-based approach.
        """
        import hashlib
        import struct

        dim = 768  # Standard embedding dimension
        digest = hashlib.sha512(query.encode()).digest()
        repeated = digest * ((dim * 4 // len(digest)) + 1)
        values = struct.unpack(f"{dim}f", repeated[: dim * 4])
        norm = sum(v * v for v in values) ** 0.5
        if norm == 0:
            return [0.0] * dim
        return [v / norm for v in values]

    # ── Chat with streaming ─────────────────────────────────────────

    async def chat_stream(
        self, request: ChatRequest, db: AsyncSession
    ) -> AsyncGenerator[str, None]:
        """Process a chat request and stream the response as SSE events.

        1. Retrieve relevant context via hybrid search
        2. Build prompt with context and conversation history
        3. Stream Claude response with citation tracking
        """
        # Load or create conversation
        conversation_id = request.conversation_id or uuid.uuid4()
        history = await self._load_conversation_history(conversation_id, db)

        # Retrieve context using multi-modal retrieval with cross-encoder reranking
        query_embedding = await self._compute_query_embedding(request.message)
        context_docs = await self._multi_modal_retrieve(
            query=request.message,
            query_embedding=query_embedding,
            retrieval_mode=request.retrieval_mode,
            include_literature=request.include_literature,
            include_datasets=request.include_datasets,
        )

        # Build citations from retrieved documents
        citations: list[Citation] = []
        context_text_parts: list[str] = []
        for i, doc in enumerate(context_docs):
            citation = Citation(
                index=i + 1,
                source_type=doc.get("source_type", "literature"),
                title=doc.get("title", "Unknown"),
                authors=doc.get("authors", []),
                year=doc.get("year"),
                doi=doc.get("doi"),
                url=doc.get("url"),
                snippet=doc.get("content", doc.get("abstract", ""))[:500],
                relevance_score=doc.get("rrf_score", 0.0),
            )
            citations.append(citation)
            context_text_parts.append(
                f"[Source {i + 1}] {doc.get('title', 'Unknown')}\n"
                f"{doc.get('content', doc.get('abstract', ''))}"
            )

        context_text = "\n\n---\n\n".join(context_text_parts)

        # Build messages for Claude
        messages: list[dict[str, str]] = []
        for msg in history:
            messages.append({"role": msg.role.value, "content": msg.content})
        messages.append({"role": "user", "content": request.message})

        system_prompt = (
            f"{self.settings.system_prompt_template}\n\n"
            f"## Retrieved Context\n\n{context_text}"
        )

        # Emit citation event
        citations_data = [c.model_dump(mode="json") for c in citations]
        yield f"event: citations\ndata: {json.dumps(citations_data)}\n\n"

        # Stream Claude response
        client = self._get_anthropic()
        full_response = ""

        async with client.messages.stream(
            model=self.settings.anthropic_model,
            max_tokens=self.settings.max_output_tokens,
            system=system_prompt,
            messages=messages,
        ) as stream:
            async for text in stream.text_stream:
                full_response += text
                yield f"event: token\ndata: {json.dumps({'text': text})}\n\n"

        # Save conversation to database
        await self._save_message(
            conversation_id=conversation_id,
            project_id=request.project_id,
            role=MessageRole.USER,
            content=request.message,
            db=db,
        )
        await self._save_message(
            conversation_id=conversation_id,
            project_id=request.project_id,
            role=MessageRole.ASSISTANT,
            content=full_response,
            citations=citations,
            db=db,
        )

        # Emit done event
        done_data = {
            "conversation_id": str(conversation_id),
            "message_id": str(uuid.uuid4()),
            "citation_count": len(citations),
        }
        yield f"event: done\ndata: {json.dumps(done_data)}\n\n"

    # ── Conversation management ─────────────────────────────────────

    async def _load_conversation_history(
        self, conversation_id: uuid.UUID, db: AsyncSession
    ) -> list[ChatMessage]:
        """Load conversation history from the database."""
        result = await db.execute(
            select(ConversationModel)
            .where(ConversationModel.id == conversation_id)
        )
        conv = result.scalar_one_or_none()
        if conv is None:
            return []

        messages_data = conv.messages or []
        return [
            ChatMessage(
                id=m["id"],
                role=MessageRole(m["role"]),
                content=m["content"],
                created_at=datetime.fromisoformat(m["created_at"]),
            )
            for m in messages_data
        ]

    async def _save_message(
        self,
        conversation_id: uuid.UUID,
        project_id: uuid.UUID,
        role: MessageRole,
        content: str,
        db: AsyncSession,
        citations: list[Citation] | None = None,
    ) -> None:
        """Save a message to the conversation in the database."""
        result = await db.execute(
            select(ConversationModel).where(ConversationModel.id == conversation_id)
        )
        conv = result.scalar_one_or_none()

        message_data = {
            "id": str(uuid.uuid4()),
            "role": role.value,
            "content": content,
            "citations": [c.model_dump(mode="json") for c in (citations or [])],
            "created_at": datetime.now(UTC).isoformat(),
        }

        if conv is None:
            # Create new conversation
            title = content[:100] if role == MessageRole.USER else "New conversation"
            conv = ConversationModel(
                id=conversation_id,
                project_id=project_id,
                title=title,
                messages=[message_data],
                message_count=1,
            )
            db.add(conv)
        else:
            messages = conv.messages or []
            messages.append(message_data)
            conv.messages = messages
            conv.message_count = len(messages)
            conv.updated_at = datetime.now(UTC)

    async def list_conversations(
        self, project_id: uuid.UUID, db: AsyncSession
    ) -> list[ConversationSummary]:
        """List conversations for a project."""
        result = await db.execute(
            select(ConversationModel)
            .where(ConversationModel.project_id == project_id)
            .order_by(ConversationModel.updated_at.desc())
        )
        conversations = result.scalars().all()

        summaries: list[ConversationSummary] = []
        for conv in conversations:
            messages = conv.messages or []
            last_preview = messages[-1]["content"][:200] if messages else None
            summaries.append(
                ConversationSummary(
                    id=conv.id,
                    project_id=conv.project_id,
                    title=conv.title,
                    message_count=conv.message_count,
                    created_at=conv.created_at,
                    updated_at=conv.updated_at,
                    last_message_preview=last_preview,
                )
            )
        return summaries

    async def get_conversation(
        self, conversation_id: uuid.UUID, db: AsyncSession
    ) -> Conversation:
        """Get a conversation with all messages."""
        result = await db.execute(
            select(ConversationModel).where(ConversationModel.id == conversation_id)
        )
        conv = result.scalar_one()

        messages_data = conv.messages or []
        messages = [
            ChatMessage(
                id=m["id"],
                role=MessageRole(m["role"]),
                content=m["content"],
                citations=[Citation(**c) for c in m.get("citations", [])],
                created_at=datetime.fromisoformat(m["created_at"]),
            )
            for m in messages_data
        ]

        return Conversation(
            id=conv.id,
            project_id=conv.project_id,
            title=conv.title,
            messages=messages,
            created_at=conv.created_at,
            updated_at=conv.updated_at,
            message_count=conv.message_count,
        )

    async def delete_conversation(
        self, conversation_id: uuid.UUID, db: AsyncSession
    ) -> None:
        """Delete a conversation."""
        await db.execute(
            delete(ConversationModel).where(ConversationModel.id == conversation_id)
        )

    async def submit_feedback(
        self,
        conversation_id: uuid.UUID,
        message_id: uuid.UUID,
        rating: FeedbackRating,
        comment: str | None,
        db: AsyncSession,
    ) -> FeedbackResponse:
        """Record feedback on an AI response."""
        feedback_id = uuid.uuid4()

        feedback = FeedbackModel(
            id=feedback_id,
            conversation_id=conversation_id,
            message_id=message_id,
            rating=rating.value,
            comment=comment,
        )
        db.add(feedback)

        return FeedbackResponse(
            message="Feedback recorded",
            feedback_id=feedback_id,
        )


# ── Lightweight ORM models for conversations ────────────────────────
# These are defined here to keep the service self-contained. In a
# production system they would live in a shared models module.

from sqlalchemy import DateTime, Integer, String, Text, Uuid, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from services.core.database import Base


class ConversationModel(Base):
    """Stored conversation with messages as JSONB array."""

    __tablename__ = "conversations"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False, default="New conversation")
    messages: Mapped[list[dict]] = mapped_column(JSONB, nullable=False, default=list)
    message_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class FeedbackModel(Base):
    """User feedback on an AI response."""

    __tablename__ = "chat_feedback"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conversation_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    message_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    rating: Mapped[str] = mapped_column(String(20), nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
