"""SQLAlchemy ORM models for SmartPOS.

All models grouped into related files but imported here for `Base.metadata.create_all`.
All tables: UUID id, tenant_id, created_at/updated_at. Money = integer minor units (rupiah penuh).
Financial tables (sale/sale_item/payment/refund/cash_movement) are append-only.
"""
from .base import Base
from .config_models import AppConfig, IntegrationConfig, Credential, JwtKey
from .tenant import Tenant, Outlet
from .user_models import User, Device, Role, Permission, UserRole, RolePermission, RefreshToken, TokenBlacklist
from .catalog import Category, Product, Stock
from .sales_models import Shift, CashMovement, Sale, SaleItem, Payment, Refund
from .customer import Customer
from .audit import AuditLog

__all__ = [
    "Base",
    "AppConfig", "IntegrationConfig", "Credential", "JwtKey",
    "Tenant", "Outlet",
    "User", "Device", "Role", "Permission", "UserRole", "RolePermission",
    "RefreshToken", "TokenBlacklist",
    "Category", "Product", "Stock",
    "Shift", "CashMovement", "Sale", "SaleItem", "Payment", "Refund",
    "Customer",
    "AuditLog",
]
