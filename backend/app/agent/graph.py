from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from dataclasses import dataclass
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from pydantic import ValidationError as PydanticValidationError
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agent.prompts import finalizer_system_prompt, planner_system_prompt
from app.agent.state import AgentState
from app.agent.tools import ChatToolRuntime, build_chat_tools
from app.ai.llm import ai_message_text, map_model_exception
from app.core.config import Settings
from app.core.errors import AppError, ErrorCode
from app.models.chat import Message
from app.models.enums import MessageRole, MessageStatus


logger = logging.getLogger("app.agent.graph")


@dataclass(slots=True)
class AgentRuntime:
    tools_runtime: ChatToolRuntime
    chat_model: Any
    conversation_id: int
    ticket_id: int | None

    @property
    def settings(self) -> Settings:
        return self.tools_runtime.settings


def _normalise_tool_calls(response: AIMessage) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for raw in getattr(response, "tool_calls", None) or []:
        if not isinstance(raw, dict) or not isinstance(raw.get("name"), str) or not raw["name"]:
            continue
        args = raw.get("args", {})
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except json.JSONDecodeError:
                args = {}
        if not isinstance(args, dict):
            args = {}
        result.append(
            {
                "name": raw["name"],
                "args": args,
                "id": raw.get("id") or f"call_{uuid.uuid4().hex}",
                "type": "tool_call",
            }
        )
    return result


def _usage_total(chunk: Any) -> int | None:
    usage = getattr(chunk, "usage_metadata", None)
    if isinstance(usage, dict):
        value = usage.get("total_tokens")
        if isinstance(value, int):
            return value
    response_metadata = getattr(chunk, "response_metadata", None)
    if isinstance(response_metadata, dict):
        token_usage = response_metadata.get("token_usage")
        if isinstance(token_usage, dict) and isinstance(token_usage.get("total_tokens"), int):
            return token_usage["total_tokens"]
    return None


def _extract_sources(name: str, parsed: dict[str, Any]) -> list[dict[str, Any]]:
    sources: list[dict[str, Any]] = []
    results = parsed.get("results")
    if not isinstance(results, list):
        return sources
    if name == "search_knowledge":
        for item in results:
            if not isinstance(item, dict):
                continue
            metadata = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
            source = {
                "type": "knowledge",
                "document_id": item.get("document_id"),
                "chunk_id": item.get("chunk_id"),
                "title": item.get("title"),
                "category": item.get("category"),
                "source": item.get("source"),
                "score": item.get("score"),
            }
            if metadata.get("page") is not None:
                source["page"] = metadata["page"]
            sources.append(source)
    elif name == "search_history_tickets":
        for item in results:
            if not isinstance(item, dict):
                continue
            sources.append(
                {
                    "type": "history_ticket",
                    "ticket_no": item.get("ticket_no"),
                    "title": item.get("title"),
                    "fault_type": item.get("fault_type"),
                    "score": item.get("score"),
                }
            )
    return sources


