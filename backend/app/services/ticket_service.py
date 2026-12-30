from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.auth_context import AuthenticatedUser
from app.core.errors import AppError, ErrorCode
from app.models.enums import (
    ALLOWED_TICKET_TRANSITIONS,
    PermissionCode,
    TaskStatus,
    TicketPriority,
    TicketStatus,
)
from app.models.rbac import User
from app.models.task import AnalysisTask
from app.models.ticket import Ticket, TicketStatusLog
from app.schemas.ticket import TicketCreate, TicketStatusUpdate, TicketUpdate


_TICKET_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTUVWXYZ"


def _generate_ticket_no() -> str:
    date_part = datetime.now(timezone.utc).strftime("%Y%m%d")
    random_part = "".join(secrets.choice(_TICKET_ALPHABET) for _ in range(8))
    return f"TK{date_part}{random_part}"


def can_read_ticket(actor: AuthenticatedUser, ticket: Ticket) -> bool:
    return actor.has(PermissionCode.TICKET_READ_ANY) or ticket.creator_id == actor.id


def ensure_can_read_ticket(actor: AuthenticatedUser, ticket: Ticket) -> None:
    if not can_read_ticket(actor, ticket):
        raise AppError(ErrorCode.FORBIDDEN, "无权访问该工单")


async def get_ticket(
    session: AsyncSession,
    ticket_id: int,
    *,
    include_deleted: bool = False,
) -> Ticket | None:
    stmt = select(Ticket).where(Ticket.id == ticket_id)
    if not include_deleted:
        stmt = stmt.where(Ticket.is_deleted.is_(False))
    return await session.scalar(stmt)


async def get_ticket_with_logs(session: AsyncSession, ticket_id: int) -> Ticket | None:
    stmt = (
        select(Ticket)
        .where(Ticket.id == ticket_id, Ticket.is_deleted.is_(False))
        .options(selectinload(Ticket.status_logs))
    )
    return await session.scalar(stmt)


async def get_ticket_for_update(session: AsyncSession, ticket_id: int) -> Ticket | None:
    stmt = select(Ticket).where(Ticket.id == ticket_id).with_for_update()
    return await session.scalar(stmt)


