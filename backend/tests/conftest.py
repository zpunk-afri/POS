"""Shared fixtures for SmartPOS backend tests."""
import os
import uuid
import requests
import pytest

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL", "").rstrip("/")
if not BASE_URL:
    # Fall back to frontend env file (so tests still run inside container)
    with open("/app/frontend/.env") as fh:
        for line in fh:
            if line.startswith("EXPO_PUBLIC_BACKEND_URL="):
                BASE_URL = line.split("=", 1)[1].strip().strip('"').rstrip("/")

API = f"{BASE_URL}/api"


@pytest.fixture(scope="session")
def api_base():
    return API


@pytest.fixture(scope="session")
def http():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


@pytest.fixture(scope="session")
def cashier_login(http):
    """Login as Maya cashier (returns dict with user, tokens)."""
    r = http.post(f"{API}/auth/login", json={
        "username": "maya",
        "password": "Cashier123!",
        "device_uid": f"test-device-{uuid.uuid4()}",
        "device_label": "pytest",
    })
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["success"] is True
    return body["data"]


@pytest.fixture(scope="session")
def access_token(cashier_login):
    return cashier_login["tokens"]["access_token"]


@pytest.fixture(scope="session")
def auth_headers(access_token):
    return {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"}


@pytest.fixture(scope="session")
def outlet_id(cashier_login):
    return cashier_login["user"].get("outlet_id")


@pytest.fixture(scope="session")
def open_shift(http, auth_headers, outlet_id):
    """Ensure there is an open shift for the cashier."""
    r = http.post(f"{API}/sales/shifts/open",
                  json={"outlet_id": outlet_id, "opening_float": 500000},
                  headers=auth_headers)
    assert r.status_code == 200, r.text
    return r.json()["data"]
