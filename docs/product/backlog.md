# Backlog: qr-notifier — Pembayaran QRIS DANA

Lihat `docs/product/PRD.md` v1.1, ADR-0004, dan `docs/engineering/api-contract.md`. P0 = MVP.
"Order" di sini = "transaction" di API (kontrak meniru QRISGate).
Runtime: qr-notifier di HP Android (Termux), dipanggil lewat `https://qr.notakilat.my.id`.

## P0

### S1. Buat order dengan QRIS dinamis
**Story:** As a Shazia Dev app backend (CekServis), I want to create an order with a unique amount and dynamic QRIS, so that each payment can be matched automatically.
- Given API key aplikasi valid dan harga Rp1.000–Rp9.999.000, When `POST /api/v1/transactions`, Then respons berisi order ID acak, nominal = harga + kode unik 1–999, string QRIS, **gambar QR PNG base64 (`qr_image_base64`) siap dipasang di `<img>`**, dan `expires_at` (15 menit). Tidak ada URL halaman bayar.
- Given tanpa/salah API key, Then 401.
- Then total nominal unik di antara order PENDING **dan** order yang masih dalam grace 30 menit.
- Given semua 999 kode untuk harga itu sedang dipakai, Then 409 dengan pesan jelas.
- Then string QRIS lolos validasi CRC16-CCITT-FALSE dan gambar QR bisa di-scan app DANA dengan nominal terisi otomatis.
- Given request membawa `external_order_id` yang sudah punya order PENDING, Then order yang sama dikembalikan (tanpa kode unik baru).
- Then order mencatat aplikasi klien pemiliknya (dari API key) dan `external_order_id`.

### S1b. Callback ke aplikasi klien saat PAID
**Story:** As a Shazia Dev app (e.g. CekServis), I want to be called when an order is paid, so that I can grant the user's quota automatically.
- Given order berubah PAID (otomatis, `late`, atau manual), When status tersimpan, Then qr-notifier POST ke `callback_url` aplikasi itu berisi `transaction_id`, `external_order_id`, nominal, status, waktu bayar, dengan header tanda tangan HMAC-SHA256 (secret per aplikasi).
- Given callback gagal (non-2xx/timeout/HP tanpa sinyal), Then retry dengan backoff minimal 5x, lalu tercatat "callback gagal" dan bisa dikirim ulang lewat CLI.
- Given HP restart saat callback masih dalam antrean, Then callback tetap terkirim setelah qr-notifier hidup lagi.
- Then aplikasi klien memproses callback secara idempotent (kunci: `transaction_id`), dicantumkan di README integrasi.
- Frontend aplikasi klien tidak pernah memegang API key qr-notifier.

### S2. Tampilan bayar di CekServis (kewajiban integrasi, dikerjakan di repo CekServis)
**Story:** As a buyer, I want CekServis to show the QR, exact amount, and live status, so that I know when my payment is confirmed.
qr-notifier tidak punya halaman bayar. Story ini jadi syarat integrasi dan didokumentasikan di README integrasi.
- Given order PENDING, When pembeli membuka halaman bayar CekServis, Then tampil QR (dari `qr_image_base64` atau `qr_string`), "Rp25.137 (termasuk kode unik 137)", instruksi "bayar persis sesuai nominal", dan hitung mundur ke `expires_at`.
- Given backend CekServis tahu transaksi PAID (callback, atau polling cadangan dengan batas di kontrak API), Then halaman menampilkan "Lunas" dalam ≤ 10 detik tanpa reload manual. UI polling ke backend CekServis, **tidak pernah ke HP**.
- Given waktu habis, Then tampil "Kedaluwarsa, buat order baru" (QR disembunyikan).
- Given transaksi `EXPIRED` lalu jadi PAID dalam grace 30 menit (`late`), Then CekServis tetap memberi kuota. `EXPIRED` tidak final selama 30 menit.
- Given `POST /api/v1/transactions` gagal, 5xx, atau timeout (10 detik), Then tampil "Pembayaran sedang tidak tersedia, coba lagi nanti" (tidak menggantung).
- Sisi qr-notifier: `GET /api/v1/transactions/{id}` mengembalikan `PENDING` / `PAID` / `EXPIRED` (+ flag `late`) untuk polling cadangan server-ke-server.

### S3. Webhook dari Relay Bridge
**Story:** As the owner, I want DANA incoming-money notifications matched to pending orders, so that orders are marked paid automatically.
- Given token salah/tidak ada, Then 401 dan tidak ada yang disimpan.
- Then `/webhook` hanya bisa diakses dari HP sendiri (`127.0.0.1`), tidak lewat tunnel.
- Given notifikasi bukan dari `id.dana` user 0 (mis. DANA kloningan) atau teks bukan uang masuk (mis. promo DANA), Then diabaikan (dicatat di log), **tidak** masuk daftar unmatched. *Status 2026-12-12: sudah diperbaiki Engineer (promo ditandai `noise`, tidak muncul di unmatched); perlu dicek ulang Ops di uji E2E berikutnya.*
- Then nominal di-parse dari **teks** notifikasi (format titik ribuan).
- Given nominal cocok dengan tepat satu order PENDING belum expired, Then order → PAID, raw payload disimpan sebagai bukti.
- Given cocok dengan order dalam grace (expired ≤ 30 menit), Then → PAID dengan `late = true`.
- Given tidak cocok, Then disimpan di `unmatched_payments`.
- Given notifikasi yang sama dikirim ulang (kunci notifikasi + waktu posting sama), Then tidak diproses dua kali dan respons tetap 200.
- Given order sudah PAID lalu nominal sama masuk lagi, Then masuk `unmatched_payments` (kemungkinan bayar dobel).
- Perilaku WA relay Relay Bridge yang sudah ada tetap sama.

