# PRD: qr-notifier — Pembayaran QRIS DANA (v1.1)

Status: Disetujui Product | Tanggal: 2026-12-12 | Owner: Product
Sumber: brief user "Sistem Pembayaran QRIS DANA (Dynamic Amount + Notification Listener)".
**Pivot:** menggantikan MVP lama "Scan to Notify Owner" (arsip: `docs/archive/scan-to-notify/`).
Keputusan ringkas: `docs/decisions.md`. Story: `docs/product/backlog.md`. Arsitektur runtime: ADR-0004. Kontrak API: `docs/engineering/api-contract.md`.

**Istilah:** "order" di dokumen ini = "transaction" di API. API meniru QRISGate (yang dipakai CekServis sekarang) supaya migrasi cukup ganti base URL + API key (D16).

**Perubahan v1.1 (2026-12-12, ADR-0004 disetujui user):** backend pindah dari VPS ke HP Android; listener = Relay Bridge; halaman `/pay/{id}` dihapus (QR ditampilkan CekServis); alert HP mati via healthchecks.io; CekServis disebut sebagai web app, bukan APK.

## 1. Masalah
Usaha pribadi skala kecil ingin menerima QRIS DANA dengan **konfirmasi lunas otomatis**, tanpa payment gateway (biaya, onboarding merchant). Saat ini pemilik harus cek mutasi DANA manual per transaksi.

## 2. Solusi singkat
1. qr-notifier jalan di **HP Android pemilik** (Termux), HP yang sama dengan app DANA.
2. Backend aplikasi klien (CekServis) memanggil `POST /api/v1/transactions` lewat Cloudflare Tunnel `https://qr.notakilat.my.id`, lalu menerima QRIS dinamis (nominal = harga + kode unik) dan gambar QR.
3. Relay Bridge menangkap notifikasi DANA "uang masuk" dan meneruskannya ke qr-notifier di `127.0.0.1`.
4. qr-notifier mencocokkan nominal ke order pending, menandai PAID, lalu mengirim callback HMAC ke aplikasi klien.

## 3. Persona
- **Pemilik (operator tunggal):** ingin tahu order lunas tanpa membuka DANA, dan dikabari bila HP/listener mati.
- **Pembeli:** scan QR yang tampil di CekServis, bayar dari e-wallet/m-banking apa pun, ingin melihat "Lunas" tanpa kirim bukti transfer. Pembeli tidak pernah berinteraksi langsung dengan HP.
- **Aplikasi klien (produk Shazia Dev, mis. CekServis, nanti Cek KBLI):** backend aplikasi membuat order saat user membeli paket, menampilkan QR di UI-nya sendiri, dan memberi kuota otomatis saat order PAID.

**Assumption:** satu pemilik, satu akun DANA, satu HP (Samsung A04e) yang menjalankan listener dan backend sekaligus. Volume < 200 order/hari. Pemakaian personal; risiko kebijakan DANA diterima pemilik.
**Assumption:** harga berupa paket tetap (CekServis: Rp10.000 / 20.000 / 40.000 / 80.000, dari `shaziadev/src/data/site.ts`), jadi rentang nominal antarpaket tidak bertabrakan dan 999 slot per paket jauh dari cukup.

## 3a. Integrasi aplikasi klien & manajemen ID unik (keputusan Product)
- CekServis adalah **web app** (`cekservis.shaziadev.id`, backend Python), bukan APK.
- **Kode unik dikelola hanya di qr-notifier**, bukan di aplikasi klien. Alasan: keunikan harus berlaku global di semua order pending dari semua user dan semua aplikasi, dan hanya qr-notifier yang melihat semuanya.
- **Frontend aplikasi klien tidak pernah memegang API key.** Alurnya: browser → backend CekServis → `POST /api/v1/transactions` qr-notifier (server ke server, lewat tunnel). Browser hanya bicara ke backend CekServis.
- **Tidak ada halaman bayar di qr-notifier.** `POST /api/v1/transactions` mengembalikan string QRIS, nominal, `expires_at`, dan gambar QR PNG base64 (`qr_image_base64`). CekServis menampilkan sendiri QR, nominal "termasuk kode unik", hitung mundur, dan status (kewajiban integrasi: backlog S2).
- Tiga ID per order:
  | ID | Dibuat oleh | Fungsi |
  |---|---|---|
  | `transaction_id` | qr-notifier (`trx_` + acak, tidak berurutan) | ID untuk status dan callback |
  | `unique_code` (1–999) | qr-notifier | Bagian dari nominal; satu-satunya penghubung ke notifikasi DANA |
  | `external_order_id` | aplikasi klien (mis. `INV-2026-001` atau `cekservis:user123:servis-harian`) | Menautkan order ke user/paket di aplikasi klien |
