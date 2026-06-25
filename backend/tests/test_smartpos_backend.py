"""Comprehensive SmartPOS backend test suite (pytest)."""
import uuid
import time
import pytest
import requests

# ---------- Health ----------
class TestHealth:
    def test_health_ok(self, http, api_base):
        r = http.get(f"{api_base}/health")
        assert r.status_code == 200
        body = r.json()
        assert body["success"] is True
        assert body["data"]["status"] == "ok"


# ---------- Auth ----------
class TestAuth:
    def test_login_success(self, cashier_login):
        assert "user" in cashier_login
        assert "tokens" in cashier_login
        assert cashier_login["user"]["username"] == "maya"
        assert cashier_login["user"]["has_pin"] is True
        assert cashier_login["tokens"]["access_token"]
        assert cashier_login["tokens"]["refresh_token"]

    def test_login_wrong_password_envelope(self, http, api_base):
        r = http.post(f"{api_base}/auth/login", json={
            "username": "maya", "password": "wrong-password"
        })
        assert r.status_code in (400, 401)
        body = r.json()
        assert body["success"] is False
        assert "error" in body
        assert "code" in body["error"]

    def test_login_missing_field_envelope(self, http, api_base):
        r = http.post(f"{api_base}/auth/login", json={"username": "maya"})
        assert r.status_code in (400, 422)
        body = r.json()
        assert body["success"] is False
        assert "error" in body

    def test_pin_verify_success(self, http, api_base, cashier_login):
        r = http.post(f"{api_base}/auth/pin/verify", json={
            "user_id": cashier_login["user"]["id"],
            "pin": "123456",
        })
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["success"] is True
        assert body["data"]["tokens"]["access_token"]

    def test_pin_verify_wrong_pin(self, http, api_base, cashier_login):
        r = http.post(f"{api_base}/auth/pin/verify", json={
            "user_id": cashier_login["user"]["id"],
            "pin": "000000",
        })
        assert r.status_code in (400, 401)
        assert r.json()["success"] is False

    def test_me_requires_auth(self, http, api_base):
        r = http.get(f"{api_base}/auth/me")
        assert r.status_code == 401

    def test_me_with_token(self, http, api_base, auth_headers):
        r = http.get(f"{api_base}/auth/me", headers=auth_headers)
        assert r.status_code == 200
        assert r.json()["data"]["username"] == "maya"


class TestRefreshRotation:
    def test_refresh_rotates_and_reuse_detected(self, http, api_base):
        """Get a fresh login, rotate once, then reuse old refresh → REFRESH_REUSED."""
        login = http.post(f"{api_base}/auth/login", json={
            "username": "budi", "password": "Cashier123!",
            "device_uid": f"reuse-{uuid.uuid4()}",
        })
        assert login.status_code == 200
        tokens = login.json()["data"]["tokens"]
        old_refresh = tokens["refresh_token"]

        r1 = http.post(f"{api_base}/auth/refresh", json={"refresh_token": old_refresh})
        assert r1.status_code == 200, r1.text
        new_tokens = r1.json()["data"]
        assert new_tokens["refresh_token"] != old_refresh
        assert new_tokens["access_token"] != tokens["access_token"]

        # Reuse the OLD refresh → must fail with REFRESH_REUSED
        r2 = http.post(f"{api_base}/auth/refresh", json={"refresh_token": old_refresh})
        assert r2.status_code in (400, 401)
        body = r2.json()
        assert body["success"] is False
        # Backend should emit REFRESH_REUSED code
        assert body["error"].get("code") == "REFRESH_REUSED", body


class TestLogoutBlacklist:
    def test_logout_then_me_returns_auth_revoked(self, http, api_base):
        login = http.post(f"{api_base}/auth/login", json={
            "username": "admin", "password": "Admin123!",
            "device_uid": f"logout-{uuid.uuid4()}",
        })
        assert login.status_code == 200, login.text
        tokens = login.json()["data"]["tokens"]
        headers = {"Authorization": f"Bearer {tokens['access_token']}"}

        r = http.post(f"{api_base}/auth/logout",
                      json={"refresh_token": tokens["refresh_token"]},
                      headers=headers)
        assert r.status_code == 200

        me = http.get(f"{api_base}/auth/me", headers=headers)
        assert me.status_code == 401
        body = me.json()
        assert body["success"] is False
        assert body["error"].get("code") == "AUTH_REVOKED", body


