# Opsi Teknis: Kanal Notifikasi dan Stack

Status: **Final untuk MVP** (diselaraskan dengan PRD v0.2 dan jawaban product V1-V7). Tanggal: 2026-12-12.
Pengecualian: pilihan hosting dogfooding masih **Proposed** sampai user mengonfirmasi budget.
Konteks: project belajar (mylearning). Konsep umum: scan QR code -> memicu/mengirim notifikasi.
Keputusan dicatat sebagai ADR di `docs/engineering/adr/` (0001-0003). Desain: `docs/engineering/architecture.md`.

## 0. Keputusan final (ringkas)

| Area | Keputusan | Status |
|---|---|---|
| Kanal notifikasi | Telegram Bot saja (email = P1) | Final, ADR-0002 |
| Login owner | "Masuk dengan Telegram" via deep link `t.me/<bot>?start=<token>`, allowlist chat_id (single owner) | Final, ADR-0002 |
| Stack | Node.js LTS + TypeScript + Fastify + SQLite (`better-sqlite3`) + `qrcode` + Vitest | Final, ADR-0001 |
| Halaman web | HTML render di server (template string ter-escape), tanpa framework frontend | Final, ADR-0001 |
| Terima update Telegram | Long polling `getUpdates` (tanpa webhook, tidak butuh URL publik untuk bot) | Final, ADR-0002 |
| URL tag | `/t/<slug>`, slug 16 char base62 dari `crypto.randomBytes` | Final |
| Anti-spam | Per tag 3/10 menit (DB), per IP 10/10 menit (memori), kirim hanya via POST | Final |
| Data & retensi | Simpan waktu/pesan/status; tanpa IP/UA; hapus otomatis > 30 hari | Final |
| Hosting dev | Lokal + quick tunnel (QR hanya untuk tes) | Final |
| Hosting dogfooding | Oracle Cloud Always Free VM + DuckDNS + Caddy; fallback VPS kecil | **Proposed**, ADR-0003 |

> Catatan: angka biaya adalah perkiraan per akhir 2026 dan bisa berubah. Cek halaman harga
> resmi masing-masing layanan sebelum membuat keputusan final.

## 1. Alur dasar (asumsi kerja)

```
[QR code berisi URL] --scan kamera HP--> [GET /q/<id> di server kita]
        --> server mencatat event scan --> dispatcher --> kanal notifikasi --> penerima
```

Asumsi konservatif: QR hanya berisi URL ke server kita (bukan data mentah), sehingga
scan bisa memakai kamera bawaan HP tanpa aplikasi khusus, dan isi/target QR bisa diubah
di server tanpa mencetak ulang.

## 2. Perbandingan kanal notifikasi

| Kanal | Biaya | Kompleksitas setup | Kebutuhan dari penerima | Keandalan pengiriman | Cocok untuk belajar |
|---|---|---|---|---|---|
| **Telegram Bot** | Gratis | Rendah: buat bot via @BotFather, 1 HTTP call `sendMessage` | Punya Telegram, sekali kirim `/start` ke bot (untuk dapat `chat_id`) | Tinggi, hampir instan | **Sangat cocok** |
| **Email** | Gratis di tier kecil (mis. Resend/Brevo/Mailgun punya free tier; SMTP Gmail dengan app password) | Rendah-sedang: library SMTP/API sederhana, tapi perlu domain terverifikasi (SPF/DKIM) agar tidak masuk spam | Punya alamat email | Sedang: risiko spam folder, delay detik-menit | Cocok |
| **Web Push** | Gratis (lewat push service browser) | Sedang-tinggi: service worker, VAPID keys, wajib HTTPS, subscription per browser; iOS hanya untuk PWA yang di-"Add to Home Screen" | Membuka web kita dan memberi izin notifikasi di browser tertentu | Sedang: tergantung browser/OS, subscription bisa kedaluwarsa | Cocok untuk belajar konsep web, tapi lebih banyak bagian yang bisa salah |
| **WhatsApp** (Cloud API resmi Meta) | Berbayar per percakapan/pesan template (tarif bervariasi per negara); ada nomor test gratis terbatas | Tinggi: akun Meta Business, verifikasi, template pesan harus disetujui, webhook | Punya WhatsApp; untuk pesan inisiatif bisnis perlu template | Tinggi | Kurang cocok (birokrasi dan biaya). Library tidak resmi (mis. whatsapp-web.js) melanggar ToS dan berisiko nomor diblokir |
| **SMS** (Twilio, Vonage, atau gateway lokal) | Berbayar per pesan; ke nomor Indonesia relatif mahal; trial biasanya hanya ke nomor terverifikasi | Sedang: API sederhana, tapi registrasi sender ID/regulasi | Hanya nomor HP | Tinggi, tapi ada biaya per pesan | Kurang cocok (biaya berjalan) |

