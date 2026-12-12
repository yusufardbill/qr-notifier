# Arsitektur qr-notifier (v0.2)

Status: Draft | Tanggal: 2026-12-12 | Owner: Engineering
Dasar: ADR-0004 (Accepted, backend di HP Android), `docs/product/PRD.md`, `docs/product/backlog.md`,
runbook Ops `docs/ops/runbook-tunnel-hp.md`.
Versi lama (Scan to Notify, Node/Telegram) diganti seluruhnya; lihat `docs/archive/scan-to-notify/`.

> Kode ada di `qrnotifier/`, test di `tests/`. Kontrak untuk aplikasi klien: `docs/engineering/api-contract.md`.

## 1. Gambaran umum

```
                                  HP Android (Samsung A04e) ───────────────────────────────────────────┐
backend CekServis ─HTTPS─▶ Cloudflare ─tunnel─▶ cloudflared ─▶ qr-notifier  127.0.0.1:8766            │
  (cekservis.shaziadev.id)  qr.notakilat.my.id   (Termux)      (Python stdlib + segno, SQLite)          │
        ▲                                                         ▲            │                        │
        │ callback HMAC (HTTPS keluar)                            │ /webhook   │ ping 5 menit           │
        └─────────────────────────────────────────────────────────┼────────────┼──▶ healthchecks.io     │
                                                                  │            │                        │
DANA app ─notifikasi─▶ Relay Bridge NotifService ─────────────────┘            │                        │
                       └─▶ 127.0.0.1:8765/notify (ai-wa, tidak diubah)          │                        │
──────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

Alur bayar:
1. User CekServis pilih paket → backend CekServis `POST https://qr.notakilat.my.id/api/v1/transactions` (API key aplikasi).
2. qr-notifier alokasikan kode unik, buat QRIS dinamis + gambar SVG, simpan order PENDING, balas JSON.
3. CekServis tampilkan QR + nominal + hitung mundur. Pembeli bayar.
4. DANA memunculkan notifikasi uang masuk → Relay Bridge POST ke `127.0.0.1:8766/webhook` (Bearer token).
5. qr-notifier parse nominal dari teks, cocokkan ke order, tandai PAID, antrekan callback.
6. Callback HMAC ke `callback_url` CekServis (retry backoff) → CekServis tambah kuota.

Prinsip:
- **Python 3 stdlib saja**, kecuali `segno` (gambar QR; pure Python, BSD, tanpa dependensi turunan).
  Sama dengan pola `ai-wa` yang sudah jalan di HP ini.
- **Logika inti murni** (tanpa I/O): QRIS, kode unik, parser notifikasi, matching, tanda tangan HMAC.
  Menerima `now` dan repo sebagai parameter supaya bisa diuji unit.
- Satu proses, satu file SQLite. Pindah ke VPS kelak = jalankan file yang sama.

## 2. Komponen

| Komponen | Tanggung jawab | Story |
|---|---|---|
| `qris.py` | Parse TLV QRIS statis, ubah ke dinamis (tag 01 = `12`, tag 54 = nominal), hitung CRC16-CCITT-FALSE | S1 |
| `codes.py` | Pilih kode unik 1–999 yang bebas di antara order PENDING + dalam grace untuk harga yang sama | S1 |
| `parser.py` | Ambil nominal dari teks notifikasi DANA (format `Rp1.234`); bedakan uang masuk vs lainnya | S3 |
| `matching.py` | Cocokkan pembayaran ke order: tepat waktu → PAID, grace → PAID `late`, lainnya → unmatched | S3 |
| `callbacks.py` | Susun payload + header `X-Signature: sha256=<hex>`, antrean retry di SQLite | S1b |
| `http_app.py` | `ThreadingHTTPServer` di `127.0.0.1:8766`, routing, auth | semua |
| `health.py` | Thread ping `HEALTHCHECKS_PING_URL` tiap 5 menit | S4 |
| `cli.py` | `create-order`, `list-unmatched`, `link`, `mark-paid`, `resend-callback` | S5 |

## 3. Rute HTTP