def build_chat_graph(runtime: AgentRuntime):
    tools_list, tools_by_name = build_chat_tools(runtime.tools_runtime)
    settings = runtime.settings

    async def load_history(state: AgentState) -> dict[str, Any]:
        async with runtime.tools_runtime.session_factory() as session:
            stmt = (
                select(Message)
                .where(
                    Message.conversation_id == runtime.conversation_id,
                    Message.id <= state["current_message_id"],
                    or_(
                        Message.role == MessageRole.USER.value,
                        and_(
                            Message.role == MessageRole.ASSISTANT.value,
                            Message.status == MessageStatus.COMPLETED.value,
                        ),
                    ),
                )
                .order_by(Message.id.desc())
                .limit(settings.history_limit)
            )
            rows = list((await session.scalars(stmt)).all())
        rows.reverse()
        messages: list[Any] = []
        for row in rows:
            if row.role == MessageRole.USER.value:
                messages.append(HumanMessage(content=row.content))
            elif row.role == MessageRole.ASSISTANT.value and row.content:
                messages.append(AIMessage(content=row.content))
        return {"messages": messages}

    async def plan(state: AgentState) -> dict[str, Any]:
        planner = runtime.chat_model.bind_tools(tools_list)
        try:
            response = await planner.ainvoke(
                [
                    SystemMessage(content=planner_system_prompt(runtime.ticket_id)),
                    *state.get("messages", []),
                ]
            )
        except Exception as exc:
            raise map_model_exception(exc) from exc
        tool_calls = _normalise_tool_calls(response)
        if not tool_calls:
            return {"plan_action": "answer"}
        return {
            "messages": [AIMessage(content="", tool_calls=tool_calls)],
            "plan_action": "tools",
        }

    async def execute_tools(state: AgentState) -> dict[str, Any]:
        writer = get_stream_writer()
        ai_message = next(
            (
                message
                for message in reversed(state.get("messages", []))
                if isinstance(message, AIMessage) and message.tool_calls
            ),
            None,
        )
        if ai_message is None:
            return {"plan_action": "answer"}
        round_no = int(state.get("tool_rounds", 0)) + 1
        seen = set(state.get("seen_calls", []))
        added_keys: list[str] = []
        tool_messages: list[ToolMessage] = []
        all_sources: list[dict[str, Any]] = []
        warnings: list[dict[str, Any]] = []
        call_logs: list[dict[str, Any]] = []
        result_logs: list[dict[str, Any]] = []
        limit_chars = settings.tool_result_max_chars

        for call in ai_message.tool_calls:
            call_id = call.get("id") or f"call_{uuid.uuid4().hex}"
            name = str(call.get("name") or "")
            args = call.get("args") if isinstance(call.get("args"), dict) else {}
            canonical = json.dumps(args, sort_keys=True, ensure_ascii=False, default=str)
            dedupe_key = f"{name}:{canonical}"
            call_event = {"id": call_id, "name": name, "args": args, "round": round_no}
            call_logs.append(call_event)
            writer({"event": "tool_call", "data": call_event})
            started = time.perf_counter()
            ok = False
            content = ""
            parsed: dict[str, Any] = {}
            count = 0
            error_code: int | None = None
            error_message: str | None = None
            truncated = False

            if name not in tools_by_name:
                error_code = int(ErrorCode.TOOL_EXECUTION_FAILED)
                error_message = "模型请求了不允许的工具"
            elif dedupe_key in seen:
                error_code = int(ErrorCode.TOOL_EXECUTION_FAILED)
                error_message = "相同工具与参数的重复调用已拦截"
            else:
                seen.add(dedupe_key)
                added_keys.append(dedupe_key)
                try:
                    raw_result = await asyncio.wait_for(
                        tools_by_name[name].ainvoke(args),
                        timeout=settings.tool_timeout_seconds,
                    )
                    content = raw_result if isinstance(raw_result, str) else json.dumps(
                        raw_result, ensure_ascii=False, default=str
                    )
                    try:
                        maybe = json.loads(content)
                        if isinstance(maybe, dict):
                            parsed = maybe
                    except json.JSONDecodeError:
                        parsed = {}
                    ok = True
                    results = parsed.get("results")
                    if isinstance(results, list):
                        count = len(results)
                    elif name == "query_ticket" and parsed.get("ok"):
                        count = 1
                    all_sources.extend(_extract_sources(name, parsed))
                except PydanticValidationError:
                    error_code = int(ErrorCode.TOOL_EXECUTION_FAILED)
                    error_message = "工具参数不合法"
                except asyncio.TimeoutError:
                    error_code = int(ErrorCode.TOOL_EXECUTION_FAILED)
                    error_message = "工具调用超时"
                except AppError as exc:
                    error_code = int(exc.code)
                    error_message = exc.message
                except Exception as exc:
                    logger.warning(
                        "tool execution failed name=%s error=%s", name, type(exc).__name__
                    )
                    error_code = int(ErrorCode.TOOL_EXECUTION_FAILED)
                    error_message = "工具执行失败"
            elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
            if ok:
                preview = content[:400]
                if len(content) > limit_chars:
                    content = content[:limit_chars] + "\n...[工具结果已截断]"
                    truncated = True
                event_data = {
                    "id": call_id,
                    "name": name,
                    "ok": True,
                    "count": count,
                    "elapsed_ms": elapsed_ms,
                    "error_code": None,
                    "truncated": truncated,
                    "preview": preview,
                }
                tool_message = ToolMessage(
                    content=content,
                    tool_call_id=call_id,
                    name=name,
                    status="success",
                )
            else:
                code = error_code or int(ErrorCode.TOOL_EXECUTION_FAILED)
                message = error_message or "工具执行失败"
                payload = {
                    "ok": False,
                    "error_code": code,
                    "message": message,
                    "retryable": code in {5003, 5004, 5005, 5006, 5007},
                }
                serialized = json.dumps(payload, ensure_ascii=False)
                event_data = {
                    "id": call_id,
                    "name": name,
                    "ok": False,
                    "count": 0,
                    "elapsed_ms": elapsed_ms,
                    "error_code": code,
                    "truncated": False,
                    "preview": message[:400],
                }
                warnings.append({"code": code, "message": message})
                tool_message = ToolMessage(
                    content=serialized,
                    tool_call_id=call_id,
                    name=name,
                    status="error",
                )
            writer({"event": "tool_result", "data": event_data})
            result_logs.append(event_data)
            tool_messages.append(tool_message)

        return {
            "messages": tool_messages,
            "tool_rounds": round_no,
            "seen_calls": added_keys,
            "sources": all_sources,
            "warnings": warnings,
            "tool_calls_log": call_logs,
            "tool_results_log": result_logs,
            "plan_action": "tools",
        }

    async def finalize_answer(state: AgentState) -> dict[str, Any]:
        writer = get_stream_writer()
        sources = state.get("sources", [])
        warnings = state.get("warnings", [])
        forced_final = int(state.get("tool_rounds", 0)) >= settings.max_tool_rounds
        writer({"event": "sources", "data": {"sources": sources}})
        messages = [
            SystemMessage(
                content=finalizer_system_prompt(
                    runtime.ticket_id,
                    sources,
                    warnings,
                    forced_final=forced_final,
                )
            ),
            *state.get("messages", []),
        ]
        parts: list[str] = []
        token_count: int | None = None
        try:
            async for chunk in runtime.chat_model.astream(messages):
                text = ai_message_text(getattr(chunk, "content", ""))
                usage = _usage_total(chunk)
                if usage is not None:
                    token_count = usage
                if text:
                    parts.append(text)
                    writer({"event": "token", "data": {"content": text}})
        except Exception as exc:
            raise map_model_exception(exc) from exc
        final_answer = "".join(parts)
        if not final_answer:
            raise AppError(
                ErrorCode.MODEL_CALL_FAILED,
                "模型未返回有效回答",
                log_detail="empty final answer",
            )
        return {
            "final_answer": final_answer,
            "finish_reason": "tool_limit" if forced_final else "stop",
            "token_count": token_count,
        }

    def route_after_plan(state: AgentState) -> str:
        return "execute_tools" if state.get("plan_action") == "tools" else "finalize_answer"

    def route_after_tools(state: AgentState) -> str:
        if state.get("plan_action") == "answer":
            return "finalize_answer"
        if int(state.get("tool_rounds", 0)) >= settings.max_tool_rounds:
            return "finalize_answer"
        return "plan"

    graph = StateGraph(AgentState)
    graph.add_node("load_history", load_history)
    graph.add_node("plan", plan)
    graph.add_node("execute_tools", execute_tools)
    graph.add_node("finalize_answer", finalize_answer)
    graph.add_edge(START, "load_history")
    graph.add_edge("load_history", "plan")
    graph.add_conditional_edges(
        "plan",
        route_after_plan,
        {"execute_tools": "execute_tools", "finalize_answer": "finalize_answer"},
    )
    graph.add_conditional_edges(
        "execute_tools",
        route_after_tools,
        {"plan": "plan", "finalize_answer": "finalize_answer"},
    )
    graph.add_edge("finalize_answer", END)
    return graph.compile()
