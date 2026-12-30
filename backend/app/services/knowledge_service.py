from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ErrorCode
from app.models.enums import FaultType
from app.models.knowledge import KnowledgeDocument


async def list_documents(
    session: AsyncSession,
    *,
    page: int,
    page_size: int,
    category: FaultType | None = None,
    keyword: str | None = None,
) -> tuple[list[KnowledgeDocument], int]:
    conditions = []
    if category is not None:
        conditions.append(KnowledgeDocument.category == category.value)
    if keyword and keyword.strip():
        term = keyword.strip()
        conditions.append(
            or_(
                KnowledgeDocument.title.contains(term, autoescape=True),
                KnowledgeDocument.content.contains(term, autoescape=True),
                KnowledgeDocument.source.contains(term, autoescape=True),
                KnowledgeDocument.author.contains(term, autoescape=True),
            )
        )
    total = int(
        await session.scalar(
            select(func.count()).select_from(KnowledgeDocument).where(*conditions)
        )
        or 0
    )
    rows = (
        await session.scalars(
            select(KnowledgeDocument)
            .where(*conditions)
            .order_by(KnowledgeDocument.updated_at.desc(), KnowledgeDocument.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    return list(rows), total


async def get_document(session: AsyncSession, document_id: int) -> KnowledgeDocument:
    document = await session.get(KnowledgeDocument, document_id)
    if document is None:
        raise AppError(ErrorCode.RESOURCE_NOT_FOUND, "知识库文档不存在")
    return document