### Ringkasan kanal (final)
- **Rekomendasi kanal MVP: Telegram Bot.** Gratis, API HTTP paling sederhana (satu `POST`),
  tidak butuh domain/HTTPS untuk mengirim, pesan sampai instan, dan mudah dites sendiri.
- **Kanal kedua (opsional, setelah MVP): Email**, karena paling universal.
- **Web Push** layak sebagai materi belajar lanjutan, bukan untuk MVP.
- **WhatsApp dan SMS** ditunda: biaya dan proses verifikasi tidak sepadan untuk project belajar.

Desain dispatcher sebaiknya memakai antarmuka kecil (mis. `Notifier.send(recipient, message)`)
supaya kanal lain bisa ditambah tanpa mengubah logika scan.

## 3. Perbandingan stack sederhana

| Opsi | Kelebihan | Kekurangan |
|---|---|---|
| **A. Node.js + TypeScript + Fastify/Express + SQLite** | Satu bahasa (TS) untuk server dan halaman web; library QR (`qrcode`) dan Telegram matang; test dengan Vitest/`node:test`; SQLite tanpa server DB | Perlu setup TS (ringan dengan `tsx`) |
| **B. Python + FastAPI (atau Flask) + SQLite** | Sintaks ringkas, `qrcode`/`segno` matang, pytest sangat nyaman | Kalau nanti ada web push/frontend, tetap butuh JS di sisi browser |
| **C. Next.js full-stack** | UI + API dalam satu framework | Terlalu banyak "magic" dan konsep (RSC, routing, build) untuk inti yang sebenarnya hanya beberapa endpoint |
| **D. Serverless (Cloudflare Workers/Vercel Functions + KV/D1)** | Hosting gratis, URL publik HTTPS langsung | Debugging lokal dan state lebih rumit; vendor-specific |

Komponen pendukung (semua opsi):
- **Database:** SQLite (file lokal, nol konfigurasi). Ganti ke Postgres hanya jika perlu deploy multi-instance.
- **Pembuatan QR:** di server (library `qrcode` di Node atau `segno`/`qrcode` di Python), output PNG/SVG.
- **Scan QR:** kamera bawaan HP membuka URL; tidak perlu decoder di aplikasi kita (kecuali product meminta scan di dalam web app, lihat pertanyaan untuk product).
- **Akses publik saat development:** tunnel (cloudflared/ngrok) agar HP bisa membuka URL server lokal.
- **Secrets:** `.env` + `.env.example` (mis. `TELEGRAM_BOT_TOKEN`, `BASE_URL`).

## 4. Rekomendasi (final)

**Stack: Node.js (LTS) + TypeScript + Fastify + SQLite (`better-sqlite3`) + Vitest,
dengan Telegram Bot sebagai kanal notifikasi pertama.**

Alasan:
1. Boring dan didukung luas; dependensi sedikit: `fastify`, `qrcode`, `better-sqlite3`, `@fastify/cookie`, `@fastify/formbody`, plus `vitest`/`tsx` untuk dev. Telegram cukup dengan `fetch` bawaan Node, tanpa SDK.
2. Satu bahasa jika nanti ditambah halaman admin atau web push.
3. Inti logika (buat QR, tangani scan, dispatch notifikasi) mudah diuji unit dengan notifier palsu (fake).
4. Biaya Rp0 untuk development dan pemakaian kecil.

Alternatif setara: Python + FastAPI, jika pembelajar lebih nyaman dengan Python. Struktur
arsitekturnya akan sama.

Risiko yang perlu diperhatikan:
- URL scan publik dapat dipicu siapa saja yang tahu link -> perlu ID acak yang sulit ditebak dan rate limit per QR (default konservatif, menunggu keputusan product).
- Pengiriman notifikasi sebaiknya tidak memblok respons scan (kirim setelah respons atau via antrian sederhana dengan retry).

## 5. Catatan finalisasi (2026-12-12)
- Product menyetujui semua default V1-V7 (`docs/questions-for-product.md`). Telegram dipakai sebagai kanal
  **dan** identitas login, sehingga tidak butuh layanan email maupun password.
- Dependensi runtime yang direncanakan (masing-masing dibutuhkan, tanpa alternatif bawaan Node):
  `fastify` (HTTP server), `@fastify/cookie` (sesi), `@fastify/formbody` (form POST tanpa JS),
  `better-sqlite3` (database), `qrcode` (PNG). Konfigurasi: `node --env-file` bawaan Node (tanpa `dotenv`).
  Dev: `typescript`, `tsx`, `vitest`. Telegram via `fetch` bawaan, tanpa SDK.
- Risiko utama yang tersisa: URL publik stabil untuk QR tercetak (tergantung keputusan budget hosting).
