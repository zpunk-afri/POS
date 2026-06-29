"""SmartPOS backend entrypoint (FastAPI).

Layered: routers (handlers) -> services -> repositories (SQLAlchemy ORM).
All endpoints under /api/* per ingress rules.
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.cors import CORSMiddleware

from config.database import Base, engine
from core.errors import APIError
from routers.auth_router import router as auth_router
from routers.feature_routers import (
    catalog_router, sales_router, shift_router, customer_router,
    payment_router, sync_router, dashboard_router,
)
from routers.admin_router import admin_router
from scripts import seed as seed_script


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("smartpos")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Create tables and seed on startup."""
    Base.metadata.create_all(bind=engine)
    try:
        seed_script.run()
    except Exception as e:  # noqa: BLE001
        logger.exception("Seed failed: %s", e)
    yield


app = FastAPI(title="SmartPOS API", version="0.1.0", lifespan=lifespan)


# ---------- Error handlers — return envelope (§2) ----------
@app.exception_handler(APIError)
async def api_error_handler(request: Request, exc: APIError):
    detail = exc.detail if isinstance(exc.detail, dict) else {"code": "ERROR", "message": str(exc.detail)}
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "success": False,
            "error": detail,
            "request_id": request.headers.get("X-Request-Id"),
        },
    )


@app.exception_handler(StarletteHTTPException)
async def http_error_handler(request: Request, exc: StarletteHTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "success": False,
            "error": {"code": "HTTP_ERROR", "message": str(exc.detail), "details": []},
            "request_id": request.headers.get("X-Request-Id"),
        },
    )


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    details = [
        {"field": ".".join(str(p) for p in err.get("loc", [])), "message": err.get("msg")}
        for err in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content={
            "success": False,
            "error": {"code": "VALIDATION_ERROR", "message": "Validation failed", "details": details},
            "request_id": request.headers.get("X-Request-Id"),
        },
    )


# ---------- CORS ----------
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------- Health & root ----------
@app.get("/api/health")
async def health():
    return {"success": True, "data": {"status": "ok", "service": "smartpos-api"}, "message": "OK"}


@app.get("/api/")
async def root():
    return {"success": True, "data": {"name": "SmartPOS API", "version": "0.1.0"}, "message": "OK"}


# ---------- Routers ----------
app.include_router(auth_router)
app.include_router(catalog_router)
app.include_router(sales_router)
app.include_router(shift_router)
app.include_router(customer_router)
app.include_router(payment_router)
app.include_router(sync_router)
app.include_router(dashboard_router)
app.include_router(admin_router)
