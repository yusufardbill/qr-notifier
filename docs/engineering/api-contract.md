# Kontrak API qr-notifier ↔ aplikasi klien (v1, draft)

Status: Draft v1.1 | Tanggal: 2026-12-12 | Owner: Engineering
Untuk: backend aplikasi Shazia Dev (CekServis dulu). Dasar: ADR-0004, PRD §3a, backlog S1, S1b, S2.

**Kompatibel dengan QRISGate.** CekServis sekarang memakai QRISGate (`POST /api/v1/transactions`,
`GET /api/v1/transactions/{id}`). qr-notifier memakai path, nama field, dan envelope `{success, data}` yang sama
(berdasarkan contoh request/response dari user, 2026-12-12), supaya migrasi cukup ganti base URL + API key.
Perbedaannya dirangkum di §6.

- Base URL: `https://qr.notakilat.my.id`
- Format: JSON UTF-8. Waktu: ISO 8601 UTC dengan milidetik, mis. `2026-12-12T07:15:00.000Z`.
  Uang: integer rupiah.
- Hanya dipanggil **server ke server**. API key tidak boleh ada di browser/APK.

## 1. Autentikasi

`Authorization: Bearer <API_KEY>` di **semua** endpoint transaksi, termasuk cek status. Satu API key per
aplikasi. Key salah/tidak ada → `401`. Transaksi hanya terlihat oleh aplikasi yang membuatnya (lainnya → `404`).

## 2. `POST /api/v1/transactions` — buat transaksi

```bash
curl -X POST https://qr.notakilat.my.id/api/v1/transactions \
  -H "Authorization: Bearer <API_KEY>" \
  -H "Content-Type: application/json" \
  -d '{
    "external_order_id": "INV-2026-001",
    "amount": 20000,
    "customer_name": "Budi Santoso",
    "payment_method": "QRIS"
  }'
```
| Field | Wajib | Aturan |
|---|---|---|
| `external_order_id` | ya | 1–200 karakter, ID pembelian di sisi aplikasi |
| `amount` | ya | harga dasar, integer 1000–9999000 (kode unik ditambahkan qr-notifier) |
| `customer_name` | tidak | diterima demi kompatibilitas, **tidak disimpan** |
| `payment_method` | tidak | hanya `"QRIS"` (default). Nilai lain → `400 unsupported_payment_method` |

Respons `201 Created` (transaksi baru) atau `200 OK` (transaksi PENDING dengan `external_order_id` sama dipakai ulang):
```json
{
  "success": true,
  "data": {
    "transaction_id": "trx_pX7f2KqLm9Zt3RwA",
    "external_order_id": "INV-2026-001",
    "payment_method": "QRIS",
    "base_amount": 20000,
    "unique_code": 137,
    "total_amount": 20137,
    "status": "PENDING",
    "late": false,
    "qr_string": "00020101021226...6304ABCD",
    "qr_image_base64": "iVBORw0KGgoAAAANSUhEUgAA...",
    "bank_transfer": null,
    "checkout_url": null,
    "created_at": "2026-12-12T07:00:00.000Z",
    "expires_at": "2026-12-12T07:15:00.000Z",
    "paid_at": null,
    "paid_source": null
  }
}
```
- `qr_image_base64`: PNG, base64 **tanpa** prefix. Tampilkan dengan `<img src="data:image/png;base64,{nilai}">`.
  Atau render sendiri dari `qr_string` kalau aplikasi sudah punya renderer.
- `checkout_url` selalu `null`: tidak ada halaman bayar yang dilayani dari HP (ADR-0004).

Aplikasi **wajib** menampilkan ke pembeli: gambar QR, nominal persis "Rp20.137 (termasuk kode unik 137)",
instruksi "bayar persis sesuai nominal", dan hitung mundur sampai `expires_at`. Setelah itu QR disembunyikan
dan tampil "Kedaluwarsa, buat transaksi baru".

Aturan reuse: `external_order_id` sama dan masih PENDING → transaksi lama dikembalikan apa adanya (kode unik
tetap). Bila `amount` berbeda → `409 external_order_id_conflict`.

## 3. `GET /api/v1/transactions/{transaction_id}` — cek status

```bash
curl https://qr.notakilat.my.id/api/v1/transactions/trx_pX7f2KqLm9Zt3RwA -H "Authorization: Bearer <API_KEY>"
```
Respons `200` dengan bentuk sama seperti §2. Nilai `data.status`:

| `status` | Arti |
|---|---|
| `PENDING` | Belum dibayar, belum lewat `expires_at` |
| `EXPIRED` | Lewat `expires_at`, belum dibayar. **Masih bisa berubah jadi `PAID`** bila dibayar ≤ 30 menit setelahnya |
| `PAID` | Lunas. `late = true` bila dibayar setelah `expires_at`. `paid_source`: `auto` atau `manual` |