Semua request (termasuk dari internet via cloudflared) tiba dari `127.0.0.1`. **Asal localhost tidak pernah
dipakai sebagai otorisasi.** IP asli pemanggil dari tunnel ada di `CF-Connecting-IP` (hanya untuk log).

| Rute | Diekspos tunnel | Auth | Fungsi |
|---|---|---|---|
| `POST /api/v1/transactions` | ya | API key aplikasi (`Authorization: Bearer`) | Buat transaksi (kompatibel QRISGate) / kembalikan yang PENDING dengan `external_order_id` sama |
| `GET /api/v1/transactions/{id}` | ya | API key aplikasi pemilik transaksi | Status `PENDING`/`PAID`/`EXPIRED` + `late` |
| `GET /healthz` | ya | tanpa auth | 200 `{"ok":true}` bila SQLite bisa dibaca; < 1 detik, tanpa I/O jaringan |
| `POST /webhook` | tidak (404 di tunnel) | Bearer token listener | Notifikasi dari Relay Bridge |
| `POST /heartbeat` | tidak | Bearer token listener | Catat waktu terakhir listener hidup |
| `GET /admin/history?limit=50` | tidak (Cloudflare 404) | Bearer token listener | Riwayat hanya-baca untuk layar Relay Bridge (ADR-0005) |

Tunnel hanya meneruskan path `^/(api/v1/transactions(/[^/]*)?|healthz)$`; itu lapisan pertama, bukan pengganti auth.
Pembandingan token pakai `hmac.compare_digest`.

## 4. Model data (SQLite, waktu = epoch ms UTC)

```
orders
  id            TEXT PK        -- acak, base62 16 char
  client        TEXT NOT NULL  -- dari API key (mis. 'cekservis')
  external_ref  TEXT NOT NULL
  price         INTEGER NOT NULL
  unique_code   INTEGER NOT NULL      -- 1..999
  amount        INTEGER NOT NULL      -- price + unique_code
  qris          TEXT NOT NULL
  status        TEXT NOT NULL         -- PENDING | PAID | EXPIRED (EXPIRED diturunkan dari waktu)
  late          INTEGER NOT NULL DEFAULT 0
  paid_source   TEXT NULL             -- auto | manual
  payment_id    INTEGER NULL → payments.id
  created_at, expires_at (created+15m), reserved_until (expires+30m), paid_at
  INDEX (amount, status), INDEX (client, external_ref, status)

payments                              -- setiap notifikasi uang masuk yang lolos filter
  id            INTEGER PK
  dedup_key     TEXT UNIQUE NOT NULL  -- key notifikasi Android + post_time. Tanpa post_time: TIDAK di-dedup
                                      -- (hash teks bisa membuang pembayaran kedua bernominal sama)
  amount        INTEGER NULL          -- NULL bila gagal di-parse
  raw           TEXT NOT NULL         -- payload asli (bukti)
  matched       INTEGER NOT NULL      -- 1 bila tertaut ke order
  received_at   INTEGER NOT NULL

callbacks
  id, order_id, attempts, next_attempt_at, status (pending|sent|failed), last_error

state (k, v)                          -- last_heartbeat, dll.
```
`unmatched` = `payments WHERE matched = 0`.

## 5. Konfigurasi (`.env` di HP, tidak di repo)

| Variabel | Keterangan |
|---|---|
| `PORT` | `8766`; bind selalu ke `127.0.0.1` |
| `DATABASE_PATH` | `./data/qr.db` |
| `QRIS_STATIC` | String QRIS statis DANA pemilik |
| `LISTENER_TOKEN` | Bearer untuk `/webhook` dan `/heartbeat` (sama dengan yang di-set di Relay Bridge) |
| `CLIENTS` | JSON: `{"cekservis": {"api_key_sha256": "...", "callback_url": "...", "hmac_secret": "..."}}` |
| `DANA_USER_ID` | `0` (akun DANA utama; kloningan diabaikan) |
| `HEALTHCHECKS_PING_URL` | Opsional. Kosong = ping dilewati |

