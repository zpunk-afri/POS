# SmartPOS — MVP PRD

POS kasir mobile + backend untuk merchant Indonesia (F&B). Mengikuti spesifikasi prompt user dengan stack PostgreSQL + FastAPI + Expo RN + TS.

## Architecture
- **Backend**: FastAPI dengan struktur berlapis Handler→Service→Repository, SQLAlchemy ORM, PostgreSQL. Dependency injection via `Depends()`.
- **Database**: PostgreSQL 15. Tables auto-created via `Base.metadata.create_all` (Alembic-ready, not run for MVP).
- **Config dari DB**: `app_config`, `integration_config`, `credential` (AES-256-GCM ciphertext), `jwt_key` (RS256 active). `ConfigService` di `core/config_service.py` dengan in-memory cache (Redis-ready).
- **Auth**: Username/password + 6-digit PIN. JWT RS256 dengan rotasi via `kid`. Refresh tokens hashed at-rest dengan rotation + reuse detection. Argon2id password & PIN hashing.
- **Mobile**: Expo RN + TS, expo-router bottom tabs (Kasir / Beranda / Riwayat / Shift). Tema Light & Dark sesuai eAZE design tokens. Secure store untuk tokens.

## In Scope (MVP)
- Auth: login password, PIN verify, refresh rotation, logout, device register, `/me`
- Catalog: 20 produk seed (Kopi/Non-Kopi/Teh/Pastry), 6 kategori, badge Best/Habis, stok per outlet
- Sales: cart (qty/diskon), Tahan/Resume, transaksi idempotent via `X-Request-Id`, totals (PPN 11% exclusive), validasi shift terbuka
- Pembayaran: Tunai, QRIS (stub backend dengan integrasi SNAP siap), Split
- Shift: buka, tutup (hitung varian otomatis dari cash payments + cash movements), cash in/out
- Receipt: preview thermal style, modal aksi (cetak/share/transaksi baru)
- Dashboard: penjualan hari ini, growth vs kemarin, shift status, sync queue, top 5 produk
- History: list transaksi dengan detail
- Envelope response sesuai §2 spec

## Out of Scope (MVP)
- Mobile SQLite offline queue (in-memory provisional, push API tersedia)
- EDC kartu, e-wallet non-QRIS
- Voucher/promosi kompleks
- Reporting analitik lanjutan
- Admin config UI di mobile (endpoint backend tersedia, audit log table siap)

## Security Highlights
- Argon2id password hash (memory_cost 47104, time_cost 3)
- AES-256-GCM envelope encryption (12-byte nonce per secret, AAD = `integration_code:secret_name`)
- JWT RS256, kid header → DB-resolved public key, private key ENCRYPTED via Credential table
- Refresh token: SHA-256 hashed at rest, family-based rotation + reuse detection (revoke all family on replay)
- Mobile NEVER touches signing keys, SNAP signing, or secrets — `/api/auth/*` only

## Demo Accounts
See `/app/memory/test_credentials.md`

## Known Stubs
- **QRIS via SNAP**: returns deterministic mock `qr_content` + `reference_no`. Real SNAP B2B token + QR MPM Generate code path ready (config + secret resolver works) — integration disabled by default (`integration_config.enabled = false`). Real PJP credentials would need to be loaded via admin endpoint.
- Receipt cetak (PrinterService) — UI buttons present; native print not wired.
