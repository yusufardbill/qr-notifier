# Kontrak API qr-notifier ↔ aplikasi klien (v1, draft)

Status: Draft | Tanggal: 2026-12-12 | Owner: Engineering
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

## 6. Migrasi dari QRISGate (sisi CekServis)

| | QRISGate | qr-notifier |
|---|---|---|
| Base URL | `https://qrisgate.web.id` | `https://qr.notakilat.my.id` |
| Path, field request/response, envelope | — | sama |
| Auth cek status | contoh tanpa header | **wajib** `Authorization: Bearer` |
| `transaction_id` | `trx_...` | `trx_` + 16 karakter base62 |
| `qr_image_base64` | `null` di contoh | PNG base64 terisi |
| `checkout_url` | URL halaman bayar QRISGate | `null` (tampilkan QR sendiri) |
| Field tambahan | — | `late`, `created_at`, `paid_at`, `paid_source` (abaikan bila tak perlu) |
| Status `EXPIRED` | ? | bisa berubah jadi `PAID` dalam 30 menit |
| Notifikasi lunas | polling | polling **atau** callback HMAC (§4) |

Yang perlu diubah di CekServis: base URL + API key (env), header auth di cek status, tampilkan QR dari
`qr_image_base64`/`qr_string` bila sebelumnya memakai `checkout_url`, dan perlakukan `EXPIRED` sebagai
belum final selama 30 menit.

## 7. Versi

Perubahan tidak kompatibel menaikkan versi dokumen dan diumumkan ke aplikasi klien sebelum dipasang.
Field baru boleh ditambah kapan saja; aplikasi harus mengabaikan field yang tidak dikenal.
