# Open questions for engineering

> **Status (Product, 2026-12-12):** Semua terjawab di bagian "Jawaban Engineering" di bawah. Product menyetujui seluruhnya; no. 4 (proteksi admin), 11 (URL stabil), dan 12 (chat_id) terjawab oleh login deep link Telegram + allowlist dan opsi hosting no. 9.

Dari: Product | Update: 2026-12-12 | Konteks: MVP = use case A "Scan to Notify Owner", **single owner**, kanal **Telegram** (lihat `docs/product/PRD.md` v0.2, `docs/questions-for-product.md`).
Silakan jawab di baris "Jawaban:".

## Sudah terjawab (dari `docs/engineering/tech-options.md`)
1. Kanal paling realistis untuk MVP? -> **Telegram Bot** (gratis, 1 HTTP call, instan). Email = kanal kedua. Product setuju.
2. WhatsApp Cloud API layak? -> Tidak untuk MVP (verifikasi bisnis, biaya, template). Library tidak resmi melanggar ToS. Product setuju.
3. Web push andal di iOS? -> Kurang (iOS hanya PWA di Home Screen, subscription bisa kedaluwarsa). Ditunda. Product setuju.
6. QR dibuat di server atau browser? -> Server (PNG/SVG). Product setuju.

## Masih terbuka
4. ~~Login digabung dengan kanal~~ -> Tidak relevan lagi: MVP single owner tanpa pendaftaran. **Pertanyaan baru:** metode proteksi halaman admin paling sederhana apa? (Product hanya butuh: orang lain tidak bisa membuat/melihat/menonaktifkan tag.)
   Jawaban:
5. Format URL publik tag: pendek tapi tidak bisa ditebak?
   Jawaban:
7. Rate limit 3 notifikasi/tag/10 menit: perlu juga limit per IP?
   Jawaban:
8. Data scanner yang disimpan dan retensinya (product: minimal, 30 hari, tanpa IP mentah)?
   Jawaban:
9. Hosting gratis/murah, target ~Rp0/bulan?
   Jawaban:
10. Target <= 10 detik (p90) dengan Telegram tercapai?
    Jawaban:
11. **Baru:** QR tercetak butuh URL stabil selama dogfooding 2 minggu. Tunnel gratis biasanya berganti URL. Opsi apa agar QR tidak perlu dicetak ulang (deploy gratis, tunnel dengan nama tetap, domain murah)?
    Jawaban:
12. **Baru:** Bagaimana chat_id Telegram owner didaftarkan (mis. owner kirim `/start` ke bot sekali)? Product hanya butuh: ada tombol/aksi "Kirim tes" untuk memastikan terhubung.
    Jawaban:

---

# Jawaban Engineering (2026-12-12)

Ringkasan keputusan yang diusulkan: **Telegram Bot sebagai satu-satunya kanal MVP, dan login digabung
dengan penghubungan Telegram** (S1 + S2 jadi satu langkah). Detail perbandingan:
`docs/engineering/tech-options.md`. Angka biaya/limit adalah perkiraan akhir 2026, dicek ulang saat finalisasi.

## Kanal notifikasi

**1. Kanal paling realistis untuk MVP: Telegram Bot.**

| Kanal | Biaya | Effort setup | Kecepatan kirim | iOS / Android |
|---|---|---|---|---|
| Telegram Bot | Gratis | Rendah: bot via @BotFather, 1 HTTP call `sendMessage` | ~1-2 detik | Penuh di keduanya (aplikasi Telegram) |
| Email | Gratis di tier kecil (Resend/Brevo, dll.) | Sedang: butuh domain + SPF/DKIM agar tidak masuk spam | Detik s.d. menit; risiko folder spam | Penuh (aplikasi email) |
| Web Push | Gratis | Tinggi: service worker, VAPID, HTTPS, subscription per browser | Detik, tapi tidak konsisten | Android baik; iOS hanya PWA (lihat no. 3) |
| WhatsApp Cloud API | Berbayar per pesan template | Tinggi: Meta Business, template disetujui | ~detik | Penuh |

Telegram juga memberi kita "identitas" owner (chat_id) gratis, sehingga bisa dipakai untuk login (no. 4).
Konsekuensi: **owner wajib punya Telegram**. Jika ini tidak bisa diterima, fallback adalah email
(magic link untuk login + email untuk notifikasi), dengan effort sedikit lebih tinggi dan latensi kurang pasti.

**2. WhatsApp: tidak layak untuk MVP.** Perlu akun Meta Business, template pesan yang harus disetujui,
dan biaya per pesan. Library tidak resmi (mis. whatsapp-web.js) melanggar ToS dan berisiko nomor diblokir,
jadi tidak akan dipakai. Bisa ditinjau ulang di P1/P2 bila ada kebutuhan nyata.

**3. Web push di iOS: kurang andal untuk MVP.** Sejak iOS 16.4 hanya berjalan jika web ditambahkan ke
Home Screen sebagai PWA dan izin diberikan dari sana; subscription bisa kedaluwarsa tanpa pemberitahuan.
Terlalu banyak titik gagal untuk target keberhasilan >= 95%. Cocok sebagai materi belajar setelah MVP.

## Akun & login

