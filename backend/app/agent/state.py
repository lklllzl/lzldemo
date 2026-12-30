from __future__ import annotations

import operator
from typing import Annotated, Any, Literal, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


def merge_sources(left: list[dict[str, Any]] | None, right: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    for source in [*(left or []), *(right or [])]:
        kind = source.get("type", "knowledge")
        if kind == "knowledge":
            key = f"knowledge:{source.get('document_id')}:{source.get('chunk_id')}"
        else:
            key = f"{kind}:{source.get('ticket_no') or source.get('title')}"
        if key not in merged:
            merged[key] = source
    return list(merged.values())


def merge_warnings(left: list[dict[str, Any]] | None, right: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    merged: dict[int, dict[str, Any]] = {}
    for warning in [*(left or []), *(right or [])]:
        code = int(warning.get("code", 0))
        if code not in merged:
            merged[code] = warning
    return list(merged.values())


class AgentState(TypedDict, total=False):
    # 后端注入，不发送给模型
    conversation_id: int
    ticket_id: int | None
    user_id: int
    current_message_id: int

    messages: Annotated[list[AnyMessage], add_messages]
    plan_action: Literal["tools", "answer"]
    tool_rounds: int
    seen_calls: Annotated[list[str], operator.add]
    sources: Annotated[list[dict[str, Any]], merge_sources]
    warnings: Annotated[list[dict[str, Any]], merge_warnings]
    tool_calls_log: Annotated[list[dict[str, Any]], operator.add]
    tool_results_log: Annotated[list[dict[str, Any]], operator.add]
    final_answer: str
    finish_reason: str
    token_count: int | None

