from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from typing import Annotated, Any

from fastapi import Depends, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_context import AuthenticatedUser
from app.core.config import Settings
from app.core.errors import AppError, ErrorCode
from app.core.security import decode_access_token
from app.models.enums import PermissionCode
from app.models.rbac import RevokedToken
from app.services.auth_service import get_user_with_permissions, permission_codes, role_codes


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    factory = request.app.state.session_factory
    async with factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


SettingsDep = Annotated[Settings, Depends(get_app_settings)]
SessionDep = Annotated[AsyncSession, Depends(get_session)]


bearer_scheme = HTTPBearer(auto_error=False, description="JWT Bearer token")


async def get_current_actor(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> AuthenticatedUser:
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise AppError(ErrorCode.INVALID_CREDENTIALS, "未提供有效的登录凭据")
    settings: Settings = request.app.state.settings
    claims = decode_access_token(credentials.credentials, settings.jwt_secret.get_secret_value())
    factory = request.app.state.session_factory
    async with factory() as session:
        if await session.get(RevokedToken, claims.jti) is not None:
            raise AppError(ErrorCode.TOKEN_REVOKED)
        user = await get_user_with_permissions(session, claims.user_id)
        if user is None:
            raise AppError(ErrorCode.INVALID_CREDENTIALS, "登录凭据无效")
        if not user.status:
            raise AppError(ErrorCode.ACCOUNT_DISABLED)
        return AuthenticatedUser(
            id=user.id,
            username=user.username,
            roles=tuple(role_codes(user)),
            permissions=frozenset(permission_codes(user)),
            jti=claims.jti,
            token_expires_at=claims.expires_at,
        )


CurrentActor = Annotated[AuthenticatedUser, Depends(get_current_actor)]


def require_permissions(*required: PermissionCode) -> Callable:
    async def dependency(actor: CurrentActor) -> AuthenticatedUser:
        missing = [code.value for code in required if not actor.has(code)]
        if missing:
            raise AppError(
                ErrorCode.FORBIDDEN,
                "无权执行该操作",
                data={"missing_permissions": missing},
            )
        return actor

    return dependency


class PageParams:
    __slots__ = ("page", "page_size")

    def __init__(self, page: int, page_size: int) -> None:
        self.page = page
        self.page_size = page_size


async def get_pagination(
    page: Annotated[int, Query(ge=1, description="页码，从 1 开始")] = 1,
    page_size: Annotated[int, Query(ge=1, description="每页条数，超过 100 按 100 处理")] = 10,
) -> PageParams:
    return PageParams(page=page, page_size=min(page_size, 100))


PaginationDep = Annotated[PageParams, Depends(get_pagination)]


def get_embedding_provider(request: Request) -> Any:
    return request.app.state.embedding_provider


def get_vector_store(request: Request) -> Any:
    return request.app.state.vector_store


EmbeddingProviderDep = Annotated[Any, Depends(get_embedding_provider)]
VectorStoreDep = Annotated[Any, Depends(get_vector_store)]