- **Idempotent di sisi pembuatan order:** `external_order_id` yang sama dan masih PENDING → kembalikan order yang sama, tidak membuat kode baru.
- **Callback saat PAID (P0):** qr-notifier mengirim POST bertanda tangan HMAC ke `callback_url` aplikasi klien, dengan retry yang tetap jalan setelah HP restart. UI CekServis polling ke backend CekServis sendiri, **bukan ke HP**. Polling `GET /api/v1/transactions/{id}` dari backend CekServis ke HP hanya cadangan.
- **Multi-aplikasi:** tiap aplikasi klien punya API key dan callback URL sendiri (konfigurasi, tanpa UI). Satu akun DANA dan satu pool kode unik untuk semua aplikasi.

## 4. Goals (MVP)
1. Aplikasi klien membuat order (API ber-API key) dan mendapat string QRIS + gambar QR + nominal unik + waktu expired.
2. Pembeli melihat di CekServis: QR, nominal yang jelas (termasuk kode unik), hitung mundur, status berubah otomatis jadi "Lunas".
3. Pembayaran yang sesuai otomatis menandai order PAID dalam ≤ 30 detik setelah notifikasi DANA muncul (p90).
4. Pembayaran yang tidak cocok tidak hilang: masuk daftar `unmatched` dan bisa ditautkan manual ke order.
5. Pemilik diberi tahu (healthchecks.io) bila HP, qr-notifier, atau listener mati.
6. Saat HP tidak bisa dihubungi, pembeli melihat "Pembayaran sedang tidak tersedia", bukan layar yang menggantung.

## 5. Non-goals (MVP)
- Refund otomatis, multi-merchant, multi-akun DANA, multi-HP.
- Integrasi resmi DANA/Midtrans/Xendit (jalur migrasi bila skala naik).
- VPS/Dokploy untuk qr-notifier (ditolak user, ADR-0004).
- Halaman bayar publik di qr-notifier (tampilan bayar = tanggung jawab aplikasi klien).
- Dashboard web admin atau aksi admin dari UI. Pengecualian (P1, S7, ADR-0005 Proposed): layar **Riwayat hanya-baca** di Relay Bridge, lokal di HP, tanpa aksi. Aksi (link, mark-paid, kirim ulang callback) tetap lewat CLI.
- Membuat app listener baru (pakai ulang Relay Bridge milik user).

## 6. Review brief: keputusan Product atas celah yang ditemukan
| # | Celah di brief | Keputusan |
|---|---|---|
| R1 | Tidak ada tampilan untuk **pembeli** | **(v1.1)** Tampilan bayar dibuat di CekServis memakai gambar QR dari `POST /api/v1/transactions`. Tidak ada `/pay/{id}` di HP supaya trafik pembeli tidak lewat HP. P0 (S2, di sisi CekServis). |
| R2 | `POST /api/v1/transactions` tidak dilindungi; siapa pun bisa menghabiskan slot kode unik | `POST /api/v1/transactions` wajib API key per aplikasi (terpisah dari token webhook). Order ID acak, tidak berurutan. |
| R3 | Pembeli bayar **setelah** TTL habis → uang masuk tapi order EXPIRED | TTL tampil ke pembeli **15 menit**; nominal tetap **dicadangkan +30 menit** (grace). Bayar dalam grace → PAID, ditandai `late`. Setelah grace → unmatched. |
| R4 | Kunci idempotency tidak didefinisikan | **(v1.1)** Relay Bridge mengirim kunci notifikasi Android + waktu posting (detail di ADR-0004). Pembayaran kedua dengan nominal sama setelah order PAID → unmatched (kemungkinan bayar dobel, untuk refund manual). |
| R5 | Fallback manual disebut tapi tidak ada alatnya | CLI: `list-unmatched`, `link <payment> <order>`, `mark-paid <order>`. P0. |
| R6 | Heartbeat hanya membuktikan app hidup; dan HP yang mati tidak bisa mengirim alert | **(v1.1)** P0: HP ping healthchecks.io tiap 5 menit; bila berhenti > 10 menit, healthchecks.io yang mengirim alert. P1: alert bila ≥ 3 order berturut-turut expired. |
| R7 | Kode unik **ditambah** ke harga (pembeli bayar lebih ≤ Rp999) | Tetap **ditambah**, tapi CekServis menulis jelas "Rp25.137 (termasuk kode unik 137)". Pembeli wajib bayar persis. |
| R8 | Batas nominal tidak ada | Harga Rp1.000–Rp9.999.000 (total ≤ batas QRIS Rp10 jt). Di luar itu ditolak. |
| R9 | Transfer DANA biasa (bukan QRIS) dengan nominal kebetulan sama bisa ikut tercocokkan | Diterima sebagai risiko, **tidak memblokir rilis** (D17): transfer bernominal sama tetap berarti uang masuk. Status 2026-12-12: QRIS = title `Pembayaran Masuk`, channel `kyb_transaction_channel_*`; sampel transfer DANA→DANA belum ada. Bila formatnya beda, hanya format QRIS yang diproses. |
| R10 | Belum jelas apakah nominal di notifikasi = bruto atau neto MDR | ✅ **Terbukti bruto** (2026-12-12, 2 sampel): Rp519 dan Rp1.477 (dibayar dari aplikasi lain) muncul persis di notifikasi "Rp… diterima di ShaziaDev, Service.", tanpa potongan MDR; transaksi otomatis PAID dalam hitungan detik. Bukti: `docs/ops/test-e2e-2026-12-12.md`, `docs/engineering/dana-notification-samples.md`. |
| R11 | Notifikasi status PAID ke pemilik tidak ada | P1: pesan Telegram "Order #x lunas Rp…" (bisa lewat bot `ai-wa` yang sudah ada di HP). |
| R12 | Brief tidak menyebut siapa pemanggil `POST /api/v1/transactions` | **(v1.1)** Backend web app Shazia Dev (CekServis). Lihat §3a. |
| R13 | **(Baru v1.1)** HP jadi satu titik gagal untuk pembuatan order dan konfirmasi bayar | Diterima. CekServis menampilkan "Pembayaran sedang tidak tersedia" saat `POST /api/v1/transactions` gagal/timeout. Pembayaran yang masuk saat qr-notifier mati tetap ada notifikasinya di HP dan ditautkan manual (S5). |

