from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from app.core.auth_context import AuthenticatedUser
from app.models.chat import Message
from app.schemas.chat import ConversationCreate
from app.services import chat_service
from app.services.auth_service import (
    get_user_by_username,
    permission_codes,
    role_codes,
)


class NeverDisconnected:
    async def is_disconnected(self) -> bool:
        return False


@pytest.mark.asyncio
async def test_generator_close_persists_partial_assistant(app_factory):
    app = app_factory()
    async with app.router.lifespan_context(app):
        async with app.state.session_factory() as session:
            user = await get_user_by_username(session, "admin")
            assert user is not None
            actor = AuthenticatedUser(
                id=user.id,
                username=user.username,
                roles=tuple(role_codes(user)),
                permissions=frozenset(permission_codes(user)),
                jti="",
                token_expires_at=datetime.now(timezone.utc).replace(tzinfo=None),
            )
            conversation = await chat_service.create_conversation(
                session, actor, ConversationCreate()
            )
            conversation_id = conversation.id

        turn = await chat_service.prepare_turn(app, actor, conversation_id, "你好")
        generator = chat_service.stream_chat_turn(app, actor, turn, NeverDisconnected())
        received: list[str] = []
        got_token = False
        async for item in generator:
            received.append(item)
            if item.startswith("event: token"):
                got_token = True
                break
        assert got_token
        await generator.aclose()

        pending = list(getattr(app.state, "chat_background_tasks", set()) or ())
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)

        async with app.state.session_factory() as session:
            rows = list(
                (
                    await session.scalars(
                        select(Message)
                        .where(Message.conversation_id == conversation_id)
                        .order_by(Message.id.asc())
                    )
                ).all()
            )
            assert [row.role for row in rows] == ["user", "assistant"]
            assistant = rows[-1]
            assert assistant.status == "partial"
            assert assistant.content
            assert assistant.error_message == "客户端断开连接"