### S4. Alert HP / qr-notifier / listener mati (healthchecks.io)
**Story:** As the owner, I want to be alerted when the phone, backend, or listener stops, so that I don't lose payment confirmations silently.
- HP mengirim ping ke healthchecks.io tiap 5 menit, **hanya bila** qr-notifier sehat dan listener terdengar dalam 10 menit terakhir.
- Given ping berhenti > 10 menit (HP mati, tanpa sinyal, Termux dibunuh, atau listener mati), Then healthchecks.io mengirim satu alert (email/Telegram); Given ping kembali, Then healthchecks.io mengirim "pulih". Tidak spam.
- Given healthchecks.io belum dikonfigurasi, Then status cukup di log lokal.

### S5. Fallback manual (CLI di Termux)
**Story:** As the owner, I want CLI commands to handle unmatched payments, so that no money is lost when automation fails.
- `create-order <harga>` menampilkan nominal + QR di terminal (untuk testing).
- `list-unmatched`, `link <payment_id> <order_id>` (order → PAID, sumber "manual"), `mark-paid <order_id>`, kirim ulang callback gagal.

### S6. README, setup HP & uji E2E
- Cara menjalankan qr-notifier di Termux (autostart, wake-lock), perubahan Relay Bridge, Cloudflare Tunnel, dan konfigurasi healthchecks.io.
- README integrasi untuk aplikasi klien: format `POST /api/v1/transactions`, verifikasi HMAC callback, kewajiban S2.
- Uji E2E **wajib mencatat** teks notifikasi asli di `docs/engineering/dana-notification-samples.md`.
  - ✅ Bayar QRIS dari aplikasi lain, nominal bruto (R10 terbukti, 2026-12-12).
  - ⏳ Transfer DANA→DANA biasa (R9, tidak memblokir rilis).
  - ⏳ Skenario belum diuji: nominal salah (→ unmatched), bayar telat (`late`), bayar dobel, HP restart saat callback masih di antrean, callback ke `callback_url` sungguhan.
- Uji stabilitas 2 minggu di Samsung A04e: catat berapa kali proses mati dan apakah alert selalu datang.

## P1

### S7. Layar Riwayat hanya-baca di HP (Relay Bridge v1.4)
Status: disetujui Product; ADR-0005 **Accepted** oleh user 2026-12-12 (`docs/engineering/adr/0005-monitoring-screen-in-relay-bridge.md`).
**Story:** As the owner, I want a simple screen on my phone showing captured transactions and payments, so that I can check what happened without opening Termux.
- Given saya membuka layar Riwayat, Then tampil ringkasan hari ini (WIB): jumlah transaksi, jumlah lunas, total rupiah lunas, jumlah pembayaran tidak cocok.
- Then tampil daftar transaksi terbaru: waktu, `external_order_id`, total, status (`PENDING`/`PAID`/`EXPIRED`, + `late`).
- Then tampil pembayaran yang ditangkap: nominal, waktu, cocok/tidak cocok + alasannya. Notifikasi `noise` (mis. promo DANA) tidak ditampilkan.
- Then tidak ada tombol aksi (link, mark-paid, kirim ulang). Aksi tetap lewat CLI (S5).
- Given request ke `/admin/*` lewat `https://qr.notakilat.my.id`, Then 404 (tidak terbuka ke internet).
- Given qr-notifier mati, Then layar menampilkan "qr-notifier tidak merespons", bukan daftar kosong.
- Perilaku WA relay di Relay Bridge tetap sama.

- Telegram "Order lunas" ke pemilik (bisa lewat bot `ai-wa` yang sudah ada).
- Alert bila ≥ 3 order berturut-turut expired (indikasi listener/parse rusak meski ping hidup).
- Cek KBLI sebagai aplikasi klien kedua (cukup tambah konfigurasi).

## P2
- **Mode Lokal**: QR ditampilkan di layar HP untuk jualan tatap muka.
- App Android native (listener + server dalam satu APK), bila Termux tidak stabil di uji 2 minggu.
- Pindah runtime ke VPS bila skala naik (logika inti tetap sama).
- Migrasi ke jalur resmi (DANA QRIS Acquirer API / Midtrans / Xendit).

## Open questions for engineering
1. ~~Payload app listener~~ Terjawab ADR-0004: Relay Bridge.
2. ~~Kunci idempotency~~ Terjawab ADR-0004: kunci notifikasi Android + waktu posting.
3. ~~Stack & HTTPS~~ Terjawab ADR-0004: Python stdlib di Termux + Cloudflare Tunnel.
4. Apakah tag lain di QRIS statis DANA (mis. 55–57 tip) perlu dibuang saat konversi?
5. Bagaimana ping healthchecks.io membuktikan listener masih hidup, bukan hanya qr-notifier (S4)? Apakah Relay Bridge perlu kirim heartbeat ke qr-notifier?
6. ~~Timeout `POST /api/v1/transactions`~~ Terjawab di `api-contract.md` §5: 10 detik.
7. Bila nameserver belum dipindah ke Cloudflare, apakah uji E2E bisa jalan dulu dengan cadangan (ngrok static domain)?
