from __future__ import annotations

from enum import StrEnum


class FaultType(StrEnum):
    NETWORK = "网络故障"
    REMOTE_ACCESS = "远程接入"
    HARDWARE = "硬件外设"
    ACCOUNT = "账号权限"
    SOFTWARE = "应用软件"
    SYSTEM = "终端系统"


class TicketPriority(StrEnum):
    P1 = "P1"
    P2 = "P2"
    P3 = "P3"
    P4 = "P4"


class TicketStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    RESOLVED = "resolved"
    CLOSED = "closed"


ALLOWED_TICKET_TRANSITIONS: dict[TicketStatus, set[TicketStatus]] = {
    TicketStatus.PENDING: {TicketStatus.PROCESSING},
    TicketStatus.PROCESSING: {TicketStatus.RESOLVED},
    TicketStatus.RESOLVED: {TicketStatus.CLOSED, TicketStatus.PROCESSING},
    TicketStatus.CLOSED: set(),
}


class KnowledgeSourceType(StrEnum):
    TEXT = "text"
    MD = "md"
    TXT = "txt"
    PDF = "pdf"


class VectorStatus(StrEnum):
    PENDING = "pending"
    INDEXING = "indexing"
    INDEXED = "indexed"
    FAILED = "failed"
    REINDEXING = "reindexing"
    DELETING = "deleting"


BUSY_VECTOR_STATUSES = {
    VectorStatus.INDEXING.value,
    VectorStatus.REINDEXING.value,
    VectorStatus.DELETING.value,
}


class TaskStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class MessageRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


class MessageStatus(StrEnum):
    COMPLETED = "completed"
    FAILED = "failed"
    PARTIAL = "partial"


class PermissionCode(StrEnum):
    TICKET_CREATE = "ticket:create"
    TICKET_READ = "ticket:read"
    TICKET_READ_ANY = "ticket:read:any"
    TICKET_UPDATE = "ticket:update"
    TICKET_TRANSITION = "ticket:transition"
    TICKET_DELETE = "ticket:delete"
    TICKET_ANALYZE = "ticket:analyze"
    KNOWLEDGE_READ = "knowledge:read"
    KNOWLEDGE_WRITE = "knowledge:write"
    KNOWLEDGE_DELETE = "knowledge:delete"
    KNOWLEDGE_REINDEX = "knowledge:reindex"
    CHAT_USE = "chat:use"
    CHAT_READ_ANY = "chat:read:any"
    USER_MANAGE = "user:manage"


PERMISSION_DESCRIPTIONS: dict[PermissionCode, str] = {
    PermissionCode.TICKET_CREATE: "创建工单",
    PermissionCode.TICKET_READ: "查看工单（普通用户限本人）",
    PermissionCode.TICKET_READ_ANY: "查看全部工单",
    PermissionCode.TICKET_UPDATE: "修改工单基础字段",
    PermissionCode.TICKET_TRANSITION: "流转/关闭工单",
    PermissionCode.TICKET_DELETE: "软删除工单",
    PermissionCode.TICKET_ANALYZE: "触发工单 AI 分析",
    PermissionCode.KNOWLEDGE_READ: "查询知识库",
    PermissionCode.KNOWLEDGE_WRITE: "向知识库入库",
    PermissionCode.KNOWLEDGE_DELETE: "删除知识库文档",
    PermissionCode.KNOWLEDGE_REINDEX: "重建知识库索引",
    PermissionCode.CHAT_USE: "使用 AI 对话",
    PermissionCode.CHAT_READ_ANY: "审计全部会话",
    PermissionCode.USER_MANAGE: "创建用户与分配角色",
}


ROLE_PERMISSIONS: dict[str, set[PermissionCode]] = {
    "admin": set(PermissionCode),
    "user": {
        PermissionCode.TICKET_CREATE,
        PermissionCode.TICKET_READ,
        PermissionCode.TICKET_ANALYZE,
        PermissionCode.KNOWLEDGE_READ,
        PermissionCode.CHAT_USE,
    },
}

