from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import PERMISSION_DESCRIPTIONS, ROLE_PERMISSIONS, PermissionCode
from app.models.rbac import Permission, Role, RolePermission


ROLE_METADATA: dict[str, tuple[str, str]] = {
    "admin": ("系统管理员", "拥有全部业务与知识库管理权限"),
    "user": ("普通用户", "可创建和查看本人创建的工单，使用 AI 对话和知识库查询"),
}


async def seed_rbac(session: AsyncSession, *, commit: bool = True) -> None:
    """幂等写入内置权限、角色和角色-权限关系。"""

    permissions = {
        row.code: row
        for row in (await session.scalars(select(Permission))).all()
    }
    for code, description in PERMISSION_DESCRIPTIONS.items():
        if code.value not in permissions:
            row = Permission(code=code.value, name=description, description=description)
            session.add(row)
            permissions[code.value] = row
    await session.flush()

    roles = {row.code: row for row in (await session.scalars(select(Role))).all()}
    for code, (name, description) in ROLE_METADATA.items():
        if code not in roles:
            row = Role(code=code, name=name, description=description, is_system=True)
            session.add(row)
            roles[code] = row
    await session.flush()

    existing = {
        (role_id, permission_id)
        for role_id, permission_id in (
            await session.execute(select(RolePermission.role_id, RolePermission.permission_id))
        ).all()
    }
    for role_code, permission_codes in ROLE_PERMISSIONS.items():
        role = roles[role_code]
        for permission_code in permission_codes:
            permission = permissions[permission_code.value]
            pair = (role.id, permission.id)
            if pair not in existing:
                session.add(RolePermission(role_id=role.id, permission_id=permission.id))
                existing.add(pair)
    if commit:
        await session.commit()
    else:
        await session.flush()


async def get_role_by_code(session: AsyncSession, code: str) -> Role | None:
    return await session.scalar(select(Role).where(Role.code == code))

