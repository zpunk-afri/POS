"""Catalog, sales, shift, customer, payment, sync, dashboard routers."""
from typing import Optional
from fastapi import APIRouter, Depends, Header, Query, Request
from sqlalchemy.orm import Session

from config.database import get_db
from core import errors
from core.deps import get_current_user, get_tenant_context
from models.catalog import Product, Category, Stock
from schemas import (
    ProductDTO, CategoryDTO, SaleCreateRequest, ShiftOpenRequest, ShiftCloseRequest,
    CashMovementRequest, CustomerCreateRequest, SyncPushRequest,
)
from services.sales_service import SalesService
from services.other_services import ShiftService, CustomerService, PaymentService, DashboardService, SyncService
from routers._envelope import ok


# ---------- Catalog router ----------
catalog_router = APIRouter(prefix="/api", tags=["catalog"])


@catalog_router.get("/products")
def list_products(request: Request,
                  q: Optional[str] = Query(None),
                  category_id: Optional[str] = Query(None),
                  barcode: Optional[str] = Query(None),
                  page: int = Query(1, ge=1),
                  per_page: int = Query(50, ge=1, le=200),
                  ctx: dict = Depends(get_tenant_context),
                  _user=Depends(get_current_user),
                  db: Session = Depends(get_db)):
    """List/search products. Supports q, category, barcode, paging."""
    query = db.query(Product).filter(
        Product.tenant_id == ctx["tenant_id"], Product.is_active.is_(True)
    )
    if q:
        like = f"%{q}%"
        query = query.filter((Product.name.ilike(like)) | (Product.sku.ilike(like)))
    if category_id:
        query = query.filter(Product.category_id == category_id)
    if barcode:
        query = query.filter(Product.barcode == barcode)
    total = query.count()
    rows = query.order_by(Product.is_best_seller.desc(), Product.name) \
        .offset((page - 1) * per_page).limit(per_page).all()

    # Get stock info for the active outlet (default: first outlet)
    stock_map: dict = {}
    if rows:
        product_ids = [p.id for p in rows]
        stock_rows = db.query(Stock).filter(Stock.product_id.in_(product_ids)).all()
        for s in stock_rows:
            stock_map[s.product_id] = s.available

    items = [
        ProductDTO(
            id=p.id, category_id=p.category_id, sku=p.sku, barcode=p.barcode,
            name=p.name, price=p.price, uom=p.uom, tax_class=p.tax_class,
            image_emoji=p.image_emoji, is_best_seller=p.is_best_seller,
            is_active=p.is_active, stock_available=stock_map.get(p.id),
        ).model_dump() for p in rows
    ]
    return ok(request, items, meta={
        "page": page, "per_page": per_page, "total": total,
        "total_pages": (total + per_page - 1) // per_page,
    })


@catalog_router.get("/products/{product_id}")
def get_product(product_id: str, request: Request,
                ctx: dict = Depends(get_tenant_context),
                _user=Depends(get_current_user),
                db: Session = Depends(get_db)):
    p = db.query(Product).filter(
        Product.tenant_id == ctx["tenant_id"], Product.id == product_id
    ).first()
    if p is None:
        raise errors.not_found("Produk tidak ditemukan")
    stock = db.query(Stock).filter(Stock.product_id == p.id).first()
    return ok(request, ProductDTO(
        id=p.id, category_id=p.category_id, sku=p.sku, barcode=p.barcode,
        name=p.name, price=p.price, uom=p.uom, tax_class=p.tax_class,
        image_emoji=p.image_emoji, is_best_seller=p.is_best_seller,
        is_active=p.is_active, stock_available=stock.available if stock else None,
    ).model_dump())


@catalog_router.get("/categories")
def list_categories(request: Request,
                    ctx: dict = Depends(get_tenant_context),
                    _user=Depends(get_current_user),
                    db: Session = Depends(get_db)):
    rows = db.query(Category).filter(
        Category.tenant_id == ctx["tenant_id"], Category.is_active.is_(True)
    ).order_by(Category.sort_order, Category.name).all()
    return ok(request, [
        CategoryDTO(id=c.id, code=c.code, name=c.name, icon=c.icon,
                    sort_order=c.sort_order).model_dump() for c in rows
    ])


# ---------- Sales router ----------
sales_router = APIRouter(prefix="/api/sales", tags=["sales"])


@sales_router.post("/transactions")
def create_transaction(body: SaleCreateRequest, request: Request,
                       x_request_id: Optional[str] = Header(None, alias="X-Request-Id"),
                       ctx: dict = Depends(get_tenant_context),
                       user=Depends(get_current_user),
                       db: Session = Depends(get_db)):
    """Create a sale (idempotent via X-Request-Id)."""
    if not x_request_id:
        raise errors.bad_request("X-Request-Id header diperlukan untuk idempotency",
                                  "IDEMPOTENCY_REQUIRED")
    dto = SalesService(db).create_sale(ctx["tenant_id"], user.id, body, x_request_id)
    return ok(request, dto.model_dump())


@sales_router.get("/transactions")
def list_transactions(request: Request,
                      page: int = Query(1, ge=1),
                      per_page: int = Query(20, ge=1, le=100),
                      outlet_id: Optional[str] = Query(None),
                      ctx: dict = Depends(get_tenant_context),
                      _user=Depends(get_current_user),
                      db: Session = Depends(get_db)):
    rows, total = SalesService(db).list_sales(ctx["tenant_id"], page, per_page, outlet_id)
    return ok(request, [r.model_dump() for r in rows], meta={
        "page": page, "per_page": per_page, "total": total,
        "total_pages": (total + per_page - 1) // per_page,
    })


