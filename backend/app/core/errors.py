from __future__ import annotations

from enum import IntEnum
from typing import Any


class ErrorCode(IntEnum):
    SUCCESS = 0
    VALIDATION_ERROR = 1001
    UNSUPPORTED_FILE_TYPE = 1002
    FILE_TOO_LARGE = 1003
    FILE_CONTENT_INVALID = 1004

    INVALID_CREDENTIALS = 2001
    TOKEN_EXPIRED = 2002
    FORBIDDEN = 2003
    ACCOUNT_DISABLED = 2004
    TOKEN_REVOKED = 2005

    RESOURCE_NOT_FOUND = 3001
    RESOURCE_CONFLICT = 3002

    INVALID_STATUS_TRANSITION = 4001
    TICKET_CLOSED_IMMUTABLE = 4002
    SOLUTION_REQUIRED = 4003
    TICKET_DELETED = 4004
    DOCUMENT_BUSY = 4005

    MODEL_TIMEOUT = 5001
    MODEL_OUTPUT_INVALID = 5002
    RETRIEVAL_FAILED = 5003
    TOOL_EXECUTION_FAILED = 5004
    VECTOR_STORE_UNAVAILABLE = 5005
    EMBEDDING_FAILED = 5006
    MODEL_CALL_FAILED = 5007
    CONTEXT_LIMIT_EXCEEDED = 5008

    INTERNAL_ERROR = 9000


ERROR_SPECS: dict[ErrorCode, tuple[int, str]] = {
    ErrorCode.VALIDATION_ERROR: (200, "参数校验失败"),
    ErrorCode.UNSUPPORTED_FILE_TYPE: (200, "不支持的文件类型"),
    ErrorCode.FILE_TOO_LARGE: (200, "文件超过大小限制"),
    ErrorCode.FILE_CONTENT_INVALID: (200, "文件内容无法解析"),
    ErrorCode.INVALID_CREDENTIALS: (401, "用户名或密码错误，或未提供有效登录凭据"),
    ErrorCode.TOKEN_EXPIRED: (401, "登录已过期，请重新登录"),
    ErrorCode.FORBIDDEN: (403, "无权执行该操作"),
    ErrorCode.ACCOUNT_DISABLED: (403, "账号已禁用"),
    ErrorCode.TOKEN_REVOKED: (401, "登录凭据已失效，请重新登录"),
    ErrorCode.RESOURCE_NOT_FOUND: (404, "资源不存在"),
    ErrorCode.RESOURCE_CONFLICT: (200, "资源冲突"),
    ErrorCode.INVALID_STATUS_TRANSITION: (200, "工单状态流转不合法"),
    ErrorCode.TICKET_CLOSED_IMMUTABLE: (200, "工单已关闭，不能修改"),
    ErrorCode.SOLUTION_REQUIRED: (200, "解决工单时必须填写处理方案"),
    ErrorCode.TICKET_DELETED: (200, "工单已删除"),
    ErrorCode.DOCUMENT_BUSY: (200, "知识库文档正在处理中，请稍后重试"),
    ErrorCode.MODEL_TIMEOUT: (200, "模型调用超时"),
    ErrorCode.MODEL_OUTPUT_INVALID: (200, "模型输出不符合预期格式"),
    ErrorCode.RETRIEVAL_FAILED: (200, "知识检索失败"),
    ErrorCode.TOOL_EXECUTION_FAILED: (200, "工具调用失败"),
    ErrorCode.VECTOR_STORE_UNAVAILABLE: (200, "向量库暂不可用"),
    ErrorCode.EMBEDDING_FAILED: (200, "向量化服务暂不可用"),
    ErrorCode.MODEL_CALL_FAILED: (200, "模型服务调用失败"),
    ErrorCode.CONTEXT_LIMIT_EXCEEDED: (200, "对话上下文超过模型限制"),
    ErrorCode.INTERNAL_ERROR: (500, "服务器内部错误"),
}


def http_status_for(code: ErrorCode) -> int:
    return ERROR_SPECS[code][0]


def default_message_for(code: ErrorCode) -> str:
    return ERROR_SPECS[code][1]


class AppError(Exception):
    def __init__(
        self,
        code: ErrorCode,
        message: str | None = None,
        *,
        data: Any = None,
        headers: dict[str, str] | None = None,
        log_detail: str | None = None,
    ) -> None:
        super().__init__(message or default_message_for(code))
        self.code = code
        self.message = message or default_message_for(code)
        self.data = data
        self.headers = headers or {}
        self.log_detail = log_detail

    @property
    def http_status(self) -> int:
        return http_status_for(self.code)


def error_payload(code: ErrorCode, message: str | None = None, data: Any = None) -> dict[str, Any]:
    return {"code": int(code), "message": message or default_message_for(code), "data": data}

