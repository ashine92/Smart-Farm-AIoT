"""
Custom exception classes and FastAPI exception handlers.
"""

from typing import Any, Optional

from fastapi import HTTPException, Request, status
from fastapi.responses import JSONResponse


class AppException(Exception):
    """Base application exception."""

    def __init__(
        self,
        message: str = "An unexpected error occurred",
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail: Optional[Any] = None,
    ) -> None:
        self.message = message
        self.status_code = status_code
        self.detail = detail
        super().__init__(self.message)


class NotFoundException(AppException):
    """Resource not found."""

    def __init__(
        self,
        resource: str = "Resource",
        resource_id: Optional[str] = None,
    ) -> None:
        message = f"{resource} not found"
        if resource_id:
            message = f"{resource} with id '{resource_id}' not found"
        super().__init__(
            message=message,
            status_code=status.HTTP_404_NOT_FOUND,
        )


class AlreadyExistsException(AppException):
    """Resource already exists."""

    def __init__(
        self,
        resource: str = "Resource",
        field: Optional[str] = None,
        value: Optional[str] = None,
    ) -> None:
        message = f"{resource} already exists"
        if field and value:
            message = f"{resource} with {field} '{value}' already exists"
        super().__init__(
            message=message,
            status_code=status.HTTP_409_CONFLICT,
        )


class UnauthorizedException(AppException):
    """Authentication required or failed."""

    def __init__(self, message: str = "Authentication required") -> None:
        super().__init__(
            message=message,
            status_code=status.HTTP_401_UNAUTHORIZED,
        )


class ForbiddenException(AppException):
    """Insufficient permissions."""

    def __init__(self, message: str = "Insufficient permissions") -> None:
        super().__init__(
            message=message,
            status_code=status.HTTP_403_FORBIDDEN,
        )


class ValidationException(AppException):
    """Validation error."""

    def __init__(
        self,
        message: str = "Validation error",
        detail: Optional[Any] = None,
    ) -> None:
        super().__init__(
            message=message,
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=detail,
        )


class ExternalServiceException(AppException):
    """External service communication error."""

    def __init__(
        self,
        service: str = "External service",
        message: Optional[str] = None,
    ) -> None:
        msg = f"{service} is unavailable"
        if message:
            msg = f"{service}: {message}"
        super().__init__(
            message=msg,
            status_code=status.HTTP_502_BAD_GATEWAY,
        )


async def app_exception_handler(
    request: Request,
    exc: AppException,
) -> JSONResponse:
    """Handle all AppException subclasses."""
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": True,
            "message": exc.message,
            "detail": exc.detail,
            "path": str(request.url),
        },
    )


async def http_exception_handler(
    request: Request,
    exc: HTTPException,
) -> JSONResponse:
    """Handle FastAPI HTTPException."""
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": True,
            "detail": exc.detail,
            "message": exc.detail,
            "path": str(request.url),
            **({"action": exc.chat_action} if isinstance(getattr(exc, "chat_action", None), dict) else {}),
            **({"error_code": exc.error_code} if isinstance(getattr(exc, "error_code", None), str) else {}),
        },
        headers=exc.headers,
    )


async def generic_exception_handler(
    request: Request,
    exc: Exception,
) -> JSONResponse:
    """Handle unexpected exceptions."""
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "error": True,
            "message": "Internal server error",
            "path": str(request.url),
        },
    )