## 7. Metrik keberhasilan
| Metrik | Target |
|---|---|
| Order lunas yang otomatis ter-match (tanpa intervensi manual) | ≥ 95% selama uji 2 minggu |
| Waktu notifikasi DANA → status PAID | ≤ 30 detik (p90) |
| Pembayaran hilang (uang masuk tapi tidak ada di order maupun unmatched) | 0 |
| HP/qr-notifier/listener mati tanpa alert healthchecks.io | 0 kejadian |
| `POST /api/v1/transactions` berhasil (dari sisi CekServis) | ≥ 99% selama uji 2 minggu (**Assumption:** target awal, ditinjau setelah uji) |

## 8. Risiko
- **HP satu titik gagal:** mati, tanpa sinyal, atau baterai habis = tidak bisa buat order dan konfirmasi tertunda. Mitigasi: healthchecks.io, pesan "tidak tersedia" di CekServis, antrean callback tahan restart, fallback manual.
- **Keandalan Android/Termux:** proses bisa dibunuh sistem. Mitigasi: wake-lock, pengecualian baterai, Watchdog Relay Bridge. Bila tidak stabil di uji 2 minggu → kandidat app native (P2).
- **Relay Bridge berperan ganda** (WA relay + pembayaran): perubahan tidak boleh merusak WA relay.
- **Format notifikasi DANA berubah:** parser gagal → masuk unmatched (tidak hilang), raw text disimpan.
- **Kebijakan DANA:** konversi QRIS statis ke dinamis dan otomasi notifikasi tidak resmi; akun berpotensi dibatasi. Diterima untuk skala kecil.
- **Pemalsuan notifikasi:** HP tidak lagi khusus (ada `ai-wa`, WA). Mitigasi: hanya paket `id.dana` user 0 yang diproses, webhook hanya di `127.0.0.1` dengan token, tidak diekspos lewat tunnel.
- **Pemindahan DNS `notakilat.my.id` ke Cloudflare** menyentuh domain yang sedang dipakai; eksekusi oleh Ops dengan konfirmasi user.
- **Batas akun DANA** (saldo/transaksi masuk bulanan): pemilik cek tipe akun (Premium).

## 9. Lokasi backend (keputusan user, ADR-0004)
**Keputusan:** seluruh qr-notifier jalan di **HP Android** (Samsung A04e, Termux, Python stdlib + `segno`). Tidak memakai VPS/Dokploy. Backend CekServis memanggil HP lewat Cloudflare Tunnel `https://qr.notakilat.my.id`; hanya `POST /api/v1/transactions`, `GET /api/v1/transactions/{id}`, `/healthz` yang diekspos.
- Menggantikan keputusan v1.0 (backend di VPS). Kekhawatiran v1.0 (satu titik gagal, Termux dibunuh, HP mati tidak bisa alert) dijawab di R6, R13, dan §8.
- Logika inti (QRIS, kode unik, parsing, matching, HMAC) tetap portabel; bila nanti perlu pindah ke VPS, kodenya sama.
- **Mode Lokal** (QR di layar HP untuk jualan tatap muka) tetap P2.

## 10. Open questions
Untuk engineering: lihat "Open questions for engineering" di `docs/product/backlog.md`.
Untuk user: tidak ada yang memblokir. Konfirmasi pemindahan nameserver dilakukan Ops tepat sebelum eksekusi. R10 sudah terbukti. Sampel transfer DANA→DANA (R9, tidak memblokir), volume §3, dan stabilitas Termux divalidasi selama uji 2 minggu.
