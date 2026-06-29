# SmartPOS — POS for F&B (Indonesia)

POS kasir mobile + backend untuk merchant Indonesia (F&B). Stack: PostgreSQL + FastAPI + Expo RN + TS.

## Architecture
- **Backend**: FastAPI (Handler→Service→Repository), SQLAlchemy ORM, PostgreSQL 15 (running under supervisor).
- **Config from DB**: `app_config`, `integration_config`, `credential` (AES-256-GCM ciphertext), `jwt_key` (RS256).
- **Auth**: Username/password + 6-digit PIN. JWT RS256 with key rotation via `kid`. Refresh-token rotation + reuse detection. Argon2id hashing.
- **Mobile**: Expo RN + TypeScript, expo-router bottom tabs (Kasir / Beranda / Riwayat / Shift). expo-print + expo-sharing wired for receipts.

## In Scope (MVP)
- Auth: password login, PIN verify (Maya/Budi/Admin), refresh rotation, logout, device register, `/me`
- Catalog: 20 produk seed (Kopi/Non-Kopi/Teh/Pastry), 6 kategori
- Sales: cart, hold/resume, PPN 11% exclusive, X-Request-Id idempotency
- **Pembayaran: Tunai, QRIS (stub backend), Split with cash / qris / transfer / e-wallet**
- Shift: open / close (variance auto-computed), cash in/out
- **Receipt: HTML formatted, expo-print (native print sheet) + expo-sharing (PDF share); web fallback = window.print() + Blob download**
- Dashboard: today sales, growth vs yesterday, shift status, sync queue, top 5 products (single-line names, ellipsis on overflow)
- History: list with detail
- Envelope response per spec

## What's Been Implemented
- **2026-06-25** — MVP backend + frontend (iteration_1: 28/28 pytest, ~85% frontend). Found: dashboard text wrap + payment-confirm-btn below-fold.
- **2026-06-29** — Iteration_3 + iteration_4 polish:
  - PaymentSheet redesigned with **sticky footer** so Konfirmasi Pembayaran is reachable at 1024×768 without scrolling.
  - Split payment now supports **Tunai / QRIS / Transfer Bank / E-Wallet** via per-method chips + reference inputs.
  - Receipt **print** (expo-print) + **share** (expo-sharing) wired with web fallbacks (window.print + Blob download). HTML formatted struk with shop header, items, totals, payments, change.
  - Dashboard top-products names now render single-line with ellipsis.
  - signOut no longer wipes the cached user → post-logout reload now pivots to **PIN keypad with Maya Kusuma** (separated `clearTokens` from `forgetAccount`).
  - Added `data-testid=receipt-no` on the receipt modal.

## Verified Test Results (iteration_4)
- Backend: **28/28 pytest pass** (iteration_3 confirmed).
- Frontend: **100% retest** at 1024×768 (PIN flow, wrong-PIN, password escape hatch, split payment 3-way, sticky confirm, receipt-print + receipt-share toasts, dashboard top-products single line, post-logout PIN pivot).

## Out of Scope (MVP)
- Mobile SQLite offline queue (in-memory provisional; sync push API tested)
- EDC kartu, non-QRIS e-wallet native integration
- Voucher / promotions
- Advanced analytics
- In-app admin config UI

## Demo Accounts
See `/app/memory/test_credentials.md`.

## Known Stubs
- **QRIS via SNAP**: returns deterministic mock `qr_content` + `reference_no`. Real SNAP credential path ready but disabled (`integration_config.enabled = false`).
- **Transfer / E-Wallet split methods**: free-text reference input; no native gateway hook yet (manual confirmation by cashier).

## Backlog (P1/P2)
- P1: Add `tabBarTestID` to bottom-tab items for selector-based navigation in tests.
- P1: Verify / replace login-screen brand mark (currently a `Z` glyph).
- P2: Native QRIS gateway integration (SNAP credentials in admin UI).
- P2: Offline SQLite queue for sales when API is unreachable.
- P2: Refund / void flow with PIN authorization.
