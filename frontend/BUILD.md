# Build APK eAZE POS untuk Tablet Android

Panduan singkat menghasilkan **eaze-pos.apk** yang bisa langsung di-install ke tablet Android (tanpa Play Store). Memakai layanan **EAS Build** (cloud build by Expo) — kamu tidak perlu Android Studio di laptop.

---

## 0. Prasyarat

- Akun Expo gratis: <https://expo.dev/signup>
- Node.js 18+ dan `yarn` (sudah terpasang di project ini).
- Backend production sudah ter-deploy & publik (HTTPS). Catat URL-nya — mis. `https://api.eaze.co.id`.

---

## 1. Update environment & assets (sekali saja)

### 1.1 Ganti URL backend di `eas.json`
Buka `/app/frontend/eas.json` → ganti **dua** placeholder `https://YOUR-PROD-BACKEND.example.com` dengan URL backend production kamu.

```jsonc
"env": {
  "EXPO_PUBLIC_BACKEND_URL": "https://api.eaze.co.id"
}
```

> Build APK akan meng-inline nilai ini ke dalam bundle JS. Saat tablet pertama kali jalan, ia memanggil `${EXPO_PUBLIC_BACKEND_URL}/api/...`.

### 1.2 (Opsional) Ganti icon & splash
Replace gambar berikut dengan brand eAZE:
- `assets/images/icon.png`         — 1024×1024, PNG, no transparency (iOS rule)
- `assets/images/adaptive-icon.png` — 1024×1024, foreground-only (background diisi dari `app.json#android.adaptiveIcon.backgroundColor`)
- `assets/images/splash-icon.png`   — 1024×1024 transparent PNG
- `assets/images/favicon.png`       — 48×48

Tanpa langkah ini build tetap berhasil — cuma icon-nya icon Expo default.

---

## 2. Install EAS CLI (sekali per laptop)

```bash
cd /app/frontend
yarn global add eas-cli   # atau: npm i -g eas-cli
```

---

## 3. Login Expo (sekali)

```bash
cd /app/frontend
eas login
# masukkan email + password Expo
```

---

## 4. Inisialisasi project (sekali)

Hanya untuk pertama kalinya:

```bash
cd /app/frontend
eas init                  # akan mengisi `extra.eas.projectId` di app.json otomatis
```

Pastikan `app.json#expo.extra.eas.projectId` sudah ter-isi (UUID), bukan lagi `REPLACE-AFTER-eas-init`.

---

## 5. Build APK (setiap kali release)

```bash
cd /app/frontend
eas build --profile preview --platform android
```

- EAS akan upload source code (kecuali `node_modules`) ke cloud, build di server mereka (±10–15 menit di antrian gratis).
- Setelah selesai akan muncul link: `https://expo.dev/artifacts/eas/xxxx.apk`. Buka link itu di browser tablet → tap → install.
- Atau scan QR code di terminal pakai kamera tablet.

> Tips: gunakan `--profile preview-dev` saat masih iterasi — dia pakai developmentClient sehingga JS bisa di-hot-reload langsung dari mesin dev.

---

## 6. Install APK ke tablet

**Via browser** (cara paling gampang):
1. Buka link APK di Chrome di tablet.
2. Izinkan "Install from unknown sources" untuk Chrome (Settings → Apps → Chrome → Install unknown apps).
3. Tap APK → Install.

**Via USB:**
```bash
adb install -r ~/Downloads/eaze-pos.apk
```

---

## 7. Smoke test setelah install

1. Buka **eAZE POS** di tablet.
2. Login pakai akun seed (atau akun production kamu).
3. Pilih satu produk → bayar tunai → verifikasi struk muncul.
4. Tap **Cetak** → harusnya muncul OS print sheet Android (PDF preview + pilih printer).
5. Tap **Share** → muncul Android share sheet (WhatsApp, Gmail, Drive, dll.).
6. Matikan WiFi tablet → coba transaksi lagi → harus muncul `OFFLINE-...` di struk + banner kuning "1 pesanan menunggu sync". Nyalakan WiFi → tap **Sync** → banner hilang.

---

## 8. Update versi & rilis ulang

Setiap rilis baru:
- Bump `expo.version` (semver) di `app.json`
- Bump `expo.android.versionCode` (integer naik 1) di `app.json`
- Jalankan ulang `eas build --profile preview --platform android`.

---

## Troubleshooting

| Gejala | Solusi |
|---|---|
| `EXPO_PUBLIC_BACKEND_URL is undefined` di tablet | Pastikan kamu set di `eas.json#build.preview.env`, bukan cuma `.env` lokal (env lokal hanya untuk development). Rebuild. |
| APK install ditolak | Cek arsitektur (EAS APK biasanya universal). Pastikan tablet Android 7.0+ (API 24). |
| Login gagal di tablet tapi sukses di web | Tablet harus bisa reach backend HTTPS. Test dari browser tablet: `https://api.eaze.co.id/api/health`. |
| Print sheet tidak muncul | `expo-print` butuh Android 5.0+ + ada Mopria/cloud-print plugin di tablet. Coba "Save as PDF" sebagai fallback. |
| AsyncStorage queue tidak persist | Pastikan APK release (bukan dev client) — di dev client kadang reset saat reload Metro. |

---

## Catatan keamanan production

- **JANGAN** publish APK dengan `EXPO_PUBLIC_BACKEND_URL` ke staging/preview. Itu URL hard-coded di bundle.
- `JWT_ISSUER`/`MASTER_KMS_KEY` ada di **backend `.env`**, tidak ikut APK — aman.
- Sebelum publish ke Play Store, ganti `buildType` jadi `app-bundle` (`production` profile sudah disiapkan).

---

Selamat build! 🎉
