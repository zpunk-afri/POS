"""Shared base columns + Base re-export from config.database."""
import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, String
from sqlalchemy.dialects.postgresql import UUID

from config.database import Base


def uuid_str() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TimestampMixin:
    """Adds created_at / updated_at columns to a model."""
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class TenantMixin:
    """Adds tenant_id column for multi-tenant scoping."""
    tenant_id = Column(UUID(as_uuid=False), nullable=False, index=True)


__all__ = ["Base", "TimestampMixin", "TenantMixin", "uuid_str", "utcnow"]
