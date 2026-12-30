from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from app.api.deps import (
    CurrentActor,
    SessionDep,
    SettingsDep,
    require_permissions,
)
from app.core.errors import AppError, ErrorCode
from app.core.response import ApiResponse, success
from app.core.security import create_access_token
from app.models.enums import PermissionCode
from app.models.rbac import RevokedToken
from app.schemas.auth import LoginRequest, LogoutData, RegisterRequest, TokenData, UserMe
from app.services.auth_service import (
    authenticate,
    create_user,
    get_user_with_permissions,
    permission_codes,
    role_codes,
)


router = APIRouter(prefix="/auth", tags=["auth"])


def _to_me(user) -> UserMe:
    return UserMe(
        id=user.id,
        username=user.username,
        status=bool(user.status),
        roles=role_codes(user),
        permissions=permission_codes(user),
    )


@router.post("/login", response_model=ApiResponse[TokenData])
async def login(payload: LoginRequest, session: SessionDep, settings: SettingsDep) -> ApiResponse:
    user = await authenticate(session, payload.username, payload.password)
    token, claims = create_access_token(
        user.id,
        settings.jwt_secret.get_secret_value(),
        settings.jwt_expire_minutes,
    )
    expires_in = max(0, int((claims.expires_at - datetime.now(timezone.utc).replace(tzinfo=None)).total_seconds()))
    return success(TokenData(access_token=token, expires_in=expires_in))


@router.get("/me", response_model=ApiResponse[UserMe])
async def me(actor: CurrentActor, session: SessionDep) -> ApiResponse:
    user = await get_user_with_permissions(session, actor.id)
    if user is None:
        raise AppError(ErrorCode.INVALID_CREDENTIALS)
    return success(_to_me(user))


@router.post(
    "/register",
    response_model=ApiResponse[UserMe],
    dependencies=[Depends(require_permissions(PermissionCode.USER_MANAGE))],
)
async def register(payload: RegisterRequest, session: SessionDep) -> ApiResponse:
    user = await create_user(session, payload.username, payload.password, payload.role)
    return success(_to_me(user), message="用户创建成功")


@router.post("/logout", response_model=ApiResponse[LogoutData])
async def logout(actor: CurrentActor, session: SessionDep) -> ApiResponse:
    session.add(
        RevokedToken(
            jti=actor.jti,
            user_id=actor.id,
            expires_at=actor.token_expires_at,
        )
    )
    try:
        await session.commit()
    except IntegrityError:
        # 并发/logout 重试：已撤销视为成功
        await session.rollback()
    # 顺带清理本用户已过期的撤销记录
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    await session.execute(delete(RevokedToken).where(RevokedToken.expires_at < now))
    await session.commit()
    return success(LogoutData(logged_out=True))
