from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any, AsyncIterator

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.graph import AgentRuntime, build_chat_graph
from app.agent.tools import ChatToolRuntime
from app.core.auth_context import AuthenticatedUser
from app.core.errors import AppError, ErrorCode
from app.db.base import utcnow
from app.models.chat import Conversation, Message
from app.models.enums import MessageRole, MessageStatus, PermissionCode
from app.models.ticket import Ticket
from app.schemas.chat import ConversationCreate
from app.services.ticket_service import can_read_ticket


logger = logging.getLogger("app.services.chat")
_HEARTBEAT_SECONDS = 15.0
_SSE_DISCONNECT = "客户端断开连接"


class ClientDisconnected(Exception):
    pass


@dataclass(slots=True)
class ChatTurn:
    conversation_id: int
    user_message_id: int
    ticket_id: int | None
    content: str
    started_mono: float


@dataclass(slots=True)
class TurnAccumulator:
    parts: list[str] = field(default_factory=list)
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    tool_results: list[dict[str, Any]] = field(default_factory=list)
    sources: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[dict[str, Any]] = field(default_factory=list)
    final_state: dict[str, Any] | None = None

    def add_warning(self, code: int, message: str) -> None:
        if all(int(item.get("code", 0)) != int(code) for item in self.warnings):
            self.warnings.append({"code": int(code), "message": message})


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


def _auto_title(content: str) -> str:
    return re.sub(r"\s+", " ", content).strip()[:50] or "新对话"


async def _conversation_for_read(
    session: AsyncSession, actor: AuthenticatedUser, conversation_id: int
) -> Conversation:
    conversation = await session.get(Conversation, conversation_id)
    if conversation is None:
        raise AppError(ErrorCode.RESOURCE_NOT_FOUND, "会话不存在")
    if conversation.user_id != actor.id and not actor.has(PermissionCode.CHAT_READ_ANY):
        raise AppError(ErrorCode.FORBIDDEN, "无权访问该会话")
    return conversation


async def create_conversation(
    session: AsyncSession, actor: AuthenticatedUser, payload: ConversationCreate
) -> Conversation:
    if payload.ticket_id is not None:
        ticket = await session.get(Ticket, payload.ticket_id)
        if ticket is None or ticket.is_deleted:
            raise AppError(ErrorCode.RESOURCE_NOT_FOUND, "关联工单不存在")
        if not can_read_ticket(actor, ticket):
            raise AppError(ErrorCode.FORBIDDEN, "无权关联该工单")
    conversation = Conversation(
        user_id=actor.id,
        title=payload.title,
        ticket_id=payload.ticket_id,
    )
    session.add(conversation)
    await session.commit()
    return conversation


