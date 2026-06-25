"""Customer model."""
from sqlalchemy import Column, String, Boolean, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID

from .base import Base, TimestampMixin, TenantMixin, uuid_str


class Customer(Base, TimestampMixin, TenantMixin):
    __tablename__ = "customer"
    __table_args__ = (UniqueConstraint("tenant_id", "phone", name="uq_customer_phone"),)

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid_str)
    name = Column(String(128), nullable=False)
    phone = Column(String(32), nullable=True, index=True)
    email = Column(String(128), nullable=True)
    notes = Column(String(256), nullable=True)
    is_provisional = Column(Boolean, nullable=False, default=False)
    is_active = Column(Boolean, nullable=False, default=True)
