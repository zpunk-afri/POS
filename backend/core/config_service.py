"""ConfigService — reads app_config, integration_config, credential, jwt_key from DB.

Caches results in-memory (Redis can be added later via the same interface).
"""
import json
import time
from threading import Lock
from typing import Any, Optional

from sqlalchemy.orm import Session

from models.config_models import AppConfig, IntegrationConfig, Credential, JwtKey
from core.security import decrypt_secret


_CACHE_TTL_SECONDS = 60
_CACHE_LOCK = Lock()
_CACHE: dict[str, tuple[float, Any]] = {}


def _cache_get(key: str) -> Optional[Any]:
    item = _CACHE.get(key)
    if item is None:
        return None
    expires_at, value = item
    if time.time() > expires_at:
        _CACHE.pop(key, None)
        return None
    return value


def _cache_set(key: str, value: Any, ttl: int = _CACHE_TTL_SECONDS) -> None:
    _CACHE[key] = (time.time() + ttl, value)


def cache_reload() -> None:
    """Bypass and clear all cached config (admin endpoint)."""
    with _CACHE_LOCK:
        _CACHE.clear()


def get_config(db: Session, key: str, default: Optional[Any] = None,
               tenant_id: Optional[str] = None, scope: str = "global") -> Any:
    """Get a runtime config value, coercing to its declared type."""
    cache_key = f"app_config:{tenant_id}:{scope}:{key}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    row = (
        db.query(AppConfig)
        .filter(
            AppConfig.config_key == key,
            AppConfig.scope == scope,
            AppConfig.is_active.is_(True),
            (AppConfig.tenant_id == tenant_id) | (AppConfig.tenant_id.is_(None)),
        )
        .order_by(AppConfig.tenant_id.is_(None).asc())
        .first()
    )
    if row is None:
        return default

    val: Any = row.config_value
    if row.value_type == "int":
        val = int(val)
    elif row.value_type == "bool":
        val = val.lower() in ("true", "1", "yes")
    elif row.value_type == "json":
        val = json.loads(val)
    _cache_set(cache_key, val)
    return val


def set_config(db: Session, key: str, value: Any, value_type: str = "string",
               tenant_id: Optional[str] = None, scope: str = "global",
               updated_by: Optional[str] = None) -> AppConfig:
    """Upsert a config row and invalidate cache."""
    row = (
        db.query(AppConfig)
        .filter(
            AppConfig.config_key == key,
            AppConfig.scope == scope,
            AppConfig.tenant_id.is_(None) if tenant_id is None else AppConfig.tenant_id == tenant_id,
        )
        .first()
    )
    serialized = value if value_type in ("string",) else (
        json.dumps(value) if value_type == "json" else str(value)
    )
    if row:
        row.config_value = serialized
        row.value_type = value_type
        row.is_active = True
        row.updated_by = updated_by
    else:
        row = AppConfig(
            tenant_id=tenant_id,
            config_key=key,
            config_value=serialized,
            value_type=value_type,
            scope=scope,
            is_active=True,
            updated_by=updated_by,
        )
        db.add(row)
    db.commit()
    db.refresh(row)
    cache_reload()
    return row


def get_integration(db: Session, code: str, environment: str = "sandbox",
                    tenant_id: Optional[str] = None) -> Optional[IntegrationConfig]:
    """Fetch integration config row (non-secret)."""
    cache_key = f"integration:{tenant_id}:{code}:{environment}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached
    row = (
        db.query(IntegrationConfig)
        .filter(
            IntegrationConfig.code == code,
            IntegrationConfig.environment == environment,
            (IntegrationConfig.tenant_id == tenant_id) | (IntegrationConfig.tenant_id.is_(None)),
        )
        .order_by(IntegrationConfig.tenant_id.is_(None).asc())
        .first()
    )
    if row:
        _cache_set(cache_key, row)
    return row


def resolve_secret(db: Session, integration_code: str, secret_name: str,
                   tenant_id: Optional[str] = None) -> Optional[bytes]:
    """Decrypt and return a secret. Plaintext lives in memory only — never log this."""
    row = (
        db.query(Credential)
        .filter(
            Credential.integration_code == integration_code,
            Credential.secret_name == secret_name,
            Credential.is_active.is_(True),
            (Credential.tenant_id == tenant_id) | (Credential.tenant_id.is_(None)),
        )
        .order_by(Credential.tenant_id.is_(None).asc())
        .first()
    )
    if row is None or row.secret_ciphertext is None:
        return None
    aad = f"{integration_code}:{secret_name}".encode("utf-8")
    return decrypt_secret(bytes(row.secret_ciphertext), aad)


def get_active_jwt_key(db: Session) -> Optional[JwtKey]:
    """Return the currently active JWT signing key."""
    return (
        db.query(JwtKey)
        .filter(JwtKey.status == "active")
        .order_by(JwtKey.created_at.desc())
        .first()
    )


def get_jwt_key_by_id(db: Session, key_id: str) -> Optional[JwtKey]:
    return db.query(JwtKey).filter(JwtKey.key_id == key_id).first()