async def list_tickets(
    session: AsyncSession,
    actor: AuthenticatedUser,
    *,
    page: int,
    page_size: int,
    status: TicketStatus | None = None,
    fault_type: str | None = None,
    priority: TicketPriority | None = None,
    keyword: str | None = None,
    assignee_id: int | None = None,
    creator_id: int | None = None,
) -> tuple[list[Ticket], int]:
    conditions = [Ticket.is_deleted.is_(False)]
    if not actor.has(PermissionCode.TICKET_READ_ANY):
        conditions.append(Ticket.creator_id == actor.id)
    elif creator_id is not None:
        conditions.append(Ticket.creator_id == creator_id)
    if status is not None:
        conditions.append(Ticket.status == status.value)
    if fault_type:
        conditions.append(Ticket.fault_type == fault_type)
    if priority is not None:
        conditions.append(Ticket.priority == priority.value)
    if assignee_id is not None:
        conditions.append(Ticket.assignee_id == assignee_id)
    if keyword and keyword.strip():
        pattern_term = keyword.strip()
        conditions.append(
            or_(
                Ticket.title.contains(pattern_term, autoescape=True),
                Ticket.description.contains(pattern_term, autoescape=True),
            )
        )

    total = int(
        await session.scalar(select(func.count()).select_from(Ticket).where(*conditions)) or 0
    )
    rows = (
        await session.scalars(
            select(Ticket)
            .where(*conditions)
            .order_by(Ticket.created_at.desc(), Ticket.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    return list(rows), total


async def create_ticket(
    session: AsyncSession, actor: AuthenticatedUser, payload: TicketCreate
) -> Ticket:
    for attempt in range(4):
        ticket = Ticket(
            ticket_no=_generate_ticket_no(),
            title=payload.title,
            description=payload.description,
            fault_type=payload.fault_type.value,
            priority=payload.priority.value,
            status=TicketStatus.PENDING.value,
            creator_id=actor.id,
            is_deleted=False,
        )
        session.add(ticket)
        try:
            await session.commit()
            return ticket
        except IntegrityError:
            await session.rollback()
            if attempt == 3:
                raise
    raise AppError(ErrorCode.INTERNAL_ERROR)


async def update_ticket(
    session: AsyncSession, actor: AuthenticatedUser, ticket_id: int, payload: TicketUpdate
) -> Ticket:
    ticket = await get_ticket(session, ticket_id, include_deleted=True)
    if ticket is None:
        raise AppError(ErrorCode.RESOURCE_NOT_FOUND, "工单不存在")
    if ticket.is_deleted:
        raise AppError(ErrorCode.TICKET_DELETED)
    if ticket.status == TicketStatus.CLOSED.value:
        raise AppError(ErrorCode.TICKET_CLOSED_IMMUTABLE)
    changes = payload.model_dump(exclude_unset=True)
    if "assignee_id" in changes and changes["assignee_id"] is not None:
        assignee = await session.get(User, changes["assignee_id"])
        if assignee is None or not assignee.status:
            raise AppError(ErrorCode.VALIDATION_ERROR, "处理人不存在或已禁用")
    if "title" in changes:
        ticket.title = changes["title"]
    if "description" in changes:
        ticket.description = changes["description"]
    if "fault_type" in changes:
        ticket.fault_type = (
            changes["fault_type"].value
            if hasattr(changes["fault_type"], "value")
            else changes["fault_type"]
        )
    if "priority" in changes:
        ticket.priority = (
            changes["priority"].value if hasattr(changes["priority"], "value") else changes["priority"]
        )
    if "assignee_id" in changes:
        ticket.assignee_id = changes["assignee_id"]
    await session.commit()
    return ticket


async def transition_ticket(
    session: AsyncSession,
    actor: AuthenticatedUser,
    ticket_id: int,
    target_status: TicketStatus,
    solution: str | None = None,
    *,
    require_resolved_source: bool = False,
    lock: bool = False,
) -> Ticket:
    if lock:
        ticket = await get_ticket_for_update(session, ticket_id)
    else:
        ticket = await get_ticket(session, ticket_id, include_deleted=True)
    if ticket is None:
        raise AppError(ErrorCode.RESOURCE_NOT_FOUND, "工单不存在")
    if ticket.is_deleted:
        raise AppError(ErrorCode.TICKET_DELETED)
    current = TicketStatus(ticket.status)
    if require_resolved_source and current != TicketStatus.RESOLVED:
        raise AppError(ErrorCode.INVALID_STATUS_TRANSITION, "只有 resolved 工单可以关闭")
    if target_status not in ALLOWED_TICKET_TRANSITIONS[current]:
        raise AppError(
            ErrorCode.INVALID_STATUS_TRANSITION,
            f"不允许从 {current.value} 流转到 {target_status.value}",
        )
    if target_status == TicketStatus.RESOLVED:
        cleaned = (solution or "").strip()
        if not cleaned:
            raise AppError(ErrorCode.SOLUTION_REQUIRED)
        ticket.solution = cleaned
        if ticket.resolved_at is None:
            ticket.resolved_at = datetime.now(timezone.utc).replace(tzinfo=None)
    previous = ticket.status
    ticket.status = target_status.value
    session.add(
        TicketStatusLog(
            ticket_id=ticket.id,
            from_status=previous,
            to_status=target_status.value,
            operator_id=actor.id,
        )
    )
    await session.commit()
    return ticket


async def soft_delete_ticket(
    session: AsyncSession, actor: AuthenticatedUser, ticket_id: int
) -> Ticket:
    ticket = await get_ticket(session, ticket_id, include_deleted=True)
    if ticket is None:
        raise AppError(ErrorCode.RESOURCE_NOT_FOUND, "工单不存在")
    if ticket.is_deleted:
        raise AppError(ErrorCode.TICKET_DELETED)
    ticket.is_deleted = True
    await session.commit()
    return ticket


def require_solution_if_resolved(payload: TicketStatusUpdate) -> None:
    if payload.status == TicketStatus.RESOLVED and not payload.solution:
        raise AppError(ErrorCode.SOLUTION_REQUIRED)


def _generate_task_id() -> str:
    return f"a_{datetime.now(timezone.utc).strftime('%Y%m%d')}_{uuid.uuid4().hex[:16]}"


async def start_analysis(
    session: AsyncSession, actor: AuthenticatedUser, ticket_id: int
) -> AnalysisTask:
    ticket = await get_ticket_for_update(session, ticket_id)
    if ticket is None:
        raise AppError(ErrorCode.RESOURCE_NOT_FOUND, "工单不存在")
    if ticket.is_deleted:
        raise AppError(ErrorCode.TICKET_DELETED)
    ensure_can_read_ticket(actor, ticket)
    existing = await session.scalar(
        select(AnalysisTask)
        .where(
            AnalysisTask.ticket_id == ticket_id,
            AnalysisTask.status.in_([TaskStatus.PENDING.value, TaskStatus.RUNNING.value]),
        )
        .order_by(AnalysisTask.created_at.desc(), AnalysisTask.id.desc())
        .limit(1)
    )
    if existing is not None:
        await session.commit()
        return existing
    task = AnalysisTask(
        task_id=_generate_task_id(),
        ticket_id=ticket_id,
        requested_by=actor.id,
        status=TaskStatus.PENDING.value,
        attempts=0,
    )
    session.add(task)
    await session.commit()
    return task


async def get_latest_analysis(
    session: AsyncSession, actor: AuthenticatedUser, ticket_id: int, task_id: str | None = None
) -> AnalysisTask:
    ticket = await get_ticket(session, ticket_id)
    if ticket is None:
        raise AppError(ErrorCode.RESOURCE_NOT_FOUND, "工单不存在")
    ensure_can_read_ticket(actor, ticket)
    stmt = select(AnalysisTask).where(AnalysisTask.ticket_id == ticket_id)
    if task_id:
        stmt = stmt.where(AnalysisTask.task_id == task_id)
    task = await session.scalar(stmt.order_by(AnalysisTask.created_at.desc(), AnalysisTask.id.desc()).limit(1))
    if task is None:
        raise AppError(ErrorCode.RESOURCE_NOT_FOUND, "分析任务不存在")
    return task
