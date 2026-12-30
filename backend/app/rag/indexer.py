from __future__ import annotations

import asyncio
import hashlib
import logging
import uuid
from pathlib import Path

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError, ErrorCode
from app.models.enums import (
    BUSY_VECTOR_STATUSES,
    KnowledgeSourceType,
    VectorStatus,
)
from app.models.knowledge import KnowledgeChunk, KnowledgeDocument
from app.rag.chunking import split_blocks
from app.rag.embeddings import EmbeddingProvider
from app.rag.loaders import ParsedBlock, detect_file_type, normalize_text, parse_document_bytes
from app.rag.milvus import MilvusStore


logger = logging.getLogger("app.rag.indexer")
_UPSERT_BATCH = 64
_MAX_STORED_CONTENT_BYTES = 15_000_000


def _clean_optional(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def _clean_title(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise AppError(ErrorCode.VALIDATION_ERROR, "文档标题不能为空")
    return cleaned


def _content_hash(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _safe_upload_path(settings: Settings, source_path: str | None) -> Path | None:
    if not source_path:
        return None
    base = settings.upload_dir.resolve()
    candidate = (base / source_path).resolve()
    if candidate == base or base not in candidate.parents:
        return None
    return candidate


async def _store_upload(settings: Settings, filename: str | None, data: bytes) -> str:
    suffix = Path(filename or "").suffix.lower()
    target_dir = settings.upload_dir / "knowledge"
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"{uuid.uuid4().hex}{suffix}"
    await asyncio.to_thread(target.write_bytes, data)
    return target.relative_to(settings.upload_dir).as_posix()


async def _remove_upload(settings: Settings, source_path: str | None) -> None:
    target = _safe_upload_path(settings, source_path)
    if target is None:
        return
    try:
        await asyncio.to_thread(target.unlink, True)
    except OSError:
        logger.warning("remove knowledge upload failed path=%s", target)


async def _upsert_rows(vector_store: MilvusStore, rows: list[dict]) -> None:
    for start in range(0, len(rows), _UPSERT_BATCH):
        await vector_store.upsert(rows[start : start + _UPSERT_BATCH])


async def _mark_failed(session: AsyncSession, document_id: int, message: str) -> None:
    try:
        await session.rollback()
        await session.execute(
            update(KnowledgeDocument)
            .where(KnowledgeDocument.id == document_id)
            .values(vector_status=VectorStatus.FAILED.value, vector_error=message[:500])
        )
        await session.commit()
    except Exception:
        logger.exception("failed to persist knowledge document failure state id=%s", document_id)
        try:
            await session.rollback()
        except Exception:
            pass


async def _cleanup_vectors(vector_store: MilvusStore, document_id: int) -> None:
    try:
        await vector_store.delete_by_document_ids([document_id])
    except Exception as exc:
        logger.warning(
            "best-effort cleanup vectors failed document_id=%s error=%s",
            document_id,
            type(exc).__name__,
        )


def _failure_app_error(exc: Exception, document_id: int) -> AppError:
    data = {"document_id": document_id, "vector_status": VectorStatus.FAILED.value}
    if isinstance(exc, AppError):
        return AppError(
            exc.code,
            exc.message,
            data=data,
            log_detail=exc.log_detail,
        )
    if isinstance(exc, IntegrityError):
        return AppError(ErrorCode.INTERNAL_ERROR, data=data, log_detail="integrity error while indexing")
    return AppError(
        ErrorCode.INTERNAL_ERROR,
        data=data,
        log_detail=f"{type(exc).__name__}: {exc}",
    )


async def _prepare_rows(
    settings: Settings,
    embeddings: EmbeddingProvider,
    document_id: int,
    category: str,
    blocks: list[ParsedBlock],
) -> tuple[list[KnowledgeChunk], list[dict]]:
    chunks = split_blocks(blocks, settings)
    vectors = await embeddings.embed_documents([chunk.content for chunk in chunks])
    if len(vectors) != len(chunks):
        raise AppError(
            ErrorCode.EMBEDDING_FAILED,
            "Embedding 返回数量与文本片段数量不一致",
            log_detail=f"chunks={len(chunks)}, vectors={len(vectors)}",
        )
    model_chunks: list[KnowledgeChunk] = []
    rows: list[dict] = []
    for chunk, vector in zip(chunks, vectors, strict=True):
        vector_id = f"{document_id}-{uuid.uuid4().hex}"
        model_chunks.append(
            KnowledgeChunk(
                document_id=document_id,
                chunk_index=chunk.chunk_index,
                content=chunk.content,
                vector_id=vector_id,
                metadata_json=chunk.metadata,
            )
        )
        rows.append(
            {
                "id": vector_id,
                "document_id": document_id,
                "category": category,
                "embedding": vector,
            }
        )
    return model_chunks, rows


async def _create_pending_document(
    session: AsyncSession,
    *,
    title: str,
    category: str,
    source_type: KnowledgeSourceType,
    source_path: str | None,
    source: str | None,
    version: str | None,
    author: str | None,
    content: str,
    content_hash: str,
) -> KnowledgeDocument:
    document = KnowledgeDocument(
        title=title,
        category=category,
        source_type=source_type.value,
        source_path=source_path,
        source=source,
        version=version,
        author=author,
        content=content,
        content_hash=content_hash,
        chunk_count=0,
        vector_status=VectorStatus.PENDING.value,
    )
    session.add(document)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise AppError(ErrorCode.RESOURCE_CONFLICT, "相同内容的文档已存在") from exc
    return document


async def ingest_text(
    session: AsyncSession,
    settings: Settings,
    embeddings: EmbeddingProvider,
    vector_store: MilvusStore,
    *,
    title: str,
    category: str,
    content: str,
    source: str | None = None,
    version: str | None = None,
    author: str | None = None,
) -> KnowledgeDocument:
    title = _clean_title(title)
    normalized = normalize_text(content)
    if not normalized:
        raise AppError(ErrorCode.VALIDATION_ERROR, "知识库正文不能为空")
    if len(normalized.encode("utf-8")) > _MAX_STORED_CONTENT_BYTES:
        raise AppError(ErrorCode.FILE_CONTENT_INVALID, "知识库正文过长")
    digest = _content_hash(normalized)
    existing = await session.scalar(
        select(KnowledgeDocument.id).where(KnowledgeDocument.content_hash == digest)
    )
    if existing is not None:
        raise AppError(ErrorCode.RESOURCE_CONFLICT, "相同内容的文档已存在")
    document = await _create_pending_document(
        session,
        title=title,
        category=category,
        source_type=KnowledgeSourceType.TEXT,
        source_path=None,
        source=_clean_optional(source),
        version=_clean_optional(version),
        author=_clean_optional(author),
        content=normalized,
        content_hash=digest,
    )
    return await _run_initial_index(
        session,
        settings,
        embeddings,
        vector_store,
        document,
        [ParsedBlock(text=normalized, metadata={"page": None})],
    )


async def ingest_file(
    session: AsyncSession,
    settings: Settings,
    embeddings: EmbeddingProvider,
    vector_store: MilvusStore,
    *,
    title: str,
    category: str,
    filename: str | None,
    data: bytes,
    source: str | None = None,
    version: str | None = None,
    author: str | None = None,
) -> KnowledgeDocument:
    title = _clean_title(title)
    detect_file_type(filename)
    parsed = await asyncio.to_thread(parse_document_bytes, filename, data)
    if len(parsed.content.encode("utf-8")) > _MAX_STORED_CONTENT_BYTES:
        raise AppError(ErrorCode.FILE_CONTENT_INVALID, "知识库正文过长")
    digest = _content_hash(parsed.content)
    existing = await session.scalar(
        select(KnowledgeDocument.id).where(KnowledgeDocument.content_hash == digest)
    )
    if existing is not None:
        raise AppError(ErrorCode.RESOURCE_CONFLICT, "相同内容的文档已存在")
    source_path = await _store_upload(settings, filename, data)
    try:
        document = await _create_pending_document(
            session,
            title=title,
            category=category,
            source_type=parsed.source_type,
            source_path=source_path,
            source=_clean_optional(source),
            version=_clean_optional(version),
            author=_clean_optional(author),
            content=parsed.content,
            content_hash=digest,
        )
    except Exception:
        await _remove_upload(settings, source_path)
        raise
    return await _run_initial_index(
        session, settings, embeddings, vector_store, document, parsed.blocks
    )


async def _run_initial_index(
    session: AsyncSession,
    settings: Settings,
    embeddings: EmbeddingProvider,
    vector_store: MilvusStore,
    document: KnowledgeDocument,
    blocks: list[ParsedBlock],
) -> KnowledgeDocument:
    doc_id = document.id
    try:
        document.vector_status = VectorStatus.INDEXING.value
        document.vector_error = None
        await session.commit()
        model_chunks, rows = await _prepare_rows(
            settings, embeddings, doc_id, document.category, blocks
        )
        await _upsert_rows(vector_store, rows)
        await session.execute(delete(KnowledgeChunk).where(KnowledgeChunk.document_id == doc_id))
        session.add_all(model_chunks)
        await session.execute(
            update(KnowledgeDocument)
            .where(KnowledgeDocument.id == doc_id)
            .values(
                vector_status=VectorStatus.INDEXED.value,
                chunk_count=len(model_chunks),
                vector_error=None,
            )
        )
        await session.commit()
        await session.refresh(document)
        return document
    except Exception as exc:
        await _cleanup_vectors(vector_store, doc_id)
        await _mark_failed(session, doc_id, f"{type(exc).__name__}: {exc}")
        raise _failure_app_error(exc, doc_id) from exc


async def reindex_document(
    session: AsyncSession,
    settings: Settings,
    embeddings: EmbeddingProvider,
    vector_store: MilvusStore,
    document_id: int,
) -> KnowledgeDocument:
    document = await session.scalar(
        select(KnowledgeDocument)
        .where(KnowledgeDocument.id == document_id)
        .with_for_update()
    )
    if document is None:
        raise AppError(ErrorCode.RESOURCE_NOT_FOUND, "知识库文档不存在")
    if document.vector_status in BUSY_VECTOR_STATUSES:
        raise AppError(ErrorCode.DOCUMENT_BUSY)
    previous_status = document.vector_status
    document.vector_status = VectorStatus.REINDEXING.value
    document.vector_error = None
    await session.commit()
    try:
        blocks = await _blocks_for_reindex(settings, document)
        model_chunks, rows = await _prepare_rows(
            settings, embeddings, document.id, document.category, blocks
        )
        await vector_store.delete_by_document_ids([document.id])
        await _upsert_rows(vector_store, rows)
        await session.execute(
            delete(KnowledgeChunk).where(KnowledgeChunk.document_id == document.id)
        )
        session.add_all(model_chunks)
        await session.execute(
            update(KnowledgeDocument)
            .where(KnowledgeDocument.id == document.id)
            .values(
                vector_status=VectorStatus.INDEXED.value,
                chunk_count=len(model_chunks),
                vector_error=None,
            )
        )
        await session.commit()
        await session.refresh(document)
        return document
    except Exception as exc:
        await _cleanup_vectors(vector_store, document_id)
        await _mark_failed(session, document_id, f"{type(exc).__name__}: {exc}")
        if previous_status == VectorStatus.INDEXED.value:
            logger.error("reindex failed for indexed document id=%s", document_id)
        raise _failure_app_error(exc, document_id) from exc


async def _blocks_for_reindex(
    settings: Settings, document: KnowledgeDocument
) -> list[ParsedBlock]:
    if document.source_type == KnowledgeSourceType.PDF.value:
        path = _safe_upload_path(settings, document.source_path)
        if path is not None and path.exists():
            try:
                data = await asyncio.to_thread(path.read_bytes)
                parsed = await asyncio.to_thread(
                    parse_document_bytes, path.name, data
                )
                return parsed.blocks
            except Exception:
                logger.warning(
                    "reparse uploaded PDF failed document_id=%s, fallback to stored content",
                    document.id,
                    exc_info=True,
                )
        fallback = normalize_text(document.content)
        if not fallback:
            raise AppError(ErrorCode.FILE_CONTENT_INVALID, "文档没有可用正文")
        return [ParsedBlock(text=fallback, metadata={"page": None})]
    normalized = normalize_text(document.content)
    if not normalized:
        raise AppError(ErrorCode.FILE_CONTENT_INVALID, "文档没有可用正文")
    return [ParsedBlock(text=normalized, metadata={"page": None})]


async def delete_document(
    session: AsyncSession,
    settings: Settings,
    vector_store: MilvusStore,
    document_id: int,
) -> None:
    document = await session.scalar(
        select(KnowledgeDocument)
        .where(KnowledgeDocument.id == document_id)
        .with_for_update()
    )
    if document is None:
        raise AppError(ErrorCode.RESOURCE_NOT_FOUND, "知识库文档不存在")
    if document.vector_status in (VectorStatus.INDEXING.value, VectorStatus.REINDEXING.value):
        raise AppError(ErrorCode.DOCUMENT_BUSY)
    source_path = document.source_path
    document.vector_status = VectorStatus.DELETING.value
    await session.commit()
    try:
        await vector_store.delete_by_document_ids([document_id])
    except Exception as exc:
        await _mark_failed(session, document_id, f"{type(exc).__name__}: {exc}")
        app_error = (
            exc
            if isinstance(exc, AppError)
            else AppError(
                ErrorCode.VECTOR_STORE_UNAVAILABLE,
                log_detail=f"{type(exc).__name__}: {exc}",
            )
        )
        raise AppError(
            app_error.code,
            app_error.message,
            data={"document_id": document_id, "vector_status": VectorStatus.FAILED.value},
            log_detail=app_error.log_detail,
        ) from exc
    try:
        await session.execute(
            delete(KnowledgeChunk).where(KnowledgeChunk.document_id == document_id)
        )
        await session.execute(
            delete(KnowledgeDocument).where(KnowledgeDocument.id == document_id)
        )
        await session.commit()
    except Exception as exc:
        await session.rollback()
        await _mark_failed(session, document_id, f"{type(exc).__name__}: {exc}")
        raise AppError(
            ErrorCode.INTERNAL_ERROR,
            data={"document_id": document_id, "vector_status": VectorStatus.FAILED.value},
            log_detail=f"delete knowledge metadata failed: {type(exc).__name__}: {exc}",
        ) from exc
    await _remove_upload(settings, source_path)
