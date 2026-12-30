from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import (
    PaginationDep,
    SessionDep,
    require_permissions,
)
from app.core.auth_context import AuthenticatedUser
from app.core.errors import AppError, ErrorCode
from app.core.response import ApiResponse, success
from app.models.enums import FaultType, PermissionCode, TicketPriority, TicketStatus
from app.models.ticket import Ticket
from app.schemas.common import PageData
from app.schemas.ticket import (
    AnalysisStartData,
    AnalysisTaskData,
    TicketCreate,
    TicketDeleteData,
    TicketDetailOut,
    TicketOut,
    TicketStatusUpdate,
    TicketUpdate,
)
from app.services import ticket_service as service


router = APIRouter(prefix="/tickets", tags=["tickets"])


def _actor(permission: PermissionCode):
    return Annotated[AuthenticatedUser, Depends(require_permissions(permission))]


@router.get("", response_model=ApiResponse[PageData[TicketOut]])
async def list_tickets(
    actor: _actor(PermissionCode.TICKET_READ),
    session: SessionDep,
    pagination: PaginationDep,
    status: TicketStatus | None = Query(default=None),
    fault_type: FaultType | None = Query(default=None),
    priority: TicketPriority | None = Query(default=None),
    keyword: str | None = Query(default=None, max_length=100),
    assignee_id: int | None = Query(default=None, gt=0),
    creator_id: int | None = Query(default=None, gt=0),
) -> ApiResponse:
    rows, total = await service.list_tickets(
        session,
        actor,
        page=pagination.page,
        page_size=pagination.page_size,
        status=status,
        fault_type=fault_type.value if fault_type else None,
        priority=priority,
        keyword=keyword,
        assignee_id=assignee_id,
        creator_id=creator_id,
    )
    return success(
        PageData[TicketOut](
            list=[TicketOut.model_validate(row) for row in rows],
            total=total,
            page=pagination.page,
            page_size=pagination.page_size,
        )
    )


@router.post("", response_model=ApiResponse[TicketOut])
async def create_ticket(
    payload: TicketCreate,
    actor: _actor(PermissionCode.TICKET_CREATE),
    session: SessionDep,
) -> ApiResponse:
    ticket = await service.create_ticket(session, actor, payload)
    return success(TicketOut.model_validate(ticket), message="工单创建成功")


@router.get("/{ticket_id}", response_model=ApiResponse[TicketDetailOut])
async def get_ticket(
    ticket_id: int,
    actor: _actor(PermissionCode.TICKET_READ),
    session: SessionDep,
) -> ApiResponse:
    ticket = await service.get_ticket_with_logs(session, ticket_id)
    if ticket is None:
        raise AppError(ErrorCode.RESOURCE_NOT_FOUND, "工单不存在")
    service.ensure_can_read_ticket(actor, ticket)
    return success(TicketDetailOut.model_validate(ticket))


@router.post("/{ticket_id}/analyze", response_model=ApiResponse[AnalysisStartData])
async def analyze_ticket(
    ticket_id: int,
    actor: _actor(PermissionCode.TICKET_ANALYZE),
    session: SessionDep,
) -> ApiResponse:
    task = await service.start_analysis(session, actor, ticket_id)
    return success(
        AnalysisStartData(task_id=task.task_id, status=task.status),
        message="分析任务已提交",
    )


@router.get("/{ticket_id}/analysis", response_model=ApiResponse[AnalysisTaskData])
async def get_ticket_analysis(
    ticket_id: int,
    actor: _actor(PermissionCode.TICKET_READ),
    session: SessionDep,
    task_id: str | None = Query(default=None, max_length=64),
) -> ApiResponse:
    task = await service.get_latest_analysis(session, actor, ticket_id, task_id)
    return success(AnalysisTaskData.model_validate(task))


@router.put("/{ticket_id}", response_model=ApiResponse[TicketOut])
async def update_ticket(
    ticket_id: int,
    payload: TicketUpdate,
    actor: _actor(PermissionCode.TICKET_UPDATE),
    session: SessionDep,
) -> ApiResponse:
    ticket = await service.update_ticket(session, actor, ticket_id, payload)
    return success(TicketOut.model_validate(ticket), message="工单更新成功")


@router.patch("/{ticket_id}/status", response_model=ApiResponse[TicketOut])
async def change_status(
    ticket_id: int,
    payload: TicketStatusUpdate,
    actor: _actor(PermissionCode.TICKET_TRANSITION),
    session: SessionDep,
) -> ApiResponse:
    ticket = await service.transition_ticket(
        session,
        actor,
        ticket_id,
        payload.status,
        payload.solution,
        lock=True,
    )
    return success(TicketOut.model_validate(ticket), message="工单状态已更新")


@router.patch("/{ticket_id}/close", response_model=ApiResponse[TicketOut])
async def close_ticket(
    ticket_id: int,
    actor: _actor(PermissionCode.TICKET_TRANSITION),
    session: SessionDep,
) -> ApiResponse:
    ticket = await service.transition_ticket(
        session,
        actor,
        ticket_id,
        TicketStatus.CLOSED,
        require_resolved_source=True,
        lock=True,
    )
    return success(TicketOut.model_validate(ticket), message="工单已关闭")


@router.patch("/{ticket_id}/delete", response_model=ApiResponse[TicketDeleteData])
async def delete_ticket(
    ticket_id: int,
    actor: _actor(PermissionCode.TICKET_DELETE),
    session: SessionDep,
) -> ApiResponse:
    ticket = await service.soft_delete_ticket(session, actor, ticket_id)
    return success(TicketDeleteData(id=ticket.id, deleted=True), message="工单已软删除")
