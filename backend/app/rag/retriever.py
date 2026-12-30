from __future__ import annotations

import logging
from dataclasses import asdict, dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.errors import AppError, ErrorCode
from app.models.enums import VectorStatus
from app.models.knowledge import KnowledgeChunk, KnowledgeDocument
from app.rag.embeddings import EmbeddingProvider
from app.rag.milvus import MilvusStore


logger = logging.getLogger("app.rag.retriever")


@dataclass(slots=True)
class RetrievedChunk:
    document_id: int
    chunk_id: str
    vector_id: str
    title: str
    content: str
    category: str
    source: str | None
    source_type: str
    score: float
    metadata: dict[str, Any]

    def to_source(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "type": "knowledge",
            "document_id": self.document_id,
            "chunk_id": self.chunk_id,
            "title": self.title,
            "category": self.category,
            "source": self.source,
            "score": round(float(self.score), 4),
        }
        page = (self.metadata or {}).get("page")
        if page is not None:
            data["page"] = page
        return data

    def to_tool_result(self) -> dict[str, Any]:
        data = asdict(self)
        data["score"] = round(float(self.score), 4)
        return data


async def retrieve(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    query: str,
    settings: Settings,
    embeddings: EmbeddingProvider,
    vector_store: MilvusStore,
    top_k: int | None = None,
    category: str | None = None,
) -> list[RetrievedChunk]:
    query = (query or "").strip()
    if not query:
        raise AppError(ErrorCode.VALIDATION_ERROR, "检索问题不能为空")
    if len(query) > 500:
        raise AppError(ErrorCode.VALIDATION_ERROR, "检索问题不能超过 500 字")
    k = top_k if top_k is not None else settings.rag_top_k
    k = max(1, min(int(k), 20))

    query_vector = await embeddings.embed_query(query)
    candidate_limit = min(max(k * settings.rag_candidate_multiplier, k), 200)
    hits = await vector_store.search(query_vector, top_k=candidate_limit, category=category)
    if not hits:
        return []
    vector_ids = list({hit.vector_id for hit in hits})
    try:
        # Embedding + Milvus 搜索已在上面完成；这里才开启短数据库会话
        async with session_factory() as session:
            rows = (
                await session.execute(
                    select(KnowledgeChunk, KnowledgeDocument)
                    .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeChunk.document_id)
                    .where(
                        KnowledgeChunk.vector_id.in_(vector_ids),
                        KnowledgeDocument.vector_status == VectorStatus.INDEXED.value,
                    )
                )
            ).all()
    except SQLAlchemyError as exc:
        logger.warning("retrieval MySQL verification failed: %s", type(exc).__name__)
        raise AppError(
            ErrorCode.RETRIEVAL_FAILED,
            log_detail=f"{type(exc).__name__}: {exc}",
        ) from exc

    by_vector = {chunk.vector_id: (chunk, document) for chunk, document in rows}
    results: list[RetrievedChunk] = []
    seen: set[str] = set()
    for hit in hits:
        if hit.vector_id in seen:
            continue
        seen.add(hit.vector_id)
        pair = by_vector.get(hit.vector_id)
        if pair is None:
            continue
        if hit.score < settings.rag_score_threshold:
            continue
        chunk, document = pair
        if category is not None and document.category != category:
            continue
        results.append(
            RetrievedChunk(
                document_id=document.id,
                chunk_id=str(chunk.id),
                vector_id=chunk.vector_id,
                title=document.title,
                content=chunk.content,
                category=document.category,
                source=document.source,
                source_type=document.source_type,
                score=float(hit.score),
                metadata=chunk.metadata_json or {},
            )
        )
        if len(results) >= k:
            break
    return results
