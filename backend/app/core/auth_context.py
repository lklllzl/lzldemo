from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.models.enums import PermissionCode


@dataclass(slots=True, frozen=True)
class AuthenticatedUser:
    id: int
    username: str
    roles: tuple[str, ...]
    permissions: frozenset[str]
    jti: str
    token_expires_at: datetime

    def has(self, permission: str | PermissionCode) -> bool:
        return str(permission) in self.permissions

