"""Sales/financial models — APPEND-ONLY (no updates after commit except status flags)."""
from sqlalchemy import Column, String, Boolean, Integer, ForeignKey, DateTime, UniqueConstraint, Text
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship

from .base import Base, TimestampMixin, TenantMixin, uuid_str, utcnow


class Shift(Base, TimestampMixin, TenantMixin):
    __tablename__ = "shift"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid_str)
    outlet_id = Column(UUID(as_uuid=False), nullable=False)
    user_id = Column(UUID(as_uuid=False), nullable=False)
    opening_float = Column(Integer, nullable=False, default=0)
    expected = Column(Integer, nullable=False, default=0)
    counted = Column(Integer, nullable=False, default=0)
    variance = Column(Integer, nullable=False, default=0)
    status = Column(String(16), nullable=False, default="open")  # open|closed
    opened_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    closed_at = Column(DateTime(timezone=True), nullable=True)


class CashMovement(Base, TenantMixin):
    """Append-only cash in/out within a shift."""
    __tablename__ = "cash_movement"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid_str)
    shift_id = Column(UUID(as_uuid=False), ForeignKey("shift.id"), nullable=False)
    movement_type = Column(String(16), nullable=False)  # cash_in|cash_out
    amount = Column(Integer, nullable=False)
    note = Column(String(256), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    created_by = Column(UUID(as_uuid=False), nullable=False)


class Sale(Base, TenantMixin):
    """Sale transaction — immutable except for status flag transitions."""
    __tablename__ = "sale"
    __table_args__ = (
        UniqueConstraint("tenant_id", "offline_id", name="uq_sale_offline_id"),
        UniqueConstraint("tenant_id", "idempotency_key", name="uq_sale_idempotency"),
    )

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid_str)
    offline_id = Column(UUID(as_uuid=False), nullable=False, index=True)
    idempotency_key = Column(String(64), nullable=False, index=True)  # X-Request-Id
    outlet_id = Column(UUID(as_uuid=False), nullable=False)
    shift_id = Column(UUID(as_uuid=False), nullable=False)
    cashier_id = Column(UUID(as_uuid=False), nullable=False)
    customer_id = Column(UUID(as_uuid=False), nullable=True)
    receipt_no = Column(String(32), nullable=False, unique=True)
    subtotal = Column(Integer, nullable=False)
    discount_total = Column(Integer, nullable=False, default=0)
    tax_total = Column(Integer, nullable=False, default=0)
    total = Column(Integer, nullable=False)
    paid_total = Column(Integer, nullable=False, default=0)
    change_amount = Column(Integer, nullable=False, default=0)
    tax_mode = Column(String(16), nullable=False, default="exclusive")  # inclusive|exclusive
    status = Column(String(16), nullable=False, default="completed")    # completed|refunded|void
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    items = relationship("SaleItem", back_populates="sale", cascade="all, delete-orphan")
    payments = relationship("Payment", back_populates="sale", cascade="all, delete-orphan")


class SaleItem(Base, TenantMixin):
    __tablename__ = "sale_item"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid_str)
    sale_id = Column(UUID(as_uuid=False), ForeignKey("sale.id"), nullable=False, index=True)
    product_id = Column(UUID(as_uuid=False), ForeignKey("product.id"), nullable=False)
    product_name = Column(String(128), nullable=False)
    qty = Column(Integer, nullable=False)
    unit_price = Column(Integer, nullable=False)  # price_at_sale
    discount = Column(Integer, nullable=False, default=0)
    line_total = Column(Integer, nullable=False)
    note = Column(String(256), nullable=True)
    sale = relationship("Sale", back_populates="items")


class Payment(Base, TenantMixin):
    __tablename__ = "payment"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid_str)
    sale_id = Column(UUID(as_uuid=False), ForeignKey("sale.id"), nullable=False, index=True)
    method = Column(String(16), nullable=False)  # cash|qris|edc
    amount = Column(Integer, nullable=False)
    reference_no = Column(String(64), nullable=True)
    qr_content = Column(Text, nullable=True)
    settlement_status = Column(String(16), nullable=False, default="settled")  # pending|settled|failed
    paid_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    payload = Column(JSONB, nullable=True)
    sale = relationship("Sale", back_populates="payments")


class Refund(Base, TenantMixin):
    __tablename__ = "refund"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid_str)
    sale_id = Column(UUID(as_uuid=False), ForeignKey("sale.id"), nullable=False)
    reason = Column(String(256), nullable=True)
    amount = Column(Integer, nullable=False)
    refunded_by = Column(UUID(as_uuid=False), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
