"""QRIS SNAP admin integration tests + cashier QRIS payment regression."""
import uuid
import pytest
import requests


PEM_SAMPLE = (
    "-----BEGIN PRIVATE KEY-----\n"
    "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQDummyKeyContents"
    "ForUnitTestOnlyDoNotUseInProduction1234567890abcdefghijklmnopqr\n"
    "-----END PRIVATE KEY-----"
)


@pytest.fixture(scope="module")
def admin_headers(http, api_base):
    r = http.post(f"{api_base}/auth/login", json={
        "username": "admin", "password": "Admin123!",
        "device_uid": f"admin-qris-{uuid.uuid4()}",
    })
    assert r.status_code == 200, r.text
    tk = r.json()["data"]["tokens"]["access_token"]
    return {"Authorization": f"Bearer {tk}", "Content-Type": "application/json"}


class TestQrisAdmin:
    def test_a_non_admin_forbidden(self, http, api_base, auth_headers):
        # auth_headers is maya (cashier) per conftest
        r = http.get(f"{api_base}/admin/integrations/qris", headers=auth_headers)
        assert r.status_code == 403, r.text
        body = r.json()
        assert body["success"] is False
        assert body["error"]["code"] == "ADMIN_REQUIRED", body

    def test_b_get_status_initial(self, http, api_base, admin_headers):
        # First disable any leftover state from previous iterations
        http.post(f"{api_base}/admin/integrations/qris/toggle",
                  json={"enabled": False}, headers=admin_headers)
        r = http.get(f"{api_base}/admin/integrations/qris", headers=admin_headers)
        assert r.status_code == 200, r.text
        d = r.json()["data"]
        assert d["code"] == "SNAP_QRIS"
        assert d["enabled"] is False
        # Note: has_* may be True if previous test loaded creds; we don't assert here strictly

    def test_c_post_credentials_invalid_pem(self, http, api_base, admin_headers):
        r = http.post(f"{api_base}/admin/integrations/qris/credentials",
                      json={
                          "base_url": "https://snap.example.com",
                          "client_id": "client-001",
                          "client_secret": "super-secret-value",
                          # ≥64 chars so Pydantic min_length passes, then PEM-shape validator fires
                          "private_key_pem": "this is definitely not a pem encoded private key but it is long enough okay",
                          "partner_id": "PARTNER",
                          "channel_id": "CHAN",
                          "merchant_id": "M0001",
                          "environment": "sandbox",
                          "enabled": True,
                      }, headers=admin_headers)
        assert r.status_code == 400, r.text
        body = r.json()
        assert body["success"] is False
        assert body["error"]["code"] == "PRIVATE_KEY_INVALID", body

    def test_d_post_credentials_success(self, http, api_base, admin_headers):
        r = http.post(f"{api_base}/admin/integrations/qris/credentials",
                      json={
                          "base_url": "https://snap.example.com",
                          "client_id": "client-001",
                          "client_secret": "super-secret-value",
                          "private_key_pem": PEM_SAMPLE,
                          "partner_id": "PARTNER",
                          "channel_id": "CHAN",
                          "merchant_id": "M0001",
                          "environment": "sandbox",
                          "enabled": True,
                      }, headers=admin_headers)
        assert r.status_code == 200, r.text
        d = r.json()["data"]
        assert d["enabled"] is True
        assert d["has_client_secret"] is True
        assert d["has_private_key"] is True
        # Never plaintext
        body_text = r.text
        assert "super-secret-value" not in body_text
        assert "BEGIN PRIVATE KEY" not in body_text

    def test_e_test_endpoint_snap_channel(self, http, api_base, admin_headers):
        r = http.post(f"{api_base}/admin/integrations/qris/test", headers=admin_headers)
        assert r.status_code == 200, r.text
        d = r.json()["data"]
        assert d["channel"] == "snap", d
        assert d["integration_enabled"] is True
        assert d["reference_no"]

    def test_f_cashier_qris_uses_snap(self, http, api_base, auth_headers):
        r = http.post(f"{api_base}/payments/qris", json={"amount": 15000},
                      headers=auth_headers)
        assert r.status_code == 200, r.text
        d = r.json()["data"]
        assert d["reference_no"]
        assert d["channel"] == "snap", d

    def test_g_toggle_disable(self, http, api_base, admin_headers):
        r = http.post(f"{api_base}/admin/integrations/qris/toggle",
                      json={"enabled": False}, headers=admin_headers)
        assert r.status_code == 200, r.text
        d = r.json()["data"]
        assert d["enabled"] is False
        # subsequent GET reflects same state
        g = http.get(f"{api_base}/admin/integrations/qris", headers=admin_headers)
        assert g.json()["data"]["enabled"] is False

    def test_h_cashier_qris_falls_back_to_sandbox(self, http, api_base, auth_headers):
        r = http.post(f"{api_base}/payments/qris", json={"amount": 15000},
                      headers=auth_headers)
        assert r.status_code == 200, r.text
        d = r.json()["data"]
        assert d["reference_no"]
        assert d["channel"] == "sandbox", d