@sales_router.get("/transactions/{sale_id}")
def get_transaction(sale_id: str, request: Request,
                    ctx: dict = Depends(get_tenant_context),
                    _user=Depends(get_current_user),
                    db: Session = Depends(get_db)):
    dto = SalesService(db).get_sale(ctx["tenant_id"], sale_id)
    return ok(request, dto.model_dump())


# ---------- Shift router ----------
shift_router = APIRouter(prefix="/api/sales/shifts", tags=["shift"])


@shift_router.post("/open")
def open_shift(body: ShiftOpenRequest, request: Request,
               ctx: dict = Depends(get_tenant_context),
               user=Depends(get_current_user),
               db: Session = Depends(get_db)):
    dto = ShiftService(db).open_shift(ctx["tenant_id"], user.id, body.outlet_id, body.opening_float)
    return ok(request, dto.model_dump())


@shift_router.post("/{shift_id}/close")
def close_shift(shift_id: str, body: ShiftCloseRequest, request: Request,
                ctx: dict = Depends(get_tenant_context),
                _user=Depends(get_current_user),
                db: Session = Depends(get_db)):
    dto = ShiftService(db).close_shift(ctx["tenant_id"], shift_id, body.counted)
    return ok(request, dto.model_dump())


@shift_router.post("/{shift_id}/cash-in")
def cash_in(shift_id: str, body: CashMovementRequest, request: Request,
            ctx: dict = Depends(get_tenant_context),
            user=Depends(get_current_user),
            db: Session = Depends(get_db)):
    mv = ShiftService(db).add_cash_movement(
        ctx["tenant_id"], user.id, shift_id, "cash_in", body.amount, body.note
    )
    return ok(request, mv)


@shift_router.post("/{shift_id}/cash-out")
def cash_out(shift_id: str, body: CashMovementRequest, request: Request,
             ctx: dict = Depends(get_tenant_context),
             user=Depends(get_current_user),
             db: Session = Depends(get_db)):
    mv = ShiftService(db).add_cash_movement(
        ctx["tenant_id"], user.id, shift_id, "cash_out", body.amount, body.note
    )
    return ok(request, mv)


@shift_router.get("/active")
def active_shift(request: Request,
                 ctx: dict = Depends(get_tenant_context),
                 user=Depends(get_current_user),
                 db: Session = Depends(get_db)):
    dto = ShiftService(db).get_active_shift(ctx["tenant_id"], user.id)
    return ok(request, dto.model_dump() if dto else None)


# ---------- Customer router ----------
customer_router = APIRouter(prefix="/api/customers", tags=["customers"])


@customer_router.get("")
def list_customers(request: Request,
                   q: Optional[str] = Query(None),
                   page: int = Query(1, ge=1),
                   per_page: int = Query(20, ge=1, le=100),
                   ctx: dict = Depends(get_tenant_context),
                   _user=Depends(get_current_user),
                   db: Session = Depends(get_db)):
    rows, total = CustomerService(db).list_customers(ctx["tenant_id"], q, page, per_page)
    return ok(request, [r.model_dump() for r in rows], meta={
        "page": page, "per_page": per_page, "total": total,
        "total_pages": (total + per_page - 1) // per_page,
    })


@customer_router.post("")
def create_customer(body: CustomerCreateRequest, request: Request,
                    ctx: dict = Depends(get_tenant_context),
                    _user=Depends(get_current_user),
                    db: Session = Depends(get_db)):
    dto = CustomerService(db).create_customer(ctx["tenant_id"], body)
    return ok(request, dto.model_dump())


@customer_router.get("/{customer_id}")
def get_customer(customer_id: str, request: Request,
                 ctx: dict = Depends(get_tenant_context),
                 _user=Depends(get_current_user),
                 db: Session = Depends(get_db)):
    dto = CustomerService(db).get_customer(ctx["tenant_id"], customer_id)
    return ok(request, dto.model_dump())


# ---------- Payment router (QRIS) ----------
payment_router = APIRouter(prefix="/api/payments", tags=["payments"])


@payment_router.post("/qris")
def create_qris(body: dict, request: Request,
                ctx: dict = Depends(get_tenant_context),
                _user=Depends(get_current_user),
                db: Session = Depends(get_db)):
    """Generate a dynamic QRIS via SNAP integration. Backend-only."""
    amount = int(body.get("amount", 0))
    if amount <= 0:
        raise errors.bad_request("Amount tidak valid", "AMOUNT_INVALID")
    result = PaymentService(db).create_qris(ctx["tenant_id"], amount)
    return ok(request, result)


# ---------- Sync router ----------
sync_router = APIRouter(prefix="/api/sync", tags=["sync"])


@sync_router.post("/push")
def sync_push(body: SyncPushRequest, request: Request,
              ctx: dict = Depends(get_tenant_context),
              user=Depends(get_current_user),
              db: Session = Depends(get_db)):
    results = SyncService(db).push(ctx["tenant_id"], user.id, body.items)
    return ok(request, {"results": [r.model_dump() for r in results]})


# ---------- Dashboard router ----------
dashboard_router = APIRouter(prefix="/api/reports", tags=["reports"])


@dashboard_router.get("/sales/summary")
def sales_summary(request: Request,
                  ctx: dict = Depends(get_tenant_context),
                  user=Depends(get_current_user),
                  db: Session = Depends(get_db)):
    """Return today's sales summary + active shift + top products."""
    dto = DashboardService(db).get_summary(ctx["tenant_id"], user.id)
    return ok(request, dto.model_dump())
