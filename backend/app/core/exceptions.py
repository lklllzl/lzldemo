from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.errors import AppError, ErrorCode, error_payload, http_status_for
from app.core.logging import get_request_id


logger = logging.getLogger("app.errors")


def _json_response(code: ErrorCode, message: str | None = None, data: Any = None) -> JSONResponse:
    return JSONResponse(
        status_code=http_status_for(code),
        content=jsonable_encoder(error_payload(code, message, data)),
    )


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        if exc.log_detail:
            logger.warning(
                "business error code=%s path=%s request_id=%s detail=%s",
                int(exc.code),
                request.url.path,
                get_request_id(),
                exc.log_detail,
            )
        elif int(exc.code) >= 5000:
            logger.warning(
                "external/ai error code=%s path=%s request_id=%s message=%s",
                int(exc.code),
                request.url.path,
                get_request_id(),
                exc.message,
            )
        payload = error_payload(exc.code, exc.message, exc.data)
        return JSONResponse(
            status_code=exc.http_status,
            content=jsonable_encoder(payload),
            headers=exc.headers or None,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        # 不返回原始 input/ctx，避免把密码等敏感字段带入响应
        errors = [
            {
                "loc": [str(part) for part in err.get("loc", ())],
                "type": err.get("type", "value_error"),
                "msg": err.get("msg", "invalid value"),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=200,
            content=jsonable_encoder(
                error_payload(
                    ErrorCode.VALIDATION_ERROR,
                    "参数校验失败",
                    {"errors": errors},
                )
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        if exc.status_code == 404:
            code = ErrorCode.RESOURCE_NOT_FOUND
        elif exc.status_code == 401:
            code = ErrorCode.INVALID_CREDENTIALS
        elif exc.status_code == 403:
            code = ErrorCode.FORBIDDEN
        elif exc.status_code >= 500:
            code = ErrorCode.INTERNAL_ERROR
        else:
            code = ErrorCode.VALIDATION_ERROR
        message = str(exc.detail) if isinstance(exc.detail, str) else None
        if exc.status_code == 404:
            message = "请求的资源不存在"
        elif exc.status_code == 405:
            message = "请求方法不支持"
        return _json_response(code, message)

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception(
            "unhandled exception path=%s request_id=%s",
            request.url.path,
            get_request_id(),
        )
        return _json_response(ErrorCode.INTERNAL_ERROR)
