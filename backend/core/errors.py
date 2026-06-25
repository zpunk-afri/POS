"""Standardized API errors mapping to envelope (§2 of spec)."""
from fastapi import HTTPException
from typing import Any, List, Optional


class APIError(HTTPException):
    """Custom error that fits envelope format. `code` is machine-readable."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: Optional[List[dict]] = None,
    ):
        super().__init__(status_code=status_code, detail={
            "code": code,
            "message": message,
            "details": details or [],
        })


def unauthorized(message: str = "Invalid credentials", code: str = "AUTH_INVALID") -> APIError:
    return APIError(401, code, message)


def forbidden(message: str = "Forbidden", code: str = "FORBIDDEN") -> APIError:
    return APIError(403, code, message)


def not_found(message: str = "Not found", code: str = "NOT_FOUND") -> APIError:
    return APIError(404, code, message)


def conflict(message: str = "Conflict", code: str = "CONFLICT") -> APIError:
    return APIError(409, code, message)


def bad_request(message: str = "Bad request", code: str = "BAD_REQUEST",
                details: Optional[List[dict]] = None) -> APIError:
    return APIError(400, code, message, details)


def validation_error(message: str = "Validation failed", details: Optional[List[dict]] = None) -> APIError:
    return APIError(422, "VALIDATION_ERROR", message, details)
