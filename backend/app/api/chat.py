from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from app.api.deps import PaginationDep, SessionDep, require_permissions
from app.core.auth_context import AuthenticatedUser
from app.core.response import ApiResponse, success
from app.models.enums import PermissionCode
from app.schemas.chat import (
    ChatMessageCreate,
    ConversationCreate,
    ConversationDeleteData,
    ConversationOut,
    MessageOut,
)
from app.schemas.common import PageData
from app.services import chat_service as service


router = APIRouter(prefix="/chat", tags=["chat"])


def _actor(permission: PermissionCode):
    return Annotated[AuthenticatedUser, Depends(require_permissions(permission))]


@router.post("/sessions", response_model=ApiResponse[ConversationOut])
async def create_session(
    payload: ConversationCreate,
    actor: _actor(PermissionCode.CHAT_USE),
    session: SessionDep,
) -> ApiResponse:
    conversation = await service.create_conversation(session, actor, payload)
    return success(ConversationOut.model_validate(conversation), message="会话创建成功")


@router.get("/sessions", response_model=ApiResponse[PageData[ConversationOut]])
async def list_sessions(
    actor: _actor(PermissionCode.CHAT_USE),
    session: SessionDep,
    pagination: PaginationDep,
) -> ApiResponse:
    rows, total = await service.list_conversations(
        session, actor, page=pagination.page, page_size=pagination.page_size
    )
    return success(
        PageData[ConversationOut](
            list=[ConversationOut.model_validate(row) for row in rows],
            total=total,
            page=pagination.page,
            page_size=pagination.page_size,
        )
    )


@router.get(
    "/sessions/{conversation_id}/messages",
    response_model=ApiResponse[PageData[MessageOut]],
)
async def list_session_messages(
    conversation_id: int,
    actor: _actor(PermissionCode.CHAT_USE),
    session: SessionDep,
    pagination: PaginationDep,
) -> ApiResponse:
    rows, total = await service.list_messages(
        session,
        actor,
        conversation_id,
        page=pagination.page,
        page_size=pagination.page_size,
    )
    return success(
        PageData[MessageOut](
            list=[MessageOut.model_validate(row) for row in rows],
            total=total,
            page=pagination.page,
            page_size=pagination.page_size,
        )
    )


@router.post(
    "/sessions/{conversation_id}/messages",
    response_model=ApiResponse[MessageOut],
)
async def send_message(
    conversation_id: int,
    payload: ChatMessageCreate,
    request: Request,
    actor: _actor(PermissionCode.CHAT_USE),
) -> ApiResponse:
    turn = await service.prepare_turn(
        request.app, actor, conversation_id, payload.content
    )
    message = await service.execute_chat_turn(request.app, actor, turn)
    return success(MessageOut.model_validate(message))


@router.post("/sessions/{conversation_id}/stream")
async def stream_message(
    conversation_id: int,
    payload: ChatMessageCreate,
    request: Request,
    actor: _actor(PermissionCode.CHAT_USE),
) -> StreamingResponse:
    # 鉴权、会话归属和 user 消息在开始 SSE 之前完成；失败仍返回普通 JSON。
    turn = await service.prepare_turn(
        request.app, actor, conversation_id, payload.content
    )
    generator = service.stream_chat_turn(request.app, actor, turn, request)
    return StreamingResponse(
        generator,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.delete(
    "/sessions/{conversation_id}",
    response_model=ApiResponse[ConversationDeleteData],
)
async def delete_session(
    conversation_id: int,
    actor: _actor(PermissionCode.CHAT_USE),
    session: SessionDep,
) -> ApiResponse:
    await service.delete_conversation(session, actor, conversation_id)
    return success(
        ConversationDeleteData(id=conversation_id), message="会话已删除"
    )

