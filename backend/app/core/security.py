from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from jose import ExpiredSignatureError, JWTError, jwt
from pwdlib import PasswordHash
from pwdlib.hashers.bcrypt import BcryptHasher

from app.core.errors import AppError, ErrorCode


JWT_ALGORITHM = "HS256"
JWT_ISSUER = "it-ops-ticket-agent"
password_hash = PasswordHash((BcryptHasher(),))
BCRYPT_MAX_PASSWORD_BYTES = 72


@dataclass(slots=True)
class TokenClaims:
    user_id: int
    jti: str
    expires_at: datetime


def validate_password(password: str, *, min_length: int = 8) -> None:
    if len(password) < min_length:
        raise ValueError(f"密码至少 {min_length} 位")
    if len(password.encode("utf-8")) > BCRYPT_MAX_PASSWORD_BYTES:
        raise ValueError("密码 UTF-8 编码后不能超过 72 字节")


def hash_password(password: str) -> str:
    # 不截断超长密码；bcrypt 只支持 72 字节
    if len(password.encode("utf-8")) > BCRYPT_MAX_PASSWORD_BYTES:
        raise ValueError("密码 UTF-8 编码后不能超过 72 字节")
    return password_hash.hash(password)


async def hash_password_async(password: str) -> str:
    return await asyncio.to_thread(hash_password, password)


def verify_password(password: str, password_digest: str) -> bool:
    if len(password.encode("utf-8")) > BCRYPT_MAX_PASSWORD_BYTES:
        return False
    try:
        return password_hash.verify(password, password_digest)
    except Exception:
        # 损坏的历史哈希或非法输入统一按验证失败处理，避免泄露内部异常
        return False


async def verify_password_async(password: str, password_digest: str) -> bool:
    return await asyncio.to_thread(verify_password, password, password_digest)


def create_access_token(
    user_id: int,
    secret: str,
    expire_minutes: int,
    *,
    now: datetime | None = None,
) -> tuple[str, TokenClaims]:
    issued_at = now or datetime.now(timezone.utc)
    expires_at = issued_at + timedelta(minutes=expire_minutes)
    jti = uuid.uuid4().hex
    payload = {
        "sub": str(user_id),
        "jti": jti,
        "iat": int(issued_at.timestamp()),
        "exp": int(expires_at.timestamp()),
        "typ": "access",
        "iss": JWT_ISSUER,
    }
    token = jwt.encode(payload, secret, algorithm=JWT_ALGORITHM)
    return token, TokenClaims(
        user_id=user_id,
        jti=jti,
        expires_at=expires_at.astimezone(timezone.utc).replace(tzinfo=None),
    )


def decode_access_token(token: str, secret: str) -> TokenClaims:
    try:
        payload = jwt.decode(
            token,
            secret,
            algorithms=[JWT_ALGORITHM],
            issuer=JWT_ISSUER,
            options={"require_sub": True, "require_exp": True, "require_iat": True},
        )
    except ExpiredSignatureError as exc:
        raise AppError(ErrorCode.TOKEN_EXPIRED) from exc
    except JWTError as exc:
        raise AppError(ErrorCode.INVALID_CREDENTIALS, "登录凭据无效") from exc

    if payload.get("typ") != "access":
        raise AppError(ErrorCode.INVALID_CREDENTIALS, "登录凭据类型无效")
    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError) as exc:
        raise AppError(ErrorCode.INVALID_CREDENTIALS, "登录凭据无效") from exc
    jti = payload.get("jti")
    exp = payload.get("exp")
    if not isinstance(jti, str) or not jti or not isinstance(exp, (int, float)):
        raise AppError(ErrorCode.INVALID_CREDENTIALS, "登录凭据无效")
    return TokenClaims(
        user_id=user_id,
        jti=jti,
        expires_at=datetime.fromtimestamp(exp, tz=timezone.utc).replace(tzinfo=None),
    )

