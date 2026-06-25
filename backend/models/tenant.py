"""Tenant and Outlet models."""
from sqlalchemy import Column, String, Boolean
from sqlalchemy.dialects.postgresql import UUID

from .base import Base, TimestampMixin, TenantMixin, uuid_str


class Tenant(Base, TimestampMixin):
    __tablename__ = "tenant"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid_str)
    name = Column(String(128), nullable=False)
    code = Column(String(64), nullable=False, unique=True)
    is_active = Column(Boolean, nullable=False, default=True)
    tax_npwp = Column(String(32), nullable=True)


class Outlet(Base, TimestampMixin, TenantMixin):
    __tablename__ = "outlet"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid_str)
    name = Column(String(128), nullable=False)
    code = Column(String(64), nullable=False)
    address = Column(String(256), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
