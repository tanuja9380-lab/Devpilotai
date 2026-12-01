"""Application domain exceptions and consistent JSON error responses."""

from typing import Any

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.logging import correlation_id_ctx


class AppError(Exception):
    """Base structured application error."""

    def __init__(
        self,
        message: str,
        code: str = "application_error",
        status_code: int = status.HTTP_400_BAD_REQUEST,
        details: Any = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details


class IntegrationNotConfiguredError(AppError):
    """Raised when an external service (AI provider, GitHub OAuth) lacks credentials."""

    def __init__(self, integration: str, message: str) -> None:
        super().__init__(
            message=message,
            code=f"{integration}_not_configured",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )


class ExternalServiceError(AppError):
    """Raised when an upstream API (GitHub, Gemini, OpenAI) fails."""

    def __init__(self, service: str, message: str, status_code: int = status.HTTP_502_BAD_GATEWAY) -> None:
        super().__init__(message=message, code=f"{service}_error", status_code=status_code)


def _error_payload(code: str, message: str, details: Any = None) -> dict[str, Any]:
    return {
        "error": {
            "code": code,
            "message": message,
            "correlation_id": correlation_id_ctx.get("-"),
            "details": details,
        }
    }


def register_exception_handlers(app: FastAPI) -> None:
    """Register unified exception handlers on the FastAPI instance."""

    @app.exception_handler(AppError)
    async def handle_app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(exc.code, exc.message, exc.details),
        )

    @app.exception_handler(HTTPException)
    async def handle_http_exception(_: Request, exc: HTTPException) -> JSONResponse:
        detail = exc.detail if isinstance(exc.detail, str) else "Request error"
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload("http_error", detail, exc.detail if not isinstance(exc.detail, str) else None),
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=_error_payload("validation_error", "Invalid request payload.", exc.errors()),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_error_payload("internal_server_error", "An unexpected internal error occurred."),
        )
