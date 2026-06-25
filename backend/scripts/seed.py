"""Idempotent seed: tenant, outlet, JWT keys, integration config, users, products, categories, stocks."""
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from config.database import SessionLocal, engine
from models import Base
from models.tenant import Tenant, Outlet
from models.user_models import User
from models.catalog import Category, Product, Stock
from models.config_models import AppConfig, IntegrationConfig, Credential, JwtKey
from core.security import (
    hash_password, hash_pin, generate_rsa_keypair, encrypt_secret,
)
from core import config_service


def ensure_tables() -> None:
    Base.metadata.create_all(bind=engine)


def upsert_app_config(db: Session, key: str, value: str, value_type: str = "string") -> None:
    row = db.query(AppConfig).filter(
        AppConfig.config_key == key, AppConfig.scope == "global",
        AppConfig.tenant_id.is_(None)
    ).first()
    if row:
        row.config_value = value
        row.value_type = value_type
        row.is_active = True
    else:
        db.add(AppConfig(config_key=key, config_value=value, value_type=value_type,
                          scope="global", is_active=True))
    db.commit()


def ensure_jwt_key(db: Session) -> None:
    active = db.query(JwtKey).filter(JwtKey.status == "active").first()
    if active:
        # Verify the matching credential exists
        cred = db.query(Credential).filter(
            Credential.integration_code == "JWT",
            Credential.secret_name == active.private_key_ref,
            Credential.is_active.is_(True),
        ).first()
        if cred is not None:
            return
        # Otherwise mark old as retiring and create new
        active.status = "retiring"
        db.commit()

    key_id = f"smartpos-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
    public_pem, private_pem = generate_rsa_keypair(2048)
    secret_name = f"{key_id}_private"
    aad = f"JWT:{secret_name}".encode("utf-8")
    blob = encrypt_secret(private_pem, aad)
    db.add(Credential(
        integration_code="JWT",
        secret_name=secret_name,
        secret_ciphertext=blob,
        kms_key_id="local-master",
        alg="AES-256-GCM",
        is_active=True,
    ))
    db.add(JwtKey(
        key_id=key_id,
        alg="RS256",
        public_key_pem=public_pem,
        private_key_ref=secret_name,
        status="active",
        created_at=datetime.now(timezone.utc),
    ))
    db.commit()


def ensure_integrations(db: Session) -> None:
    existing = db.query(IntegrationConfig).filter(
        IntegrationConfig.code == "SNAP_QRIS",
        IntegrationConfig.environment == "sandbox",
    ).first()
    if existing:
        return
    db.add(IntegrationConfig(
        code="SNAP_QRIS",
        display_name="SNAP BI QRIS (sandbox)",
        environment="sandbox",
        base_url="https://api.sandbox.bi.go.id",
        client_id="SMARTPOS-SANDBOX",
        partner_id="SMARTPOS",
        endpoints={
            "token": "/v1.0/access-token/b2b",
            "qr": "/v1.0/qr/qr-mpm-generate",
        },
        enabled=False,
    ))
    db.commit()


def ensure_tenant_outlet(db: Session) -> tuple[str, str]:
    tenant = db.query(Tenant).filter(Tenant.code == "EAZE").first()
    if not tenant:
        tenant = Tenant(name="eAZE Coffee", code="EAZE", tax_npwp="01.234.567.8-901.000")
        db.add(tenant)
        db.commit()
        db.refresh(tenant)

    outlet = db.query(Outlet).filter(
        Outlet.tenant_id == tenant.id, Outlet.code == "EAZE-SENOPATI"
    ).first()
    if not outlet:
        outlet = Outlet(
            tenant_id=tenant.id, name="eAZE Senopati", code="EAZE-SENOPATI",
            address="Jl. Senopati No. 42, Jakarta Selatan",
        )
        db.add(outlet)
        db.commit()
        db.refresh(outlet)
    return tenant.id, outlet.id


def ensure_users(db: Session, tenant_id: str, outlet_id: str) -> None:
    accounts = [
        ("admin", "Admin SmartPOS", "Admin123!", "999999"),
        ("maya", "Maya Kusuma", "Cashier123!", "123456"),
        ("budi", "Budi Cashier", "Cashier123!", "654321"),
    ]
    for username, full_name, password, pin in accounts:
        user = db.query(User).filter(
            User.tenant_id == tenant_id, User.username == username
        ).first()
        if user:
            user.password_hash = hash_password(password)
            user.pin_hash = hash_pin(pin)
            user.full_name = full_name
            user.default_outlet_id = outlet_id
            user.is_active = True
        else:
            db.add(User(
                tenant_id=tenant_id,
                username=username,
                full_name=full_name,
                password_hash=hash_password(password),
                pin_hash=hash_pin(pin),
                default_outlet_id=outlet_id,
                is_active=True,
            ))
        db.commit()


