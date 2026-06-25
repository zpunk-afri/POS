"""Catalog: Category, Product, Stock."""
from sqlalchemy import Column, String, Boolean, Integer, ForeignKey, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID

from .base import Base, TimestampMixin, TenantMixin, uuid_str


class Category(Base, TimestampMixin, TenantMixin):
    __tablename__ = "category"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid_str)
    code = Column(String(32), nullable=False)
    name = Column(String(128), nullable=False)
    icon = Column(String(32), nullable=True)
    sort_order = Column(Integer, nullable=False, default=0)
    is_active = Column(Boolean, nullable=False, default=True)


class Product(Base, TimestampMixin, TenantMixin):
    __tablename__ = "product"
    __table_args__ = (UniqueConstraint("tenant_id", "sku", name="uq_product_sku"),)

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid_str)
    category_id = Column(UUID(as_uuid=False), ForeignKey("category.id"), nullable=True)
    sku = Column(String(64), nullable=False)
    barcode = Column(String(64), nullable=True, index=True)
    name = Column(String(128), nullable=False, index=True)
    price = Column(Integer, nullable=False)  # minor units (rupiah penuh)
    uom = Column(String(16), nullable=False, default="pcs")
    tax_class = Column(String(16), nullable=False, default="standard")  # standard|exempt
    image_emoji = Column(String(8), nullable=True)  # emoji as placeholder image
    is_best_seller = Column(Boolean, nullable=False, default=False)
    is_active = Column(Boolean, nullable=False, default=True)


class Stock(Base, TimestampMixin, TenantMixin):
    __tablename__ = "stock"
    __table_args__ = (UniqueConstraint("product_id", "outlet_id", name="uq_stock_product_outlet"),)

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid_str)
    product_id = Column(UUID(as_uuid=False), ForeignKey("product.id"), nullable=False)
    outlet_id = Column(UUID(as_uuid=False), nullable=False)
    on_hand = Column(Integer, nullable=False, default=0)
    available = Column(Integer, nullable=False, default=0)