`HEALTHCHECKS_TUNNEL_PING_URL` dan `CF_TUNNEL_TOKEN` milik Ops (`~/qr-notifier-ops/.env`), tidak dibaca app.

## 6. Keandalan di HP

- `start.sh` app: `termux-wake-lock` + loop restart 5 detik (pola `ai-wa`).
- Autostart lewat `~/.bashrc`, **di-background dan diletakkan sebelum baris autostart ai-wa** (ai-wa memblokir
  shell). Baris tunnel Ops ada di baris pertama `.bashrc`.
- Relay Bridge `Watchdog` saat ini hanya cek `127.0.0.1:8765/health` (ai-wa). Perlu diperluas ke
  `127.0.0.1:8766/healthz`, kalau tidak, app mati sementara ai-wa hidup tidak terdeteksi (selain lewat
  healthchecks.io).
- Ping healthchecks: `POST HEALTHCHECKS_PING_URL` (body = alasan) tiap 5 menit; ke `/fail` bila listener
  pernah heartbeat lalu diam > 30 menit (Watchdog ~10 menit + tunda Doze);, timeout 10 detik, hanya bila SQLite bisa
  diakses; kegagalan cukup di-log, tidak boleh membuat proses crash.
- Saat start: kirim ulang callback `pending`; order lewat `reserved_until` otomatis tidak dicadangkan lagi.

## 7. Perubahan Relay Bridge (repo `samsung-project/relay-bridge`, v1.3)

Status: kode ditulis (belum di-commit/build; build lewat GitHub Actions repo tersebut).
- `QrNotifier.java` (baru): untuk `pkg == "id.dana"` dan user 0, POST JSON (`key`, `post_time`, `pkg`, `user`,
  `title`, `text`, `big_text`, `subtext`, `channel`) ke `127.0.0.1:8766/webhook` dengan
  `Authorization: Bearer <LISTENER_TOKEN>`. Gagal → antrean di SharedPreferences (maks 200), dikirim ulang oleh
  notifikasi berikutnya dan Watchdog. Server men-dedup, jadi kirim ulang aman.
- `NotifService`: notifikasi DANA diteruskan **sebelum** filter teks kosong dan dedup 2 menit, lewat thread
  sendiri (tidak antre di belakang panggilan AI ai-wa). Jalur ke ai-wa tidak berubah.
- `Watchdog` (~10 menit): bila token diisi, cek `/healthz` qr-notifier; hidup → flush antrean + `POST /heartbeat`
  (hanya bila NotificationListener tersambung); mati → buka Termux seperti untuk ai-wa.
- `MainActivity`: kolom token (disimpan di SharedPreferences, `allowBackup=false`), status qr-notifier + antrean.

## 8. Pengujian

Unit (`unittest` stdlib):
- QRIS: CRC16 terhadap vektor yang diketahui; konversi statis→dinamis menjaga tag lain, mengganti tag 01/54,
  CRC baru valid; nominal di luar Rp1.000–Rp9.999.000 ditolak.
- Kode unik: tidak bentrok dengan PENDING/grace; habis 999 → error; `external_ref` sama → order sama.
- Parser: contoh teks notifikasi asli (menunggu uji E2E), titik ribuan, teks bukan uang masuk.
- Matching: tepat waktu, grace (`late`), lewat grace → unmatched, bayar dobel → unmatched, dedup.
- HMAC: tanda tangan cocok dengan perhitungan referensi.
- HTTP (server di port acak): auth tiap rute, `/healthz` tanpa auth.

Manual: uji E2E bayar Rp1.000-an dari e-wallet lain dan DANA ke DANA (S6), catat teks notifikasi asli.

## 9. Hal terbuka

1. Contoh teks notifikasi DANA asli: parser belum bisa difinalkan (asumsi nominal bruto, PRD R10).
2. Tag tambahan di QRIS statis DANA (mis. 55–57 tip) dibuang atau dipertahankan: diputuskan setelah melihat
   string QRIS statis milik user.
3. Kontrak callback detail (nama field, header) perlu disepakati dengan sisi CekServis; repo CekServis tidak
   ada di Mac ini.