# ---------- Catalog ----------
class TestCatalog:
    def test_products_requires_auth(self, http, api_base):
        r = http.get(f"{api_base}/products")
        assert r.status_code == 401

    def test_products_list(self, http, api_base, auth_headers):
        r = http.get(f"{api_base}/products?per_page=200", headers=auth_headers)
        assert r.status_code == 200
        body = r.json()
        assert body["success"] is True
        items = body["data"]
        assert isinstance(items, list)
        assert len(items) == 20, f"expected 20 products, got {len(items)}"
        assert "stock_available" in items[0]
        # meta envelope
        assert body["meta"]["total"] == 20

    def test_products_search(self, http, api_base, auth_headers):
        r = http.get(f"{api_base}/products?q=Americano", headers=auth_headers)
        assert r.status_code == 200
        items = r.json()["data"]
        assert len(items) >= 1
        assert any("americano" in p["name"].lower() for p in items)

    def test_products_barcode(self, http, api_base, auth_headers):
        # Use a known seeded barcode prefix
        r = http.get(f"{api_base}/products?q=Americano", headers=auth_headers)
        bc = next((p["barcode"] for p in r.json()["data"] if p.get("barcode")), None)
        if not bc:
            pytest.skip("no barcoded product in seed")
        r2 = http.get(f"{api_base}/products?barcode={bc}", headers=auth_headers)
        assert r2.status_code == 200
        items = r2.json()["data"]
        assert len(items) == 1
        assert items[0]["barcode"] == bc

    def test_categories(self, http, api_base, auth_headers):
        r = http.get(f"{api_base}/categories", headers=auth_headers)
        assert r.status_code == 200
        cats = r.json()["data"]
        assert len(cats) == 6, f"expected 6 categories, got {len(cats)}"


# ---------- Shift ----------
class TestShift:
    def test_open_shift_idempotent(self, http, api_base, auth_headers, outlet_id):
        r1 = http.post(f"{api_base}/sales/shifts/open",
                       json={"outlet_id": outlet_id, "opening_float": 500000},
                       headers=auth_headers)
        assert r1.status_code == 200
        s1 = r1.json()["data"]
        r2 = http.post(f"{api_base}/sales/shifts/open",
                       json={"outlet_id": outlet_id, "opening_float": 500000},
                       headers=auth_headers)
        assert r2.status_code == 200
        s2 = r2.json()["data"]
        assert s1["id"] == s2["id"], "open_shift must return SAME shift if already open"
        assert s1["status"] == "open"


# ---------- Sales ----------
def _build_sale_payload(products, shift, outlet_id, payments_total=None):
    items = [
        {"product_id": products[0]["id"], "qty": 2,
         "unit_price": products[0]["price"], "discount": 0},
        {"product_id": products[1]["id"], "qty": 1,
         "unit_price": products[1]["price"], "discount": 0},
    ]
    subtotal = sum(it["qty"] * it["unit_price"] for it in items)
    tax = round(subtotal * 0.11)
    total = subtotal + tax
    pay_amount = payments_total if payments_total is not None else total + 5000
    return items, subtotal, tax, total, {
        "offline_id": str(uuid.uuid4()),
        "outlet_id": outlet_id,
        "shift_id": shift["id"],
        "items": items,
        "discount_total": 0,
        "tax_mode": "exclusive",
        "payments": [{"method": "cash", "amount": pay_amount}],
    }


