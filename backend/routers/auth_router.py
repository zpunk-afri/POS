"""Auth router: /api/auth/* endpoints."""
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy.orm import Session
import jwt as pyjwt

from config.database import get_db
from core import errors
from core.deps import get_current_user, get_tenant_context
from core.security import decode_jwt_unverified_header
from schemas import (
    LoginRequest, LoginResponse, PinVerifyRequest, RefreshRequest,
    DeviceRegisterRequest, TokenResponse,
)
from services.auth_service import AuthService
from routers._envelope import ok


router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login")
def login(body: LoginRequest, request: Request,
          ctx: dict = Depends(get_tenant_context),
          db: Session = Depends(get_db)):
    """Username/password login. Returns user info + tokens."""
    user, tokens = AuthService(db).login(
        ctx["tenant_id"], body.username, body.password,
        body.device_uid or ctx.get("device_id"), body.device_label,
    )
    return ok(request, LoginResponse(user=user, tokens=tokens).model_dump())


@router.post("/pin/verify")
def pin_verify(body: PinVerifyRequest, request: Request,
               ctx: dict = Depends(get_tenant_context),
               db: Session = Depends(get_db)):
    """Verify a user's 6-digit PIN and return tokens (used for fast cashier login)."""
    user, tokens = AuthService(db).verify_pin_and_issue(
        ctx["tenant_id"], body.user_id, body.pin,
        ctx.get("device_id"), None,
    )
    return ok(request, LoginResponse(user=user, tokens=tokens).model_dump())


@router.post("/refresh")
def refresh(body: RefreshRequest, request: Request, db: Session = Depends(get_db)):
    tokens = AuthService(db).refresh(body.refresh_token)
    return ok(request, tokens.model_dump())


@router.post("/logout")
def logout(request: Request,
           body: Optional[RefreshRequest] = None,
           authorization: Optional[str] = Header(None),
           user=Depends(get_current_user),
           db: Session = Depends(get_db)):
    jti: Optional[str] = None
    jti_exp = None
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1]
        try:
            payload = pyjwt.decode(token, options={"verify_signature": False})
            jti = payload.get("jti")
            if payload.get("exp"):
                jti_exp = datetime.fromtimestamp(payload["exp"], tz=timezone.utc)
        except Exception:
            pass
    refresh_value = body.refresh_token if body else None
    AuthService(db).logout(user.id, jti, jti_exp, refresh_value)
    return ok(request, {"logged_out": True})


@router.post("/device/register")
def device_register(body: DeviceRegisterRequest, request: Request,
                    ctx: dict = Depends(get_tenant_context),
                    user=Depends(get_current_user),
                    db: Session = Depends(get_db)):
    device_id = AuthService(db)._register_device(
        ctx["tenant_id"], user.id, body.device_uid, body.label
    )
    return ok(request, {"device_id": device_id})


@router.get("/me")
def me(request: Request, user=Depends(get_current_user), db: Session = Depends(get_db)):
    summary = AuthService(db)._user_summary(user)
    return ok(request, summary.model_dump())
