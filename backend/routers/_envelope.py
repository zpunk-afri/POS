"""Envelope helper for response formatting (§2)."""
from typing import Any, Optional
from fastapi import Request


def ok(request: Request, data: Any = None, meta: Optional[dict] = None, message: str = "OK") -> dict:
    return {
        "success": True,
        "data": data,
        "meta": meta,
        "message": message,
        "request_id": request.headers.get("X-Request-Id"),
    }