class TestSalesTransaction:
    def test_idempotent_create_and_replay(self, http, api_base, auth_headers,
                                           outlet_id, open_shift):
        products = http.get(f"{api_base}/products?per_page=5",
                            headers=auth_headers).json()["data"]
        items, subtotal, tax, total, body = _build_sale_payload(
            products, open_shift, outlet_id
        )
        req_id = str(uuid.uuid4())
        headers = {**auth_headers, "X-Request-Id": req_id}
        r1 = http.post(f"{api_base}/sales/transactions", json=body, headers=headers)
        assert r1.status_code == 200, r1.text
        sale1 = r1.json()["data"]
        assert sale1["subtotal"] == subtotal
        assert sale1["tax_total"] == tax
        assert sale1["total"] == total
        assert sale1["change_amount"] == 5000
        assert sale1["receipt_no"]
        assert sale1["paid_total"] == total + 5000

        # Replay with SAME X-Request-Id → SAME sale
        r2 = http.post(f"{api_base}/sales/transactions", json=body, headers=headers)
        assert r2.status_code == 200
        sale2 = r2.json()["data"]
        assert sale2["id"] == sale1["id"], "idempotent replay must return same sale"
        assert sale2["receipt_no"] == sale1["receipt_no"]

    def test_offline_id_unique(self, http, api_base, auth_headers,
                                outlet_id, open_shift):
        products = http.get(f"{api_base}/products?per_page=5",
                            headers=auth_headers).json()["data"]
        _, _, _, _, body = _build_sale_payload(products, open_shift, outlet_id)
        h1 = {**auth_headers, "X-Request-Id": str(uuid.uuid4())}
        r1 = http.post(f"{api_base}/sales/transactions", json=body, headers=h1)
        assert r1.status_code == 200
        # Same offline_id but different X-Request-Id → must NOT duplicate
        h2 = {**auth_headers, "X-Request-Id": str(uuid.uuid4())}
        r2 = http.post(f"{api_base}/sales/transactions", json=body, headers=h2)
        # Acceptable behaviors: return same sale (idempotent on offline_id) OR 400 conflict
        if r2.status_code == 200:
            assert r2.json()["data"]["id"] == r1.json()["data"]["id"]
        else:
            assert r2.status_code in (400, 409)
            assert r2.json()["success"] is False

    def test_missing_request_id(self, http, api_base, auth_headers,
                                 outlet_id, open_shift):
        products = http.get(f"{api_base}/products?per_page=5",
                            headers=auth_headers).json()["data"]
        _, _, _, _, body = _build_sale_payload(products, open_shift, outlet_id)
        r = http.post(f"{api_base}/sales/transactions", json=body, headers=auth_headers)
        assert r.status_code == 400
        assert r.json()["error"]["code"] == "IDEMPOTENCY_REQUIRED"

    def test_payment_insufficient(self, http, api_base, auth_headers,
                                   outlet_id, open_shift):
        products = http.get(f"{api_base}/products?per_page=5",
                            headers=auth_headers).json()["data"]
        _, _, _, total, body = _build_sale_payload(
            products, open_shift, outlet_id, payments_total=100
        )
        h = {**auth_headers, "X-Request-Id": str(uuid.uuid4())}
        r = http.post(f"{api_base}/sales/transactions", json=body, headers=h)
        assert r.status_code == 400
        assert r.json()["error"]["code"] == "PAYMENT_INSUFFICIENT", r.json()

    def test_shift_not_open(self, http, api_base, auth_headers,
                             outlet_id, open_shift):
        products = http.get(f"{api_base}/products?per_page=5",
                            headers=auth_headers).json()["data"]
        _, _, _, _, body = _build_sale_payload(products, open_shift, outlet_id)
        body["shift_id"] = str(uuid.uuid4())  # bogus
        h = {**auth_headers, "X-Request-Id": str(uuid.uuid4())}
        r = http.post(f"{api_base}/sales/transactions", json=body, headers=h)
        assert r.status_code == 400
        assert r.json()["error"]["code"] == "SHIFT_NOT_OPEN", r.json()


class TestSalesList:
    def test_list_and_get(self, http, api_base, auth_headers):
        r = http.get(f"{api_base}/sales/transactions?page=1&per_page=10",
                     headers=auth_headers)
        assert r.status_code == 200
        body = r.json()
        assert "data" in body and "meta" in body
        rows = body["data"]
        if rows:
            sid = rows[0]["id"]
            r2 = http.get(f"{api_base}/sales/transactions/{sid}", headers=auth_headers)
            assert r2.status_code == 200
            assert r2.json()["data"]["id"] == sid