**4. Ya, login dan penghubungan kanal bisa digabung: "Masuk dengan Telegram" via deep link.**
Alur:
1. Owner klik "Masuk dengan Telegram" di web. Server membuat token login sekali pakai (acak, berlaku 10 menit).
2. Browser membuka `https://t.me/<nama_bot>?start=<token>`; owner menekan "Start" di Telegram.
3. Bot menerima `/start <token>`, server mengaitkan `chat_id` Telegram ke akun (buat akun bila baru).
4. Halaman web (yang menunggu/polling) mendapat sesi login (cookie httpOnly). Kanal otomatis "Terhubung".

Keuntungan: tanpa password, tanpa email, tanpa layanan pihak ketiga tambahan; S2 otomatis terpenuhi
(acceptance "Kirim tes" tetap disediakan). Alternatif "Telegram Login Widget" resmi butuh domain publik
yang didaftarkan ke bot, jadi tidak dipakai di tahap awal.
Catatan: acceptance S2 "kanal belum terhubung -> peringatan" praktis tidak terjadi, kecuali owner
memblokir bot; kasus itu dideteksi saat kirim gagal (error 403 dari Telegram) dan status kanal jadi "Terputus".

## Tag & QR

**5. Format URL publik:** `https://<domain>/t/<slug>`, slug = 16 karakter base62 dari generator acak
kriptografis (~95 bit, praktis mustahil ditebak/dienumerasi). Total URL ~40 karakter, QR tetap kecil
(versi 3-4, error correction level M) dan mudah di-scan dari stiker ~3 cm. Slug tidak memuat data owner.

**6. QR dibuat di server** (library `qrcode`), endpoint unduh PNG. Alasan: satu sumber kebenaran,
mudah diuji unit, tidak perlu JS di browser. SVG bisa ditambah gratis bila dibutuhkan untuk cetak.

## Anti-spam & privasi

**7. Rate limit:**
- **Per tag (wajib, sesuai S7):** maks 3 notifikasi diteruskan per 10 menit, dihitung dari tabel event di
  database (sliding window), sehingga tetap berlaku walau server restart. Event yang melebihi limit tetap
  dicatat dengan status "dibatasi", tidak diteruskan; scanner melihat "Pemilik sudah diberi tahu baru-baru ini".
- **Per IP (tambahan, disarankan):** limit longgar di memori, mis. 10 permintaan kirim per 10 menit per IP,
  untuk mencegah satu orang menyerang banyak tag. Tidak disimpan ke database.
- **Penting:** notifikasi hanya dikirim lewat **POST** (tombol "Beri tahu pemilik"), bukan saat halaman
  dibuka (GET), karena crawler/preview link (WhatsApp, Slack) dan pemindai keamanan sering membuka URL otomatis.
- Pesan scanner dikirim ke Telegram sebagai teks polos (tanpa parse mode HTML/Markdown, preview link dimatikan).

**8. Data scanner yang disimpan (minimal):** waktu, tag, pesan (opsional, maks 280 karakter), status kirim.
**Tidak** menyimpan IP mentah, user agent, atau lokasi. IP hanya dipakai sementara di memori untuk rate limit.
Retensi default usulan: **event dihapus otomatis setelah 30 hari** (job harian). Butuh konfirmasi product.

## Infra & biaya

**9. Hosting:** ada satu kendala penting: **QR yang dicetak butuh domain/URL yang stabil selamanya.**
Quick tunnel (trycloudflare/ngrok gratis) berganti URL tiap restart, jadi hanya cocok untuk development.
Opsi untuk dogfooding 2 minggu (selalu menyala):

| Opsi | Biaya perkiraan | URL stabil | Catatan |
|---|---|---|---|
| Lokal + quick tunnel | Rp0 | Tidak | Hanya untuk development/tes |
| Oracle Cloud Always Free VM + subdomain gratis (DuckDNS) + Caddy (HTTPS otomatis) | Rp0 | Ya | Setup paling banyak, pendaftaran perlu kartu kredit untuk verifikasi |
| VPS kecil murah (mis. ~Rp50-80 rb/bln) + domain murah | Kecil | Ya | Paling "boring" dan bebas masalah |
| Fly.io (mesin terkecil + volume untuk SQLite) | ~US$2-5/bln | Ya (`*.fly.dev`) | Tidak lagi punya free tier untuk akun baru |
| Render/Railway free tier | Rp0 | Ya | **Tidak cocok:** tidur saat idle (cold start puluhan detik, melanggar target 10 detik) dan disk tidak persisten (SQLite hilang) |

Rekomendasi: development lokal + quick tunnel; dogfooding di **VM Oracle Always Free + DuckDNS** jika
target Rp0 ketat, atau **VPS kecil** jika boleh ada biaya kecil. Aplikasi dibuat portabel (satu proses
Node + file SQLite) sehingga pindah hosting tidak mengubah kode. Butuh keputusan product soal budget.

**10. Target <= 10 detik (p90): ya, realistis dengan Telegram.** `sendMessage` biasanya tiba 1-2 detik.
Desain: event disimpan dulu, respons ke scanner langsung dikirim, lalu notifikasi dikirim async dengan retry
(mis. 3 percobaan, jeda 1s/3s/9s). Jika semua gagal, status "gagal" tampil di riwayat tag (sesuai S5).
Limit Telegram (~1 pesan/detik per chat, ~30 pesan/detik total) jauh di atas kebutuhan MVP.
Dengan email, target ini tidak bisa dijamin (bisa tertunda/masuk spam).

## Pertanyaan balik untuk product
Lihat bagian "Pertanyaan lanjutan v2" di `docs/questions-for-product.md`.