async def list_conversations(
    session: AsyncSession,
    actor: AuthenticatedUser,
    *,
    page: int,
    page_size: int,
) -> tuple[list[Conversation], int]:
    conditions = []
    if not actor.has(PermissionCode.CHAT_READ_ANY):
        conditions.append(Conversation.user_id == actor.id)
    total = int(
        await session.scalar(
            select(func.count()).select_from(Conversation).where(*conditions)
        )
        or 0
    )
    rows = (
        await session.scalars(
            select(Conversation)
            .where(*conditions)
            .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    return list(rows), total


async def list_messages(
    session: AsyncSession,
    actor: AuthenticatedUser,
    conversation_id: int,
    *,
    page: int,
    page_size: int,
) -> tuple[list[Message], int]:
    await _conversation_for_read(session, actor, conversation_id)
    total = int(
        await session.scalar(
            select(func.count())
            .select_from(Message)
            .where(Message.conversation_id == conversation_id)
        )
        or 0
    )
    rows = (
        await session.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.id.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    return list(rows), total


async def delete_conversation(
    session: AsyncSession, actor: AuthenticatedUser, conversation_id: int
) -> None:
    conversation = await session.get(Conversation, conversation_id)
    if conversation is None:
        raise AppError(ErrorCode.RESOURCE_NOT_FOUND, "会话不存在")
    if conversation.user_id != actor.id:
        raise AppError(ErrorCode.FORBIDDEN, "只有会话所有者可以删除会话")
    await session.delete(conversation)
    await session.commit()


async def prepare_turn(
    app, actor: AuthenticatedUser, conversation_id: int, content: str
) -> ChatTurn:
    factory = app.state.session_factory
    async with factory() as session:
        conversation = await session.get(Conversation, conversation_id)
        if conversation is None:
            raise AppError(ErrorCode.RESOURCE_NOT_FOUND, "会话不存在")
        if conversation.user_id != actor.id:
            raise AppError(ErrorCode.FORBIDDEN, "只有会话所有者可以发送消息")
        now = utcnow()
        if not conversation.title:
            conversation.title = _auto_title(content)
        conversation.updated_at = now
        message = Message(
            conversation_id=conversation.id,
            role=MessageRole.USER.value,
            content=content,
            status=MessageStatus.COMPLETED.value,
        )
        session.add(message)
        await session.flush()
        await session.commit()
        return ChatTurn(
            conversation_id=conversation.id,
            user_message_id=message.id,
            ticket_id=conversation.ticket_id,
            content=content,
            started_mono=time.perf_counter(),
        )


async def persist_assistant(
    app,
    turn: ChatTurn,
    *,
    content: str,
    status: MessageStatus,
    error_code: int | None = None,
    error_message: str | None = None,
    tool_calls: list[dict[str, Any]] | None = None,
    tool_results: list[dict[str, Any]] | None = None,
    sources: list[dict[str, Any]] | None = None,
    token_count: int | None = None,
    latency_ms: int | None = None,
) -> Message:
    settings = app.state.settings
    factory = app.state.session_factory
    now = utcnow()
    message = Message(
        conversation_id=turn.conversation_id,
        role=MessageRole.ASSISTANT.value,
        content=content,
        status=status.value,
        error_code=int(error_code) if error_code is not None else None,
        error_message=(error_message or "")[:500] or None,
        tool_calls_json=tool_calls or None,
        tool_results_json=tool_results or None,
        sources_json=sources or None,
        token_count=token_count,
        model_name=settings.chat_model,
        latency_ms=latency_ms,
    )
    async with factory() as session:
        session.add(message)
        await session.execute(
            update(Conversation)
            .where(Conversation.id == turn.conversation_id)
            .values(updated_at=now)
        )
        await session.commit()
    return message


def _initial_state(actor: AuthenticatedUser, turn: ChatTurn) -> dict[str, Any]:
    return {
        "conversation_id": turn.conversation_id,
        "ticket_id": turn.ticket_id,
        "user_id": actor.id,
        "current_message_id": turn.user_message_id,
        "messages": [],
        "tool_rounds": 0,
        "seen_calls": [],
        "sources": [],
        "warnings": [],
        "tool_calls_log": [],
        "tool_results_log": [],
    }


def _build_graph(app, actor: AuthenticatedUser, turn: ChatTurn):
    settings = app.state.settings
    tool_runtime = ChatToolRuntime(
        actor=actor,
        settings=settings,
        session_factory=app.state.session_factory,
        embeddings=app.state.embedding_provider,
        vector_store=app.state.vector_store,
    )
    runtime = AgentRuntime(
        tools_runtime=tool_runtime,
        chat_model=app.state.chat_model,
        conversation_id=turn.conversation_id,
        ticket_id=turn.ticket_id,
    )
    return build_chat_graph(runtime)


def _accumulate_event(acc: TurnAccumulator, event: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    name = str(event.get("event") or "")
    data = event.get("data") if isinstance(event.get("data"), dict) else {}
    if name == "token":
        text = data.get("content")
        if isinstance(text, str):
            acc.parts.append(text)
    elif name == "tool_call":
        acc.tool_calls.append(data)
    elif name == "tool_result":
        acc.tool_results.append(data)
        if not data.get("ok"):
            acc.add_warning(
                int(data.get("error_code") or ErrorCode.TOOL_EXECUTION_FAILED),
                str(data.get("message") or "工具调用失败"),
            )
    elif name == "sources":
        sources = data.get("sources")
        if isinstance(sources, list):
            acc.sources = sources
    return name, data


def _result_fields(
    acc: TurnAccumulator, final_state: dict[str, Any] | None
) -> dict[str, Any]:
    state = final_state or {}
    content = state.get("final_answer")
    if not isinstance(content, str) or not content:
        content = "".join(acc.parts)
    tool_calls = state.get("tool_calls_log")
    if not isinstance(tool_calls, list) or not tool_calls:
        tool_calls = acc.tool_calls
    tool_results = state.get("tool_results_log")
    if not isinstance(tool_results, list) or not tool_results:
        tool_results = acc.tool_results
    sources = state.get("sources")
    if not isinstance(sources, list) or not sources:
        sources = acc.sources
    warnings = state.get("warnings")
    if not isinstance(warnings, list):
        warnings = acc.warnings
    return {
        "content": content,
        "tool_calls": tool_calls,
        "tool_results": tool_results,
        "sources": sources,
        "warnings": warnings,
        "token_count": state.get("token_count"),
        "finish_reason": state.get("finish_reason") or "stop",
    }


def _chat_error(exc: Exception) -> AppError:
    if isinstance(exc, AppError):
        return exc
    return AppError(
        ErrorCode.INTERNAL_ERROR,
        log_detail=f"{type(exc).__name__}: {exc}",
    )


def _latency_ms(turn: ChatTurn) -> int:
    return max(0, int(round((time.perf_counter() - turn.started_mono) * 1000)))


async def _persist_failure(
    app,
    turn: ChatTurn,
    acc: TurnAccumulator,
    final_state: dict[str, Any] | None,
    code: int,
    message: str,
) -> Message | None:
    fields = _result_fields(acc, final_state)
    status = MessageStatus.PARTIAL if fields["content"] else MessageStatus.FAILED
    try:
        return await persist_assistant(
            app,
            turn,
            content=fields["content"],
            status=status,
            error_code=code,
            error_message=message,
            tool_calls=fields["tool_calls"],
            tool_results=fields["tool_results"],
            sources=fields["sources"],
            token_count=fields["token_count"],
            latency_ms=_latency_ms(turn),
        )
    except Exception:
        logger.exception("persist failed assistant message failed conversation_id=%s", turn.conversation_id)
        return None


async def execute_chat_turn(app, actor: AuthenticatedUser, turn: ChatTurn) -> Message:
    """非流式对话：REST 包装返回 assistant 消息。"""

    graph = _build_graph(app, actor, turn)
    acc = TurnAccumulator()
    final_state = None
    try:
        async for mode, chunk in graph.astream(
            _initial_state(actor, turn), stream_mode=["custom", "values"]
        ):
            if mode == "custom":
                _accumulate_event(acc, chunk)
            elif mode == "values":
                final_state = chunk
        fields = _result_fields(acc, final_state)
        return await persist_assistant(
            app,
            turn,
            content=fields["content"],
            status=MessageStatus.COMPLETED,
            tool_calls=fields["tool_calls"],
            tool_results=fields["tool_results"],
            sources=fields["sources"],
            token_count=fields["token_count"],
            latency_ms=_latency_ms(turn),
        )
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        error = _chat_error(exc)
        if not isinstance(exc, AppError):
            logger.exception("non-stream chat failed conversation_id=%s", turn.conversation_id)
        await _persist_failure(
            app, turn, acc, final_state, int(error.code), error.message
        )
        raise error from exc


def _spawn_background(app, coro) -> None:
    task = asyncio.create_task(coro)
    tasks = getattr(app.state, "chat_background_tasks", None)
    if tasks is None:
        tasks = set()
        app.state.chat_background_tasks = tasks
    tasks.add(task)
    task.add_done_callback(tasks.discard)


def _snapshot_for_abort(app, actor, turn, acc, final_state) -> None:
    async def _persist() -> None:
        fields = _result_fields(acc, final_state)
        if fields["content"]:
            status = MessageStatus.PARTIAL
            code = None
        else:
            status = MessageStatus.FAILED
            code = int(ErrorCode.INTERNAL_ERROR)
        await persist_assistant(
            app,
            turn,
            content=fields["content"],
            status=status,
            error_code=code,
            error_message=_SSE_DISCONNECT,
            tool_calls=fields["tool_calls"],
            tool_results=fields["tool_results"],
            sources=fields["sources"],
            token_count=fields["token_count"],
            latency_ms=_latency_ms(turn),
        )

    async def _safe_persist() -> None:
        try:
            await _persist()
        except Exception:
            logger.exception("persist interrupted assistant message failed conversation_id=%s", turn.conversation_id)

    _spawn_background(app, _safe_persist())


async def stream_chat_turn(
    app, actor: AuthenticatedUser, turn: ChatTurn, request
) -> AsyncIterator[str]:
    """SSE 生成器；不包 ApiResponse。客户端断开时保存 partial。"""

    graph = _build_graph(app, actor, turn)
    iterator = graph.astream(
        _initial_state(actor, turn), stream_mode=["custom", "values"]
    ).__aiter__()
    acc = TurnAccumulator()
    persisted = False
    pending: asyncio.Task | None = None
    try:
        pending = asyncio.create_task(anext(iterator))
        while True:
            done, _ = await asyncio.wait({pending}, timeout=_HEARTBEAT_SECONDS)
            if not done:
                if await request.is_disconnected():
                    raise ClientDisconnected
                yield ": ping\n\n"
                continue
            try:
                mode, chunk = pending.result()
            except StopAsyncIteration:
                pending = None
                break
            pending = asyncio.create_task(anext(iterator))
            if mode == "custom":
                event_name, data = _accumulate_event(acc, chunk)
                if event_name:
                    yield _sse(event_name, data)
                    if await request.is_disconnected():
                        raise ClientDisconnected
            elif mode == "values":
                acc.final_state = chunk

        fields = _result_fields(acc, acc.final_state)
        message = await persist_assistant(
            app,
            turn,
            content=fields["content"],
            status=MessageStatus.COMPLETED,
            tool_calls=fields["tool_calls"],
            tool_results=fields["tool_results"],
            sources=fields["sources"],
            token_count=fields["token_count"],
            latency_ms=_latency_ms(turn),
        )
        persisted = True
        yield _sse(
            "done",
            {
                "message_id": message.id,
                "status": MessageStatus.COMPLETED.value,
                "finish_reason": fields["finish_reason"],
                "warnings": fields["warnings"],
            },
        )
    except ClientDisconnected:
        if not persisted:
            _snapshot_for_abort(app, actor, turn, acc, acc.final_state)
        return
    except asyncio.CancelledError:
        if not persisted:
            _snapshot_for_abort(app, actor, turn, acc, acc.final_state)
        raise
    except GeneratorExit:
        if not persisted:
            _snapshot_for_abort(app, actor, turn, acc, acc.final_state)
        raise
    except Exception as exc:
        if persisted:
            logger.exception("stream chat failed after assistant persistence conversation_id=%s", turn.conversation_id)
            return
        error = _chat_error(exc)
        if not isinstance(exc, AppError):
            logger.exception("stream chat failed conversation_id=%s", turn.conversation_id)
        message = await _persist_failure(
            app, turn, acc, acc.final_state, int(error.code), error.message
        )
        persisted = True
        fields = _result_fields(acc, acc.final_state)
        status = MessageStatus.PARTIAL.value if fields["content"] else MessageStatus.FAILED.value
        yield _sse("error", {"code": int(error.code), "message": error.message})
        yield _sse(
            "done",
            {
                "message_id": message.id if message is not None else None,
                "status": status,
                "finish_reason": "error",
                "warnings": fields["warnings"],
            },
        )
    finally:
        if pending is not None and not pending.done():
            pending.cancel()
        if pending is not None:
            try:
                await pending
            except BaseException:
                pass
        try:
            await iterator.aclose()
        except Exception:
            logger.debug("closing chat graph stream failed", exc_info=True)