# ---------- QRIS ----------
class TestQris:
    def test_qris_stub(self, http, api_base, auth_headers):
        r = http.post(f"{api_base}/payments/qris", json={"amount": 25000},
                      headers=auth_headers)
        assert r.status_code == 200, r.text
        d = r.json()["data"]
        assert d.get("qr_content")
        assert d.get("reference_no")


# ---------- Sync push ----------
class TestSyncPush:
    def test_sync_push_items(self, http, api_base, auth_headers,
                              outlet_id, open_shift):
        products = http.get(f"{api_base}/products?per_page=5",
                            headers=auth_headers).json()["data"]
        offline_id = str(uuid.uuid4())
        item_id = str(uuid.uuid4())
        items = [{
            "id": item_id,
            "entity_type": "transaction",
            "seq_no": 1,
            "payload": {
                "offline_id": offline_id,
                "outlet_id": outlet_id,
                "shift_id": open_shift["id"],
                "items": [{"product_id": products[0]["id"], "qty": 1,
                           "unit_price": products[0]["price"], "discount": 0}],
                "discount_total": 0,
                "tax_mode": "exclusive",
                "payments": [{"method": "cash",
                              "amount": products[0]["price"] * 2}],
            }
        }]
        r = http.post(f"{api_base}/sync/push", json={"items": items},
                      headers=auth_headers)
        assert r.status_code == 200, r.text
        results = r.json()["data"]["results"]
        assert len(results) == 1
        assert results[0]["status"] in ("synced", "duplicate")
        # replay → duplicate
        r2 = http.post(f"{api_base}/sync/push", json={"items": items},
                       headers=auth_headers)
        assert r2.status_code == 200
        assert r2.json()["data"]["results"][0]["status"] == "duplicate"


# ---------- Shift close + variance ----------
class TestShiftClose:
    def test_close_with_variance(self, http, api_base, outlet_id):
        # Use a fresh user to keep cashier_login session shift intact
        login = http.post(f"{api_base}/auth/login", json={
            "username": "budi", "password": "Cashier123!",
            "device_uid": f"close-{uuid.uuid4()}",
        })
        assert login.status_code == 200
        tk = login.json()["data"]["tokens"]["access_token"]
        h = {"Authorization": f"Bearer {tk}", "Content-Type": "application/json"}
        opening = 200000
        r1 = http.post(f"{api_base}/sales/shifts/open",
                       json={"outlet_id": outlet_id, "opening_float": opening},
                       headers=h)
        assert r1.status_code == 200
        shift = r1.json()["data"]
        # expected with no cash movements & no sales == opening_float
        counted = opening + 1000  # +1000 variance
        r2 = http.post(f"{api_base}/sales/shifts/{shift['id']}/close",
                       json={"counted": counted}, headers=h)
        assert r2.status_code == 200, r2.text
        closed = r2.json()["data"]
        assert closed["status"] == "closed"
        assert closed["counted"] == counted
        assert closed["variance"] == counted - closed["expected"]


# ---------- Dashboard ----------
class TestDashboard:
    def test_summary(self, http, api_base, auth_headers):
        r = http.get(f"{api_base}/reports/sales/summary", headers=auth_headers)
        assert r.status_code == 200, r.text
        d = r.json()["data"]
        # Accept either spec name `count` or implementation name `sales_today_count`
        assert "sales_today_total" in d
        assert ("count" in d) or ("sales_today_count" in d), \
            f"missing count/sales_today_count, got {list(d.keys())}"
        for k in ("growth_percent", "top_products"):
            assert k in d, f"missing key {k}"
        assert isinstance(d["top_products"], list)


# ---------- Envelope shape ----------
class TestEnvelope:
    def test_success_envelope(self, http, api_base, auth_headers):
        r = http.get(f"{api_base}/categories", headers=auth_headers)
        body = r.json()
        for k in ("success", "data", "message", "request_id"):
            assert k in body, f"missing envelope key {k}"
        assert body["success"] is True

    def test_error_envelope(self, http, api_base):
        r = http.post(f"{api_base}/auth/login", json={
            "username": "ghost", "password": "x"
        })
        body = r.json()
        assert body["success"] is False
        assert "error" in body
        for k in ("code", "message"):
            assert k in body["error"], f"missing error key {k}"
