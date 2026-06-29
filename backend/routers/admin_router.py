"""Admin router — integration credentials management (QRIS SNAP, future: WhatsApp, SMTP).

Authorization: gated by `require_admin` which checks `User.username == 'admin'`.
For multi-admin environments switch to UserRole-based RBAC.

All write endpoints encrypt secrets via core.security.encrypt_secret (AES-256-GCM,
AAD = `integration_code:secret_name`) before persistence. Read endpoints NEVER
return plaintext secrets.
"""
from typing import Optional
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from config.database import get_db
from core import errors, config_service
from core.deps import get_current_user, get_tenant_context
from core.security import encrypt_secret
from models.config_models import IntegrationConfig, Credential
from models.user_models import User
from routers._envelope import ok


admin_router = APIRouter(prefix="/api/admin", tags=["admin"])


# ---------- Authorization ----------
def require_admin(user: User = Depends(get_current_user)) -> User:
    """Allow only the seeded `admin` username for now.

    NOTE: This is intentionally minimal. Replace with `UserRole`-based RBAC once
    role checks are needed across multiple admin endpoints.
    """
    if user.username != "admin":
        raise errors.forbidden("Admin access required", "ADMIN_REQUIRED")
    return user


# ---------- Schemas ----------
class QrisCredentialsRequest(BaseModel):
    base_url: str = Field(..., min_length=8, max_length=256)
    client_id: str = Field(..., min_length=4, max_length=128)
    client_secret: str = Field(..., min_length=8, max_length=512)
    private_key_pem: str = Field(..., min_length=1)
    partner_id: Optional[str] = Field(None, max_length=128)
    channel_id: Optional[str] = Field(None, max_length=128)
    merchant_id: Optional[str] = Field(None, max_length=64)
    environment: str = Field("sandbox", pattern="^(sandbox|production)$")
    enabled: bool = True


class IntegrationStatusResponse(BaseModel):
    code: str
    environment: str
    enabled: bool
    base_url: Optional[str] = None
    client_id: Optional[str] = None
    channel_id: Optional[str] = None
    partner_id: Optional[str] = None
    extra: Optional[dict] = None
    has_client_secret: bool = False
    has_private_key: bool = False
    updated_at: Optional[datetime] = None


# ---------- Endpoints ----------
def _upsert_credential(db: Session, tenant_id: str, secret_name: str, plaintext: bytes) -> None:
    """Replace any active credential with the same (tenant, integration, secret_name).

    The Credential table has a UniqueConstraint over (tenant_id, integration_code,
    secret_name, is_active) — meaning rotation can't rely on flipping is_active
    alone (a previous deactivated row would still collide). We therefore HARD
    DELETE prior inactive rows before deactivating the current row, then insert
    the new active row.
    """
    integration_code = "SNAP_QRIS"
    aad = f"{integration_code}:{secret_name}".encode("utf-8")
    ciphertext = encrypt_secret(plaintext, aad)
    # Purge prior inactive history to avoid the (tenant, integ, name, is_active=false) collision.
    db.query(Credential).filter(
        Credential.tenant_id == tenant_id,
        Credential.integration_code == integration_code,
        Credential.secret_name == secret_name,
        Credential.is_active.is_(False),
    ).delete(synchronize_session=False)
    # Deactivate the currently active row (if any).
    db.query(Credential).filter(
        Credential.tenant_id == tenant_id,
        Credential.integration_code == integration_code,
        Credential.secret_name == secret_name,
        Credential.is_active.is_(True),
    ).update({"is_active": False, "rotated_at": datetime.now(timezone.utc)}, synchronize_session=False)
    db.flush()
    db.add(Credential(
        tenant_id=tenant_id,
        integration_code=integration_code,
        secret_name=secret_name,
        secret_ciphertext=ciphertext,
        alg="AES-256-GCM",
        is_active=True,
    ))