Polling boleh (seperti integrasi QRISGate sekarang), tapi: maksimal tiap 5 detik per transaksi, dan berhenti
45 menit setelah `created_at` (15 menit TTL + 30 menit grace). Server jalan di HP, jadi polling hemat.

## 4. Callback `transaction.paid` (opsional, qr-notifier → aplikasi)

Kalau aplikasi mengisi `callback_url` (dikonfigurasi di qr-notifier, bukan per request), setiap transaksi
yang menjadi `PAID` (otomatis, `late`, atau manual) dikirim:

```
POST <callback_url>
Content-Type: application/json
X-QRN-Event: transaction.paid
X-QRN-Delivery: 3f6c1e0a-...        (sama untuk semua percobaan ulang callback yang sama)
X-QRN-Timestamp: 1765522980          (detik Unix saat percobaan ini dikirim)
X-QRN-Signature: sha256=<hex>
```
```json
{
  "event": "transaction.paid",
  "transaction_id": "trx_pX7f2KqLm9Zt3RwA",
  "external_order_id": "INV-2026-001",
  "payment_method": "QRIS",
  "base_amount": 20000,
  "unique_code": 137,
  "total_amount": 20137,
  "status": "PAID",
  "late": false,
  "paid_at": "2026-12-12T07:04:12.000Z",
  "paid_source": "auto"
}
```
**Tanda tangan:** `hex(HMAC_SHA256(secret_aplikasi, X-QRN-Timestamp + "." + raw_body))`.

Kewajiban penerima: verifikasi HMAC dari body mentah (constant-time), tolak bila
`|now − X-QRN-Timestamp| > 300` detik, proses idempotent per `transaction_id`, balas `2xx` dalam 10 detik.
Retry: 8 percobaan (jeda 0 s, 30 s, 2 m, 10 m, 30 m, 1 j, 3 j, 6 j), lalu bisa dikirim ulang lewat CLI.

```python
import hmac, hashlib, time

def verify(raw_body: bytes, headers, secret: str) -> bool:
    ts = headers.get("X-QRN-Timestamp", "")
    sig = headers.get("X-QRN-Signature", "")
    if not ts.isdigit() or abs(time.time() - int(ts)) > 300:
        return False
    expected = "sha256=" + hmac.new(secret.encode(), ts.encode() + b"." + raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, sig)
```
Callback mengurangi beban polling ke HP dan membuat kuota masuk walau user menutup halaman. Disarankan,
tapi aplikasi yang hanya polling (seperti integrasi QRISGate sekarang) tetap berfungsi.

## 5. Error

```json
{ "success": false, "error": { "code": "invalid_amount", "message": "amount harus integer 1000-9999000" } }
```
| HTTP | `code` | Kapan |
|---|---|---|
| 400 | `invalid_json`, `invalid_external_order_id`, `invalid_amount`, `unsupported_payment_method` | Request tidak valid |
| 401 | `unauthorized` | API key salah/tidak ada |
| 404 | `not_found` | Transaksi tidak ada / milik aplikasi lain |
| 409 | `external_order_id_conflict` | `external_order_id` PENDING sama dengan `amount` berbeda |
| 409 | `codes_exhausted` | 999 kode unik untuk harga itu sedang terpakai |
| 413 | `too_large` | Body > 16 KB |
| 5xx / timeout | — | HP qr-notifier mati atau tanpa sinyal |

**Penting (ADR-0004):** server jalan di HP. Pasang timeout 10 detik; bila gagal/5xx tampilkan
"Pembayaran sedang tidak tersedia, coba beberapa saat lagi". Jangan retry otomatis tanpa batas.

## 6. Panduan integrasi CekServis (migrasi dari QRISGate)

Untuk engineer CekServis. Disusun dari kode CekServis per 2026-12-12 (repo `notakilat`:
`app/core/qrisgate.py`, `app/webhooks/routes.py`, `app/quota/routes.py`).

### 6.1 Yang sudah kompatibel, tanpa ubah kode

| Bagian | Kenapa sudah cocok |
|---|---|
| `create_transaction()` | Path, `Authorization: Bearer`, field request dan respons sama. `return_url` dan `include_qr_image` ikut terkirim tapi **diabaikan** (tidak ditolak). |
| Gambar QR | `qr_image_base64` (base64 tanpa prefix) dibungkus `_as_data_url()` jadi `data:image/png;base64,...` ✅ |
| `get_transaction()` (polling) | Sudah mengirim Bearer. `PAID`/`EXPIRED` dipetakan oleh `STATUS_MAP` ✅ |
| `expires_at` | Format `...000Z` terbaca `parse_time()` ✅ |