def ensure_catalog(db: Session, tenant_id: str, outlet_id: str) -> None:
    cats = [
        ("KOPI", "Kopi", "coffee", 1),
        ("NON_KOPI", "Non-Kopi", "cup", 2),
        ("TEH", "Teh", "leaf", 3),
        ("MAKANAN", "Makanan", "food", 4),
        ("PASTRY", "Pastry", "croissant", 5),
        ("MERCH", "Merch", "gift", 6),
    ]
    cat_map: dict[str, str] = {}
    for code, name, icon, order in cats:
        row = db.query(Category).filter(
            Category.tenant_id == tenant_id, Category.code == code
        ).first()
        if row:
            cat_map[code] = row.id
            continue
        row = Category(tenant_id=tenant_id, code=code, name=name, icon=icon, sort_order=order)
        db.add(row)
        db.commit()
        db.refresh(row)
        cat_map[code] = row.id

    products = [
        ("SKU-ESP", "8990001", "Espresso", 22000, "KOPI", "☕", False, 50),
        ("SKU-AMR", "8990002", "Americano", 28000, "KOPI", "☕", True, 50),
        ("SKU-LTE", "8990003", "Caffe Latte", 33000, "KOPI", "☕", True, 50),
        ("SKU-CPC", "8990004", "Cappuccino", 33000, "KOPI", "☕", False, 50),
        ("SKU-CRM", "8990005", "Caramel Macchiato", 38000, "KOPI", "☕", True, 50),
        ("SKU-GLA", "8990006", "Kopi Susu Gula Aren", 26000, "KOPI", "☕", True, 80),
        ("SKU-MCH", "8990007", "Mocha", 37000, "KOPI", "☕", False, 30),
        ("SKU-VTN", "8990008", "Vietnam Drip", 29000, "KOPI", "☕", False, 0),  # Habis
        ("SKU-AFG", "8990009", "Affogato", 35000, "NON_KOPI", "🍨", False, 25),
        ("SKU-MTC", "8990010", "Matcha Latte", 35000, "NON_KOPI", "🍵", False, 40),
        ("SKU-CHO", "8990011", "Chocolate", 32000, "NON_KOPI", "🍫", False, 35),
        ("SKU-RDV", "8990012", "Red Velvet", 34000, "NON_KOPI", "🥤", False, 12),
        ("SKU-TRO", "8990013", "Taro Latte", 34000, "NON_KOPI", "🥛", False, 30),
        ("SKU-LMN", "8990014", "Lemon Tea", 24000, "TEH", "🍋", False, 40),
        ("SKU-LYC", "8990015", "Lychee Tea", 27000, "TEH", "🍑", False, 35),
        ("SKU-THA", "8990016", "Thai Tea", 28000, "TEH", "🧋", True, 45),
        ("SKU-EGY", "8990017", "Earl Grey", 26000, "TEH", "🍵", False, 50),
        ("SKU-CRO", "8990018", "Croissant Butter", 25000, "PASTRY", "🥐", False, 18),
        ("SKU-PAU", "8990019", "Pain au Chocolat", 28000, "PASTRY", "🥐", False, 0),  # Habis
        ("SKU-CIN", "8990020", "Cinnamon Roll", 26000, "PASTRY", "🥯", False, 8),
    ]
    for sku, barcode, name, price, cat_code, emoji, best, stock in products:
        prod = db.query(Product).filter(
            Product.tenant_id == tenant_id, Product.sku == sku
        ).first()
        if prod is None:
            prod = Product(
                tenant_id=tenant_id, sku=sku, barcode=barcode, name=name,
                price=price, category_id=cat_map[cat_code], image_emoji=emoji,
                is_best_seller=best, is_active=True,
            )
            db.add(prod)
            db.commit()
            db.refresh(prod)

        stock_row = db.query(Stock).filter(
            Stock.product_id == prod.id, Stock.outlet_id == outlet_id
        ).first()
        if stock_row is None:
            db.add(Stock(
                tenant_id=tenant_id, product_id=prod.id, outlet_id=outlet_id,
                on_hand=stock, available=stock,
            ))
            db.commit()


def run() -> None:
    ensure_tables()
    db = SessionLocal()
    try:
        upsert_app_config(db, "auth.access_ttl_seconds", "900", "int")
        upsert_app_config(db, "auth.refresh_ttl_days", "14", "int")
        upsert_app_config(db, "auth.algorithm", "RS256", "string")
        upsert_app_config(db, "tax.ppn_percent", "11", "int")
        upsert_app_config(db, "money.minor_units", "true", "bool")
        upsert_app_config(db, "receipt.footer", "Terima kasih! 🙏", "string")
        ensure_jwt_key(db)
        ensure_integrations(db)
        tenant_id, outlet_id = ensure_tenant_outlet(db)
        ensure_users(db, tenant_id, outlet_id)
        ensure_catalog(db, tenant_id, outlet_id)
        config_service.cache_reload()
        print("Seed completed successfully")
    finally:
        db.close()


if __name__ == "__main__":
    run()
