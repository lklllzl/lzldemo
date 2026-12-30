from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.errors import AppError, ErrorCode
from app.core.security import hash_password_async, verify_password_async
from app.models.rbac import Permission, Role, User, UserRole


_DUMMY_BCRYPT_HASH = "$2b$12$hGjUonKksA92vqMcG3RXvuX68nkG.MD2ZPze3M/rco534U0//Fq7S"


async def get_user_with_permissions(session: AsyncSession, user_id: int) -> User | None:
    stmt = (
        select(User)
        .where(User.id == user_id)
        .options(selectinload(User.roles).selectinload(Role.permissions))
    )
    return await session.scalar(stmt)


async def get_user_by_username(session: AsyncSession, username: str) -> User | None:
    stmt = (
        select(User)
        .where(User.username == username)
        .options(selectinload(User.roles).selectinload(Role.permissions))
    )
    return await session.scalar(stmt)


def permission_codes(user: User) -> list[str]:
    codes: set[str] = set()
    for role in user.roles:
        for permission in role.permissions:
            codes.add(permission.code)
    return sorted(codes)


def role_codes(user: User) -> list[str]:
    return sorted(role.code for role in user.roles)


async def authenticate(session: AsyncSession, username: str, password: str) -> User:
    user = await get_user_by_username(session, username)
    if user is None:
        # 仍做一次 bcrypt 校验，降低通过响应时间枚举用户名的可能
        await verify_password_async(password, _DUMMY_BCRYPT_HASH)
        raise AppError(ErrorCode.INVALID_CREDENTIALS)
    ok = await verify_password_async(password, user.password_hash)
    if not ok:
        raise AppError(ErrorCode.INVALID_CREDENTIALS)
    if not user.status:
        raise AppError(ErrorCode.ACCOUNT_DISABLED)
    return user


async def create_user(session: AsyncSession, username: str, password: str, role_code: str) -> User:
    existing = await session.scalar(select(User.id).where(User.username == username))
    if existing is not None:
        raise AppError(ErrorCode.RESOURCE_CONFLICT, "用户名已存在")
    role = await session.scalar(select(Role).where(Role.code == role_code))
    if role is None:
        raise AppError(ErrorCode.VALIDATION_ERROR, "角色不存在")
    digest = await hash_password_async(password)
    user = User(username=username, password_hash=digest, status=True)
    session.add(user)
    try:
        await session.flush()
        session.add(UserRole(user_id=user.id, role_id=role.id))
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise AppError(ErrorCode.RESOURCE_CONFLICT, "用户名已存在") from exc
    loaded = await get_user_with_permissions(session, user.id)
    if loaded is None:
        raise AppError(ErrorCode.INTERNAL_ERROR)
    return loaded