Catatan: `EXPIRED` di qr-notifier **belum final**. Status ini masih bisa jadi `PAID` (dengan `late: true`)
bila dibayar ≤ 30 menit setelah `expires_at`. Jangan tutup order permanen saat melihat `EXPIRED` pertama;
tetap terima `PAID` sesudahnya.

### 6.2 Yang berbeda: webhook / callback

Webhook QRISGate yang sekarang diterima di `POST /webhooks/qrisgate` **tidak cocok** dengan callback
qr-notifier:

| | QRISGate (handler sekarang) | qr-notifier (§4) |
|---|---|---|
| Header timestamp | `X-QRISGate-Timestamp` | `X-QRN-Timestamp` |
| Header tanda tangan | `X-QRISGate-Signature` | `X-QRN-Signature` (selalu dengan prefix `sha256=`) |
| Header delivery | `X-QRISGate-Delivery-Id` | `X-QRN-Delivery` |
| Header event | `X-QRISGate-Event` | `X-QRN-Event` |
| Nama event | `payment.paid`, `payment.expired`, `payment.cancelled` | hanya `transaction.paid` |
| Rumus HMAC | `HMAC_SHA256(secret, ts + "." + raw_body)` | **sama** |
| Body | `external_order_id`, `base_amount` (flat atau di `data`) | flat, field sama + lainnya |
| Skew maks | 300 s | 300 s |

qr-notifier tidak mengirim event expired/cancelled. Order kedaluwarsa cukup ditentukan dari `expires_at` +
grace 30 menit, atau dari polling.

### 6.3 Langkah integrasi yang disarankan

1. Env baru (nilai diserahkan pemilik, jangan lewat chat/repo):
   ```
   QR_NOTIFIER_BASE_URL=https://qr.notakilat.my.id
   QR_NOTIFIER_API_KEY=...
   QR_NOTIFIER_HMAC_SECRET=...
   ```
2. Client: pakai ulang `app/core/qrisgate.py` dengan base URL + key dari env di atas, atau buat salinan
   tipis. Tidak perlu ubah parsing respons.
3. Webhook: endpoint baru, misal `POST /webhooks/qr-notifier` (CSRF-exempt). Logikanya sama dengan handler
   QRISGate, tapi memakai header `X-QRN-*`, event `transaction.paid`, dan secret `QR_NOTIFIER_HMAC_SECRET`.
   Idempotent per `X-QRN-Delivery` / `transaction_id`, cek `base_amount` vs harga order, balas `2xx` ≤ 10 s.
   Contoh verifikasi ada di §4.
4. Laporkan URL final webhook ke pemilik/Ops qr-notifier. URL itu diisi ke `callback_url` client
   `cekservis` di `.env` HP (bukan per request). **Saat ini `callback_url` kosong**, jadi qr-notifier belum
   mengirim callback dan CekServis harus mengandalkan polling.
5. Tampilan: QR dari `qr_image_base64`, nominal `total_amount` + teks kode unik, hitung mundur `expires_at`
   (§2). `checkout_url` selalu `null`.
6. Error/timeout: server jalan di HP. Timeout 10 s; bila gagal tampilkan "Pembayaran sedang tidak tersedia"
   (§5).
7. Cutover: transaksi QRISGate yang masih PENDING saat env diganti harus dicek manual (atau biarkan handler
   `/webhooks/qrisgate` tetap hidup sementara).

### 6.4 Ringkasan perbedaan

| | QRISGate | qr-notifier |
|---|---|---|
| Base URL | `https://qrisgate.web.id` | `https://qr.notakilat.my.id` |
| Path, field request/response, envelope | — | sama |
| `transaction_id` | `trx_...` | `trx_` + 16 karakter base62 |
| `qr_image_base64` | `null` di contoh | PNG base64 terisi |
| `checkout_url` | URL halaman bayar QRISGate | `null` (tampilkan QR sendiri) |
| Field tambahan | — | `late`, `created_at`, `paid_at`, `paid_source` (abaikan bila tak perlu) |
| Status `EXPIRED` | final | bisa berubah jadi `PAID` dalam 30 menit |
| Webhook | header `X-QRISGate-*`, `payment.*` | header `X-QRN-*`, `transaction.paid` (§6.2) |

## 7. Versi

Perubahan tidak kompatibel menaikkan versi dokumen dan diumumkan ke aplikasi klien sebelum dipasang.
Field baru boleh ditambah kapan saja; aplikasi harus mengabaikan field yang tidak dikenal.
