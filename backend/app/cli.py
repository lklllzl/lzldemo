from __future__ import annotations

import argparse
import asyncio
import getpass
import sys

from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import hash_password, validate_password
from app.db.session import build_engine
from app.models.rbac import Role, User, UserRole
from app.services.rbac_seed import seed_rbac


def _password_from_args(password: str | None) -> str:
    if password:
        return password
    password = getpass.getpass("管理员密码（输入不可见）: ")
    confirm = getpass.getpass("再次输入密码: ")
    if password != confirm:
        raise SystemExit("两次输入的密码不一致")
    return password


async def _create_admin(username: str, password: str) -> int:
    settings = get_settings()
    engine, factory = build_engine(settings)
    try:
        async with factory() as session:
            await seed_rbac(session, commit=False)
            existing = await session.scalar(select(User).where(User.username == username))
            if existing is not None:
                print(f"用户 {username!r} 已存在，未做修改", file=sys.stderr)
                return 1
            try:
                validate_password(password)
                digest = await asyncio.to_thread(hash_password, password)
            except ValueError as exc:
                print(str(exc), file=sys.stderr)
                return 2
            admin_role = await session.scalar(select(Role).where(Role.code == "admin"))
            if admin_role is None:
                print("admin 角色不存在", file=sys.stderr)
                return 2
            user = User(username=username, password_hash=digest, status=True)
            session.add(user)
            await session.flush()
            session.add(UserRole(user_id=user.id, role_id=admin_role.id))
            await session.commit()
            print(f"管理员 {username!r} 创建成功 (id={user.id})")
            return 0
    finally:
        await engine.dispose()


async def _seed_rbac() -> int:
    settings = get_settings()
    engine, factory = build_engine(settings)
    try:
        async with factory() as session:
            await seed_rbac(session)
        print("RBAC 角色和权限已同步")
        return 0
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description="IT 运维智能工单 Agent 管理命令")
    sub = parser.add_subparsers(dest="command", required=True)
    admin = sub.add_parser("create-admin", help="创建首个管理员并初始化 RBAC")
    admin.add_argument("--username", default="admin")
    admin.add_argument("--password", help="不建议写入 shell 历史；省略时交互输入")
    sub.add_parser("seed-rbac", help="幂等同步内置角色和权限")
    args = parser.parse_args(argv)

    if args.command == "create-admin":
        password = _password_from_args(args.password)
        try:
            return asyncio.run(_create_admin(args.username, password))
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 2
    if args.command == "seed-rbac":
        return asyncio.run(_seed_rbac())
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

