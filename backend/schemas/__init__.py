"""Pydantic v2 schemas for the SmartPOS API.

Grouped by feature. Envelope is applied at the router layer.
"""
from datetime import datetime
from typing import Any, List, Optional
from pydantic import BaseModel, Field


# ---------- Common envelope ----------
class Envelope(BaseModel):
    success: bool = True
    data: Optional[Any] = None
    meta: Optional[dict] = None
    message: str = "OK"
    request_id: Optional[str] = None


class PageMeta(BaseModel):
    page: int
    per_page: int
    total: int
    total_pages: int


# ---------- Auth ----------
class LoginRequest(BaseModel):
    username: str
    password: str
    device_uid: Optional[str] = None
    device_label: Optional[str] = None


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "Bearer"
    expires_in: int  # seconds


class UserSummary(BaseModel):
    id: str
    username: str
    full_name: str
    outlet_id: Optional[str] = None
    outlet_name: Optional[str] = None
    has_pin: bool


class LoginResponse(BaseModel):
    user: UserSummary
    tokens: TokenResponse


class PinVerifyRequest(BaseModel):
    user_id: str
    pin: str = Field(min_length=6, max_length=6)


class RefreshRequest(BaseModel):
    refresh_token: str


class DeviceRegisterRequest(BaseModel):
    device_uid: str
    label: Optional[str] = None
    outlet_id: Optional[str] = None


# ---------- Product / Inventory ----------
class CategoryDTO(BaseModel):
    id: str
    code: str
    name: str
    icon: Optional[str]
    sort_order: int


class ProductDTO(BaseModel):
    id: str
    category_id: Optional[str]
    sku: str
    barcode: Optional[str]
    name: str
    price: int
    uom: str
    tax_class: str
    image_emoji: Optional[str]
    is_best_seller: bool
    is_active: bool
    stock_available: Optional[int] = None


# ---------- Shift ----------
class ShiftOpenRequest(BaseModel):
    outlet_id: str
    opening_float: int = 0


class ShiftCloseRequest(BaseModel):
    counted: int


class CashMovementRequest(BaseModel):
    amount: int
    note: Optional[str] = None


class ShiftDTO(BaseModel):
    id: str
    outlet_id: str
    user_id: str
    opening_float: int
    expected: int
    counted: int
    variance: int
    status: str
    opened_at: datetime
    closed_at: Optional[datetime]


# ---------- Sales / Cart ----------
class SaleItemRequest(BaseModel):
    product_id: str
    qty: int = Field(ge=1)
    unit_price: int = Field(ge=0)
    discount: int = Field(ge=0, default=0)
    note: Optional[str] = None


class PaymentRequest(BaseModel):
    method: str  # cash|qris
    amount: int = Field(ge=0)
    reference_no: Optional[str] = None


class SaleCreateRequest(BaseModel):
    offline_id: str
    outlet_id: str
    shift_id: str
    customer_id: Optional[str] = None
    items: List[SaleItemRequest]
    discount_total: int = 0
    tax_mode: str = "exclusive"  # inclusive|exclusive
    payments: List[PaymentRequest]
    notes: Optional[str] = None


class SaleItemDTO(BaseModel):
    id: str
    product_id: str
    product_name: str
    qty: int
    unit_price: int
    discount: int
    line_total: int
    note: Optional[str]


class PaymentDTO(BaseModel):
    id: str
    method: str
    amount: int
    reference_no: Optional[str]
    qr_content: Optional[str]
    settlement_status: str
    paid_at: datetime


class SaleDTO(BaseModel):
    id: str
    offline_id: str
    receipt_no: str
    outlet_id: str
    shift_id: str
    customer_id: Optional[str]
    cashier_id: str
    subtotal: int
    discount_total: int
    tax_total: int
    total: int
    paid_total: int
    change_amount: int
    tax_mode: str
    status: str
    created_at: datetime
    items: List[SaleItemDTO]
    payments: List[PaymentDTO]


# ---------- Customer ----------
class CustomerCreateRequest(BaseModel):
    name: str
    phone: Optional[str] = None
    email: Optional[str] = None
    notes: Optional[str] = None
    is_provisional: bool = False


class CustomerDTO(BaseModel):
    id: str
    name: str
    phone: Optional[str]
    email: Optional[str]
    notes: Optional[str]
    is_provisional: bool


# ---------- Sync ----------
class SyncPushItem(BaseModel):
    id: str  # idempotency key (UUID)
    entity_type: str  # transaction|refund|shift|cash_movement
    seq_no: int
    payload: dict


class SyncPushRequest(BaseModel):
    items: List[SyncPushItem]


class SyncPushResultItem(BaseModel):
    id: str
    status: str  # synced|duplicate|failed|conflict
    server_id: Optional[str] = None
    error: Optional[str] = None


class SyncPushResponse(BaseModel):
    results: List[SyncPushResultItem]


# ---------- Dashboard ----------
class DashboardSummary(BaseModel):
    sales_today_total: int
    sales_today_count: int
    sales_yesterday_total: int
    growth_percent: float
    shift_status: Optional[str]
    shift_opened_at: Optional[datetime]
    shift_opening_float: Optional[int]
    sync_pending: int
    top_products: List[dict]
