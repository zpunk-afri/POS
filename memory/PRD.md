# SmartPOS — POS for F&B (Indonesia)

POS kasir mobile + backend untuk merchant Indonesia (F&B). Stack: PostgreSQL + FastAPI + Expo RN + TS.

## Architecture
- **Backend**: FastAPI (Handler→Service→Repository), SQLAlchemy ORM, PostgreSQL 15 (running under supervisor).
- **Config from DB**: `app_config`, `integration_config`, `credential` (AES-256-GCM ciphertext, AAD = `integration_code:secret_name`), `jwt_key` (RS256).
- **Auth**: Username/password + 6-digit PIN. JWT RS256 with `kid`. Refresh-token rotation + reuse detection. Argon2id hashing.
- **Mobile**: Expo RN + TypeScript, expo-router bottom tabs (Kasir / Beranda / Riwayat / Shift). expo-print + expo-sharing for receipts. AsyncStorage-backed offline queue (SQLite under the hood on native).

## In Scope (MVP)
- Auth: password login, PIN verify (Maya/Budi/Admin), refresh rotation, logout, device register, `/me`
- Catalog: 20 produk seed, 6 kategori
- Sales: cart, hold/resume, PPN 11% exclusive, X-Request-Id idempotency
- Pembayaran: Tunai, QRIS (SNAP w/ admin-loaded credentials), Split with cash / qris / transfer / e-wallet
- Shift: open / close (variance auto-computed), cash in/out
- Receipt: HTML formatted, expo-print + expo-sharing; web fallback = window.print + Blob download
- Dashboard: today sales, growth vs yesterday, shift status, sync queue, top 5 products (single-line names)
- History: list with detail
- **Admin: POST /api/admin/integrations/qris/credentials (encrypted at rest), toggle, test endpoint**
- **Offline queue: durable AsyncStorage backend (sqlite-backed on native); /sync/push idempotent drain; sticky banner + manual Sync button**

## What's Been Implemented
- **2026-06-25** — MVP backend + frontend (iteration_1: 28/28 pytest).
- **2026-06-29** — Iteration_3 + iteration_4: sticky payment footer, split QRIS/transfer/e-wallet, receipt print/share wired, dashboard fix, signOut keeps cached user.
- **2026-06-29 (this session)** — Iteration_5 + iteration_6:
  - **Bottom tabs**: `tab-kasir / tab-dashboard / tab-history / tab-shift` exposed via `tabBarButtonTestID`.
  - **QRIS admin**: `routers/admin_router.py` with `require_admin` (admin username gate), endpoints GET / POST credentials / toggle / test. Credentials encrypted via AES-256-GCM with AAD. `_upsert_credential` purges prior inactive rows before deactivate-then-insert (fix for `uq_credential_active` 4-column constraint).
  - **PaymentService.create_qris** picks `channel: 'snap'` when integration enabled + creds present; otherwise `channel: 'sandbox'`.
  - **Offline queue**: `src/utils/offline-queue.ts` — `enqueueSale / pendingSalesCount / flushOfflineQueue / isNetworkError`. Sales screen: 30s auto-flush interval, sticky banner with manual Sync, synthesizes `OFFLINE-<id>` receipt locally so the kasir can still hand a struk.

## Verified Test Results
- **Backend**: 36/36 pytest pass (28 legacy + 8 new QRIS-admin).
- **Frontend (iteration_5)**: 100% on tab-testIDs and offline-banner injection path. Real-network-block end-to-end was not driven due to add-to-cart options-modal needing a quick-add testID (deferred to backlog).

## Out of Scope (MVP)
- Real PJP SNAP HTTP call (current impl is deterministic adapter; credential pipeline is real)
- Voucher / promotions
- Advanced analytics
- In-app admin config UI (only backend endpoint shipped)

## Demo Accounts
See `/app/memory/test_credentials.md`.

## Known Stubs / Caveats
- **QRIS SNAP HTTP**: adapter is deterministic-mock; swap `_snap_call` with real `httpx.AsyncClient` against PJP host once production creds loaded.
- **Transfer / E-Wallet**: cashier-confirmed free-text reference; no gateway hook.
- **Offline queue durability**: backed by `@react-native-async-storage/async-storage` (SQLite on native, localStorage on web). For a raw expo-sqlite schema with per-attempt query indices, see backlog.

## Backlog (P1/P2)
- P1: add `data-testid="product-card-quickadd-<sku>"` on options-required products so e2e can drive add-to-cart without the options modal (improves CI coverage of the offline-queue real path).
- P2: real PJP SNAP B2B token + QR MPM Generate via httpx (BCA / BRI / BNI / Mandiri sandbox).
- P2: Postgres PARTIAL UNIQUE INDEX on `credential(tenant_id, integration_code, secret_name) WHERE is_active=true` to replace the workaround in `_upsert_credential`.
- P2: refund / void with PIN authorization.
- P2: in-app admin UI for integration credentials (currently API-only).
