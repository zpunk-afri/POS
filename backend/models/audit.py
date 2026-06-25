"""Audit log — records sensitive changes (config, secrets, key rotation)."""
from sqlalchemy import Column, String, DateTime
from sqlalchemy.dialects.postgresql import UUID, JSONB

from .base import Base, uuid_str, utcnow


class AuditLog(Base):
    __tablename__ = "audit_log"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid_str)
    tenant_id = Column(UUID(as_uuid=False), nullable=True, index=True)
    actor_user_id = Column(UUID(as_uuid=False), nullable=True)
    action = Column(String(64), nullable=False)
    entity_type = Column(String(64), nullable=False)
    entity_id = Column(String(64), nullable=True)
    before = Column(JSONB, nullable=True)
    after = Column(JSONB, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
