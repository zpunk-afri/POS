"""Sales service: idempotent transaction creation, totals computation, payments orchestration."""
import secrets
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy.orm import Session

from core import errors, config_service
from models.sales_models import Sale, SaleItem, Payment, Shift
from models.catalog import Product
from schemas import SaleCreateRequest, SaleDTO, SaleItemDTO, PaymentDTO


def compute_totals(items_db: list, items_in: list, discount_total: int,
                   tax_mode: str, tax_rate_pct: int) -> tuple[int, int, int, int]:
    """Compute subtotal, tax_total, total, discount_total.

    Money is in minor units (rupiah). tax_rate_pct is e.g. 11.
    """
    subtotal = 0
    line_results: list[int] = []
    for prod, line in zip(items_db, items_in):
        line_total = prod.price * line.qty - line.discount
        if line_total < 0:
            line_total = 0
        line_results.append(line_total)
        subtotal += line_total

    base_after_disc = max(0, subtotal - discount_total)
    if tax_mode == "inclusive":
        # Tax is part of price; extract tax portion
        tax_total = round(base_after_disc * tax_rate_pct / (100 + tax_rate_pct))
        total = base_after_disc
    else:
        tax_total = round(base_after_disc * tax_rate_pct / 100)
        total = base_after_disc + tax_total
    return subtotal, discount_total, tax_total, total


def _to_dto(sale: Sale) -> SaleDTO:
    return SaleDTO(
        id=sale.id,
        offline_id=sale.offline_id,
        receipt_no=sale.receipt_no,
        outlet_id=sale.outlet_id,
        shift_id=sale.shift_id,
        customer_id=sale.customer_id,
        cashier_id=sale.cashier_id,
        subtotal=sale.subtotal,
        discount_total=sale.discount_total,
        tax_total=sale.tax_total,
        total=sale.total,
        paid_total=sale.paid_total,
        change_amount=sale.change_amount,
        tax_mode=sale.tax_mode,
        status=sale.status,
        created_at=sale.created_at,
        items=[
            SaleItemDTO(
                id=i.id, product_id=i.product_id, product_name=i.product_name,
                qty=i.qty, unit_price=i.unit_price, discount=i.discount,
                line_total=i.line_total, note=i.note,
            ) for i in sale.items
        ],
        payments=[
            PaymentDTO(
                id=p.id, method=p.method, amount=p.amount,
                reference_no=p.reference_no, qr_content=p.qr_content,
                settlement_status=p.settlement_status, paid_at=p.paid_at,
            ) for p in sale.payments
        ],
    )


class SalesService:
    """Sales service. All money in minor units."""

    def __init__(self, db: Session):
        self.db = db

    def create_sale(self, tenant_id: str, cashier_id: str,
                    body: SaleCreateRequest, idempotency_key: str) -> SaleDTO:
        # 1. Idempotency check
        existing = (
            self.db.query(Sale)
            .filter(Sale.tenant_id == tenant_id, Sale.idempotency_key == idempotency_key)
            .first()
        )
        if existing:
            return _to_dto(existing)

        # 2. Also dedupe by offline_id
        by_offline = (
            self.db.query(Sale)
            .filter(Sale.tenant_id == tenant_id, Sale.offline_id == body.offline_id)
            .first()
        )
        if by_offline:
            return _to_dto(by_offline)

        # 3. Validate shift is open
        shift = self.db.query(Shift).filter(
            Shift.id == body.shift_id, Shift.tenant_id == tenant_id
        ).first()
        if shift is None or shift.status != "open":
            raise errors.bad_request("Shift tidak aktif", "SHIFT_NOT_OPEN")

        # 4. Validate products
        product_ids = [i.product_id for i in body.items]
        if not product_ids:
            raise errors.bad_request("Item kosong", "ITEMS_EMPTY")
        products = (
            self.db.query(Product)
            .filter(Product.tenant_id == tenant_id, Product.id.in_(product_ids), Product.is_active.is_(True))
            .all()
        )
        if len(products) != len(set(product_ids)):
            raise errors.bad_request("Produk tidak valid atau tidak aktif", "PRODUCT_INVALID")
        prod_map = {p.id: p for p in products}
        ordered_products = [prod_map[i.product_id] for i in body.items]

        # 5. Compute totals using server-side prices (use price_at_sale from product)
        tax_rate_pct = int(config_service.get_config(self.db, "tax.ppn_percent", 11))
        subtotal, disc_total, tax_total, total = compute_totals(
            ordered_products, body.items, body.discount_total, body.tax_mode, tax_rate_pct,
        )

        paid_total = sum(p.amount for p in body.payments)
        if paid_total < total:
            raise errors.bad_request(
                f"Pembayaran kurang. Total {total}, dibayar {paid_total}",
                "PAYMENT_INSUFFICIENT",
            )
        change = paid_total - total

        # 6. Generate receipt_no
        today = datetime.now(timezone.utc).strftime("%Y%m%d")
        receipt_no = f"TRX-{today}-{secrets.randbelow(10**6):06d}"

        sale = Sale(
            tenant_id=tenant_id,
            offline_id=body.offline_id,
            idempotency_key=idempotency_key,
            outlet_id=body.outlet_id,
            shift_id=body.shift_id,
            cashier_id=cashier_id,
            customer_id=body.customer_id,
            receipt_no=receipt_no,
            subtotal=subtotal,
            discount_total=disc_total,
            tax_total=tax_total,
            total=total,
            paid_total=paid_total,
            change_amount=change,
            tax_mode=body.tax_mode,
            status="completed",
            notes=body.notes,
        )
        self.db.add(sale)
        self.db.flush()

        for line_in, prod in zip(body.items, ordered_products):
            line_total = prod.price * line_in.qty - line_in.discount
            if line_total < 0:
                line_total = 0
            self.db.add(SaleItem(
                tenant_id=tenant_id,
                sale_id=sale.id,
                product_id=prod.id,
                product_name=prod.name,
                qty=line_in.qty,
                unit_price=prod.price,
                discount=line_in.discount,
                line_total=line_total,
                note=line_in.note,
            ))

        for pay in body.payments:
            settle = "settled" if pay.method == "cash" else "pending"
            self.db.add(Payment(
                tenant_id=tenant_id,
                sale_id=sale.id,
                method=pay.method,
                amount=pay.amount,
                reference_no=pay.reference_no,
                settlement_status=settle,
            ))

        self.db.commit()
        self.db.refresh(sale)
        return _to_dto(sale)

    def get_sale(self, tenant_id: str, sale_id: str) -> SaleDTO:
        sale = self.db.query(Sale).filter(
            Sale.tenant_id == tenant_id, Sale.id == sale_id
        ).first()
        if sale is None:
            raise errors.not_found("Transaksi tidak ditemukan")
        return _to_dto(sale)

    def list_sales(self, tenant_id: str, page: int = 1, per_page: int = 20,
                   outlet_id: Optional[str] = None) -> tuple[List[SaleDTO], int]:
        q = self.db.query(Sale).filter(Sale.tenant_id == tenant_id)
        if outlet_id:
            q = q.filter(Sale.outlet_id == outlet_id)
        total = q.count()
        rows = q.order_by(Sale.created_at.desc()).offset((page - 1) * per_page).limit(per_page).all()
        return [_to_dto(r) for r in rows], total
