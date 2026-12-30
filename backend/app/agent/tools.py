from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.auth_context import AuthenticatedUser
from app.core.config import Settings
from app.core.errors import AppError, ErrorCode
from app.models.enums import FaultType, PermissionCode
from app.rag.embeddings import EmbeddingProvider
from app.rag.milvus import MilvusStore
from app.rag.retriever import retrieve
from app.services.history_search_service import search_history_tickets
from app.services.ticket_service import can_read_ticket, get_ticket


class SearchKnowledgeArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=500, description="要在 IT 运维知识库中检索的问题或现象")
    category: FaultType | None = Field(
        default=None, description="可选故障类型过滤，必须使用系统允许的枚举值"
    )


class QueryTicketArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticket_id: int = Field(gt=0, description="要查询的工单数字 ID，不是工单编号")


class SearchHistoryArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    keyword: str = Field(min_length=1, max_length=200, description="故障现象、错误信息或排查关键词")
    fault_type: FaultType | None = Field(default=None, description="可选故障类型过滤")


@dataclass(slots=True)
class ChatToolRuntime:
    actor: AuthenticatedUser
    settings: Settings
    session_factory: async_sessionmaker[AsyncSession]
    embeddings: EmbeddingProvider
    vector_store: MilvusStore

    @staticmethod
    def _json(data: Any) -> str:
        return json.dumps(data, ensure_ascii=False, default=str)

    async def search_knowledge(self, query: str, category: FaultType | None) -> str:
        if not self.actor.has(PermissionCode.KNOWLEDGE_READ):
            raise AppError(ErrorCode.FORBIDDEN, "当前用户没有知识库检索权限")
        chunks = await retrieve(
            self.session_factory,
            query=query,
            settings=self.settings,
            embeddings=self.embeddings,
            vector_store=self.vector_store,
            top_k=self.settings.rag_top_k,
            category=category.value if category else None,
        )
        return self._json(
            {
                "ok": True,
                "results": [chunk.to_tool_result() for chunk in chunks],
            }
        )

    async def query_ticket(self, ticket_id: int) -> str:
        if not self.actor.has(PermissionCode.TICKET_READ):
            raise AppError(ErrorCode.FORBIDDEN, "当前用户没有工单查看权限")
        async with self.session_factory() as session:
            ticket = await get_ticket(session, ticket_id)
            if ticket is None:
                raise AppError(ErrorCode.RESOURCE_NOT_FOUND, "工单不存在")
            if not can_read_ticket(self.actor, ticket):
                raise AppError(ErrorCode.FORBIDDEN, "无权访问该工单")
            data = {
                "id": ticket.id,
                "ticket_no": ticket.ticket_no,
                "title": ticket.title,
                "description": ticket.description[:5000],
                "fault_type": ticket.fault_type,
                "priority": ticket.priority,
                "status": ticket.status,
                "assignee_id": ticket.assignee_id,
                "solution": (ticket.solution or "")[:5000] or None,
                "ai_analysis": ticket.ai_analysis,
                "resolved_at": ticket.resolved_at,
                "created_at": ticket.created_at,
                "updated_at": ticket.updated_at,
            }
        return self._json({"ok": True, "ticket": data})

    async def search_history_tickets(self, keyword: str, fault_type: FaultType | None) -> str:
        if not self.actor.has(PermissionCode.TICKET_READ):
            raise AppError(ErrorCode.FORBIDDEN, "当前用户没有工单查看权限")
        async with self.session_factory() as session:
            results = await search_history_tickets(
                session,
                self.actor,
                keyword,
                fault_type=fault_type.value if fault_type else None,
                candidate_limit=20,
                top_n=3,
            )
        return self._json({"ok": True, "results": results})


def build_chat_tools(runtime: ChatToolRuntime) -> tuple[list[BaseTool], dict[str, BaseTool]]:
    async def _search_knowledge(query: str, category: FaultType | None = None) -> str:
        return await runtime.search_knowledge(query, category)

    async def _query_ticket(ticket_id: int) -> str:
        return await runtime.query_ticket(ticket_id)

    async def _search_history_tickets(keyword: str, fault_type: FaultType | None = None) -> str:
        return await runtime.search_history_tickets(keyword, fault_type)

    search_knowledge_tool = StructuredTool.from_function(
        coroutine=_search_knowledge,
        name="search_knowledge",
        description=(
            "检索 IT 运维知识库，返回与问题相关的知识片段、标题、来源和相似度。"
            "当需要排查步骤、故障原因、操作手册或配置说明时使用。"
        ),
        args_schema=SearchKnowledgeArgs,
    )
    query_ticket_tool = StructuredTool.from_function(
        coroutine=_query_ticket,
        name="query_ticket",
        description=(
            "按工单数字 ID 查询当前登录用户有权查看的工单详情。"
            "服务端会按当前用户鉴权，不能查询无权访问的工单。"
        ),
        args_schema=QueryTicketArgs,
    )
    search_history_tool = StructuredTool.from_function(
        coroutine=_search_history_tickets,
        name="search_history_tickets",
        description=(
            "检索当前用户可见的、已解决的历史工单及其处理方案。"
            "适合在知识库无结果或需要参考类似故障处理经验时使用。"
        ),
        args_schema=SearchHistoryArgs,
    )
    tools = [search_knowledge_tool, query_ticket_tool, search_history_tool]
    return tools, {tool.name: tool for tool in tools}
