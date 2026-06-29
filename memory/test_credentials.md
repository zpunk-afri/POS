# SmartPOS Test Credentials

## Demo Accounts (seeded by `backend/scripts/seed.py`)

| Username | Password      | PIN    | Role     | Outlet           |
|----------|---------------|--------|----------|------------------|
| maya     | Cashier123!   | 123456 | Kasir    | eAZE Senopati    |
| budi     | Cashier123!   | 234567 | Kasir    | eAZE Senopati    |
| admin    | Admin123!     | 999999 | Admin    | eAZE Senopati    |

## URLs
- Frontend (Expo Web): `http://localhost:3000` (or `EXPO_PUBLIC_BACKEND_URL` for production)
- Backend API: `${EXPO_PUBLIC_BACKEND_URL}/api`

## DB
PostgreSQL 15 (local), DB `smartpos`, user `smartpos`/`smartpos`.

## Notes
- The login screen auto-pivots to PIN mode when a cached user with `has_pin=true` exists. First boot shows password login.
- Use the demo block in the login form for credentials reference.