@admin_router.get("/integrations/qris")
def get_qris_integration(
    request: Request,
    ctx: dict = Depends(get_tenant_context),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Inspect current QRIS integration config (NEVER returns plaintext secrets)."""
    tenant_id = ctx["tenant_id"]
    integration = (
        db.query(IntegrationConfig)
        .filter(
            IntegrationConfig.code == "SNAP_QRIS",
            IntegrationConfig.tenant_id == tenant_id,
        )
        .first()
    )
    has_client_secret = db.query(Credential).filter(
        Credential.tenant_id == tenant_id,
        Credential.integration_code == "SNAP_QRIS",
        Credential.secret_name == "client_secret",
        Credential.is_active.is_(True),
    ).first() is not None
    has_private_key = db.query(Credential).filter(
        Credential.tenant_id == tenant_id,
        Credential.integration_code == "SNAP_QRIS",
        Credential.secret_name == "private_key_pem",
        Credential.is_active.is_(True),
    ).first() is not None
    payload = IntegrationStatusResponse(
        code="SNAP_QRIS",
        environment=integration.environment if integration else "sandbox",
        enabled=bool(integration and integration.enabled),
        base_url=integration.base_url if integration else None,
        client_id=integration.client_id if integration else None,
        channel_id=integration.channel_id if integration else None,
        partner_id=integration.partner_id if integration else None,
        extra=integration.extra if integration else None,
        has_client_secret=has_client_secret,
        has_private_key=has_private_key,
        updated_at=integration.updated_at if integration else None,
    )
    return ok(request, payload.model_dump(mode="json"))


@admin_router.post("/integrations/qris/credentials")
def upsert_qris_credentials(
    body: QrisCredentialsRequest,
    request: Request,
    ctx: dict = Depends(get_tenant_context),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Load / rotate QRIS SNAP credentials. Body fields are encrypted at-rest.

    Validates PEM shape and a minimum length on the secret, then:
    1. Upserts IntegrationConfig row (non-secret connection params).
    2. Rotates `client_secret` and `private_key_pem` in the Credential table.
    3. Flips `enabled` to the requested value (default True).
    4. Invalidates the config cache so the next /payments/qris call picks up the new state.

    Returns the same shape as GET /integrations/qris (no plaintext).
    """
    tenant_id = ctx["tenant_id"]

    # Basic validation of the private key (PEM PKCS8 or PKCS1)
    pem = body.private_key_pem.strip()
    if not (pem.startswith("-----BEGIN") and "PRIVATE KEY-----" in pem and pem.endswith("-----")):
        raise errors.bad_request(
            "private_key_pem must be a PEM-encoded RSA private key",
            "PRIVATE_KEY_INVALID",
        )

    integration = (
        db.query(IntegrationConfig)
        .filter(
            IntegrationConfig.code == "SNAP_QRIS",
            IntegrationConfig.tenant_id == tenant_id,
        )
        .first()
    )
    extra = {"merchant_id": body.merchant_id} if body.merchant_id else None
    if integration is None:
        integration = IntegrationConfig(
            tenant_id=tenant_id,
            code="SNAP_QRIS",
            display_name="SNAP QRIS (BI)",
            environment=body.environment,
            base_url=body.base_url,
            client_id=body.client_id,
            channel_id=body.channel_id,
            partner_id=body.partner_id,
            extra=extra,
            enabled=body.enabled,
            updated_by=admin.id,
        )
        db.add(integration)
    else:
        integration.environment = body.environment
        integration.base_url = body.base_url
        integration.client_id = body.client_id
        integration.channel_id = body.channel_id
        integration.partner_id = body.partner_id
        integration.extra = extra
        integration.enabled = body.enabled
        integration.updated_by = admin.id

    # Encrypt + persist secrets
    _upsert_credential(db, tenant_id, "client_secret", body.client_secret.encode("utf-8"))
    _upsert_credential(db, tenant_id, "private_key_pem", pem.encode("utf-8"))

    db.commit()
    config_service.cache_reload()

    # Re-read for response
    return get_qris_integration(request, ctx, admin, db)


@admin_router.post("/integrations/qris/toggle")
def toggle_qris_integration(
    body: dict,
    request: Request,
    ctx: dict = Depends(get_tenant_context),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Enable / disable the QRIS integration without rotating credentials."""
    enabled = bool(body.get("enabled", False))
    tenant_id = ctx["tenant_id"]
    integration = (
        db.query(IntegrationConfig)
        .filter(
            IntegrationConfig.code == "SNAP_QRIS",
            IntegrationConfig.tenant_id == tenant_id,
        )
        .first()
    )
    if integration is None:
        raise errors.bad_request(
            "Load credentials first via POST /integrations/qris/credentials",
            "INTEGRATION_MISSING",
        )
    integration.enabled = enabled
    integration.updated_by = admin.id
    db.commit()
    config_service.cache_reload()
    return get_qris_integration(request, ctx, admin, db)


@admin_router.post("/integrations/qris/test")
def test_qris_integration(
    request: Request,
    ctx: dict = Depends(get_tenant_context),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Exercise the credential resolver + SNAP code path with a dummy 1000 IDR amount.

    Returns the same shape as POST /api/payments/qris so the admin can verify
    `channel: 'snap'` + `integration_enabled: true` once creds are loaded.
    """
    from services.other_services import PaymentService
    result = PaymentService(db).create_qris(ctx["tenant_id"], 1000)
    return ok(request, result)
