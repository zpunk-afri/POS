"""FastAPI shared dependencies: DB session, current user, tenant context."""
from typing import Optional, Tuple
from fastapi import Depends, Header, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
import jwt as pyjwt

from config.database import get_db
from core import errors, config_service
from core.security import verify_jwt, decode_jwt_unverified_header
from models.user_models import User, TokenBlacklist
from models.tenant import Tenant


bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Resolve the current user from Bearer access token."""
    if credentials is None:
        raise errors.unauthorized("Missing Authorization header", "AUTH_MISSING")
    token = credentials.credentials
    try:
        header = decode_jwt_unverified_header(token)
        kid = header.get("kid")
        if not kid:
            raise errors.unauthorized("Missing kid in token", "AUTH_INVALID")
        jwt_key = config_service.get_jwt_key_by_id(db, kid)
        if jwt_key is None or jwt_key.status == "revoked":
            raise errors.unauthorized("Unknown signing key", "AUTH_INVALID")
        claims = verify_jwt(token, jwt_key.public_key_pem)
    except pyjwt.ExpiredSignatureError:
        raise errors.unauthorized("Token expired", "AUTH_EXPIRED")
    except pyjwt.PyJWTError:
        raise errors.unauthorized("Invalid token", "AUTH_INVALID")
    except Exception:
        raise errors.unauthorized("Invalid token", "AUTH_INVALID")

    if claims.get("type") != "access":
        raise errors.unauthorized("Not an access token", "AUTH_INVALID")

    jti = claims.get("jti")
    if jti and db.query(TokenBlacklist).filter(TokenBlacklist.jti == jti).first():
        raise errors.unauthorized("Token revoked", "AUTH_REVOKED")

    user_id = claims.get("sub")
    user = db.query(User).filter(User.id == user_id).first()
    if not user or not user.is_active:
        raise errors.unauthorized("User not active", "AUTH_INACTIVE")
    return user


def get_tenant_context(
    request: Request,
    x_tenant_id: Optional[str] = Header(None, alias="X-Tenant-Id"),
    x_device_id: Optional[str] = Header(None, alias="X-Device-Id"),
    x_request_id: Optional[str] = Header(None, alias="X-Request-Id"),
    db: Session = Depends(get_db),
) -> dict:
    """Resolve tenant context. Falls back to default tenant if header missing."""
    tenant: Optional[Tenant] = None
    if x_tenant_id:
        tenant = db.query(Tenant).filter(Tenant.id == x_tenant_id).first()
    if tenant is None:
        tenant = db.query(Tenant).filter(Tenant.is_active.is_(True)).first()
    if tenant is None:
        raise errors.bad_request("No active tenant", "TENANT_MISSING")
    return {
        "tenant_id": tenant.id,
        "device_id": x_device_id,
        "request_id": x_request_id,
    }


def get_current_user_with_context(
    user: User = Depends(get_current_user),
    ctx: dict = Depends(get_tenant_context),
) -> Tuple[User, dict]:
    return user, ctx
