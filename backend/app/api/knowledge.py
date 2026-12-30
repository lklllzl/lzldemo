from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile

from app.api.deps import (
    EmbeddingProviderDep,
    PaginationDep,
    SessionDep,
    SettingsDep,
    VectorStoreDep,
    require_permissions,
)
from app.core.auth_context import AuthenticatedUser
from app.core.errors import AppError, ErrorCode
from app.core.response import ApiResponse, success
from app.models.enums import FaultType, PermissionCode
from app.rag.indexer import (
    delete_document as indexer_delete_document,
    ingest_file,
    ingest_text,
    reindex_document,
)
from app.rag.loaders import detect_file_type
from app.schemas.common import PageData
from app.schemas.knowledge import (
    KnowledgeDeleteData,
    KnowledgeDocumentOut,
    KnowledgeTextCreate,
)
from app.services import knowledge_service as service


router = APIRouter(prefix="/knowledge", tags=["knowledge"])


def _actor(permission: PermissionCode):
    return Annotated[AuthenticatedUser, Depends(require_permissions(permission))]


async def _read_upload_limited(file: UploadFile, max_bytes: int) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise AppError(ErrorCode.FILE_TOO_LARGE)
        chunks.append(chunk)
    return b"".join(chunks)


@router.get("", response_model=ApiResponse[PageData[KnowledgeDocumentOut]])
async def list_knowledge(
    _: _actor(PermissionCode.KNOWLEDGE_READ),
    session: SessionDep,
    pagination: PaginationDep,
    category: FaultType | None = Query(default=None),
    keyword: str | None = Query(default=None, max_length=100),
) -> ApiResponse:
    rows, total = await service.list_documents(
        session,
        page=pagination.page,
        page_size=pagination.page_size,
        category=category,
        keyword=keyword,
    )
    return success(
        PageData[KnowledgeDocumentOut](
            list=[KnowledgeDocumentOut.model_validate(row) for row in rows],
            total=total,
            page=pagination.page,
            page_size=pagination.page_size,
        )
    )


@router.post("/text", response_model=ApiResponse[KnowledgeDocumentOut])
async def create_text_document(
    payload: KnowledgeTextCreate,
    _: _actor(PermissionCode.KNOWLEDGE_WRITE),
    session: SessionDep,
    settings: SettingsDep,
    embeddings: EmbeddingProviderDep,
    vector_store: VectorStoreDep,
) -> ApiResponse:
    document = await ingest_text(
        session,
        settings,
        embeddings,
        vector_store,
        title=payload.title,
        category=payload.category.value,
        content=payload.content,
        source=payload.source,
        version=payload.version,
        author=payload.author,
    )
    return success(KnowledgeDocumentOut.model_validate(document), message="知识入库成功")


@router.post("/file", response_model=ApiResponse[KnowledgeDocumentOut])
async def create_file_document(
    _: _actor(PermissionCode.KNOWLEDGE_WRITE),
    session: SessionDep,
    settings: SettingsDep,
    embeddings: EmbeddingProviderDep,
    vector_store: VectorStoreDep,
    title: Annotated[str, Form(min_length=1, max_length=200)],
    category: Annotated[FaultType, Form()],
    file: Annotated[UploadFile, File()],
    source: Annotated[str | None, Form(max_length=200)] = None,
    version: Annotated[str | None, Form(max_length=20)] = None,
    author: Annotated[str | None, Form(max_length=100)] = None,
) -> ApiResponse:
    try:
        detect_file_type(file.filename)
        data = await _read_upload_limited(file, settings.max_upload_mb * 1024 * 1024)
    finally:
        await file.close()
    document = await ingest_file(
        session,
        settings,
        embeddings,
        vector_store,
        title=title,
        category=category.value,
        filename=file.filename,
        data=data,
        source=source,
        version=version,
        author=author,
    )
    return success(KnowledgeDocumentOut.model_validate(document), message="知识入库成功")


@router.get("/{document_id}", response_model=ApiResponse[KnowledgeDocumentOut])
async def get_knowledge(
    document_id: int,
    _: _actor(PermissionCode.KNOWLEDGE_READ),
    session: SessionDep,
) -> ApiResponse:
    document = await service.get_document(session, document_id)
    return success(KnowledgeDocumentOut.model_validate(document))


@router.delete("/{document_id}", response_model=ApiResponse[KnowledgeDeleteData])
async def delete_knowledge(
    document_id: int,
    _: _actor(PermissionCode.KNOWLEDGE_DELETE),
    session: SessionDep,
    settings: SettingsDep,
    vector_store: VectorStoreDep,
) -> ApiResponse:
    await indexer_delete_document(session, settings, vector_store, document_id)
    return success(KnowledgeDeleteData(id=document_id), message="知识文档已删除")


@router.post("/{document_id}/reindex", response_model=ApiResponse[KnowledgeDocumentOut])
async def reindex_knowledge(
    document_id: int,
    _: _actor(PermissionCode.KNOWLEDGE_REINDEX),
    session: SessionDep,
    settings: SettingsDep,
    embeddings: EmbeddingProviderDep,
    vector_store: VectorStoreDep,
) -> ApiResponse:
    document = await reindex_document(session, settings, embeddings, vector_store, document_id)
    return success(KnowledgeDocumentOut.model_validate(document), message="索引重建完成")
