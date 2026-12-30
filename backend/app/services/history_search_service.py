from __future__ import annotations

import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_context import AuthenticatedUser
from app.models.enums import PermissionCode, TicketStatus
from app.models.ticket import Ticket


_TOKEN_RE = re.compile(r"[a-zA-Z0-9_]+|[\u4e00-\u9fff]+")


def tokenize(text: str) -> set[str]:
    tokens: set[str] = set()
    for part in _TOKEN_RE.findall((text or "").lower()):
        if "\u4e00" <= part[0] <= "\u9fff":
            if len(part) == 1:
                tokens.add(part)
            else:
                tokens.update(part[i : i + 2] for i in range(len(part) - 1))
        else:
            tokens.add(part)
    return tokens


async def search_history_tickets(
    session: AsyncSession,
    actor: AuthenticatedUser,
    keyword: str,
    *,
    fault_type: str | None = None,
    exclude_ticket_id: int | None = None,
    candidate_limit: int = 20,
    top_n: int = 3,
) -> list[dict[str, Any]]:
    """SQL 候选 + 关键词交集打分的历史工单复用，不进入 Milvus。"""

    query_tokens = tokenize(keyword)
    if not query_tokens:
        return []
    conditions = [
        Ticket.status == TicketStatus.RESOLVED.value,
        Ticket.is_deleted.is_(False),
        Ticket.solution.is_not(None),
    ]
    if fault_type:
        conditions.append(Ticket.fault_type == fault_type)
    if not actor.has(PermissionCode.TICKET_READ_ANY):
        conditions.append(Ticket.creator_id == actor.id)
    if exclude_ticket_id is not None:
        conditions.append(Ticket.id != exclude_ticket_id)
    candidates = (
        await session.scalars(
            select(Ticket)
            .where(*conditions)
            .order_by(Ticket.updated_at.desc(), Ticket.id.desc())
            .limit(candidate_limit)
        )
    ).all()
    scored: list[tuple[int, Ticket]] = []
    for ticket in candidates:
        haystack = f"{ticket.title}\n{ticket.description}\n{ticket.solution or ''}"
        score = len(query_tokens & tokenize(haystack))
        if score > 0:
            scored.append((score, ticket))
    scored.sort(key=lambda item: (item[0], item[1].updated_at, item[1].id), reverse=True)
    result: list[dict[str, Any]] = []
    for score, ticket in scored[:top_n]:
        result.append(
            {
                "ticket_no": ticket.ticket_no,
                "title": ticket.title,
                "fault_type": ticket.fault_type,
                "priority": ticket.priority,
                "description": ticket.description[:1000],
                "solution": (ticket.solution or "")[:4000],
                "resolved_at": ticket.resolved_at.isoformat() if ticket.resolved_at else None,
                "score": score,
            }
        )
    return result

