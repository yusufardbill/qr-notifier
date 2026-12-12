# PRD: qr-notifier (Draft v0.2)

Status: Draft, diselaraskan dengan engineering | Tanggal: 2026-12-12 | Owner: Product
Perubahan v0.2: MVP dipangkas jadi **single owner** (login "Masuk dengan Telegram" + allowlist, tanpa registrasi terbuka), kanal **Telegram Bot** saja, notifikasi hanya terkirim setelah scanner menekan tombol. Keputusan final: `docs/decisions.md`.

## 1. Konteks
Project belajar (mylearning). QR code dipakai untuk memicu notifikasi ke pemilik barang/pintu.

**Assumption:** Tujuan utama adalah belajar membangun produk end-to-end kecil (QR, web, notifikasi), bukan revenue.
**Assumption:** Dikerjakan 1 orang, waktu terbatas, biaya infrastruktur ~Rp0.

## 2. Kandidat use case

| # | Use case | Alur singkat | Kompleksitas | Status |
|---|----------|--------------|--------------|--------|
| A | **Scan to Notify Owner** (barang hilang, bel pintu) | Owner buat tag QR, tempel di barang. Orang lain scan, tulis pesan opsional, tekan tombol; owner dapat notifikasi Telegram. | Rendah | **MVP** |
| B | Antrian / pickup | Pelanggan scan, dapat nomor; operator panggil. | Sedang-Tinggi | P2 |
| C | Lapor masalah fasilitas | QR di lokasi; pengunjung lapor, staf dapat notifikasi. | Rendah-Sedang | P2 |

## 3. Kenapa A
- Satu owner, satu aktor anonim, satu aksi. Paling kecil yang bisa divalidasi.
- Penerima = owner yang sudah dikenal, sehingga kanal (Telegram) di-setup sekali. Di B penerima anonim (web push iOS terbatas).
- Bisa dogfooding sendiri. C adalah generalisasi A; B fase berikutnya.

**Assumption:** Scanner bersedia membuka halaman web dari kamera ponsel tanpa install aplikasi.

## 4. Persona
- **Owner (pengembang sendiri, untuk MVP):** ingin bisa dihubungi tanpa menempel nomor HP di barang. Memakai Telegram.
- **Scanner/penemu (Budi):** menemukan barang atau di depan pintu; ingin membantu cepat tanpa install/login.

**Assumption:** Privasi (nomor HP tidak terpampang) adalah alasan utama memilih QR dibanding stiker nomor telepon.

## 5. Goals & Non-goals

Goals (MVP):
0. Owner (allowlist) masuk dengan Telegram; langkah ini sekaligus menghubungkan kanal notifikasi.
1. Owner membuat tag dan mengunduh QR (PNG).
2. Scanner membuka halaman publik tag, menulis pesan opsional, menekan "Beri tahu pemilik", tanpa login.
3. Owner menerima notifikasi **Telegram** berisi nama tag, waktu (WIB), dan pesan.
4. Owner melihat riwayat per tag dan bisa menonaktifkan/mengaktifkan tag.
5. Rate limit 3 notifikasi/tag/10 menit (+ limit longgar per IP).
6. Antarmuka Bahasa Indonesia, waktu dalam WIB, riwayat disimpan 30 hari.

Non-goals (MVP):
- Registrasi owner terbuka, hapus tag permanen, pengaturan zona waktu (P1).
- Kanal selain Telegram: email (P1); WhatsApp, SMS, Web Push (di luar roadmap dekat).
- Aplikasi native, chat dua arah, lokasi GPS, foto dari scanner.
- Antrian (B), laporan fasilitas (C), analytics, pembayaran.
- Template stiker/logo pada QR.

## 6. Alur MVP
1. Owner klik "Masuk dengan Telegram", tekan Start di bot (login + kanal terhubung), lalu "Kirim tes".
2. Owner membuat tag "Kunci motor", unduh PNG, cetak, tempel.
3. Penemu scan -> halaman "Kunci motor" + kolom pesan (opsional, maks 280) + tombol "Beri tahu pemilik".
4. Tekan tombol -> konfirmasi "Pemilik sudah diberi tahu" -> owner menerima pesan Telegram.
5. Owner cek riwayat, nonaktifkan tag jika hilang/disalahgunakan.

Detail story & acceptance criteria: `docs/product/backlog.md`.

## 7. Metrik keberhasilan (MVP)
| Metrik | Target |
|--------|--------|
| Waktu dari tekan tombol sampai notifikasi Telegram diterima | <= 10 detik (p90) |
| Tingkat keberhasilan pengiriman | >= 95% |
| Waktu scanner dari scan sampai kirim | <= 30 detik, tanpa login |
| Dogfooding | >= 3 tag aktif dipakai sendiri selama 2 minggu |

## 8. Risiko
- **Spam/prank:** mitigasi rate limit per tag; notifikasi butuh tekan tombol (bukan sekadar scan).
- **Privasi:** halaman publik dan URL tidak memuat identitas/kontak owner; IP scanner tidak disimpan mentah.
- **URL tidak stabil:** QR tercetak rusak jika URL berganti. Keputusan: quick tunnel hanya untuk dev; dogfooding di VM Oracle Always Free + DuckDNS (Rp0), fallback VPS kecil. QR dogfooding dicetak setelah URL final ada.
- **Ketergantungan Telegram:** kebijakan API bisa berubah; dispatcher dibuat bisa ganti kanal.

## 9. Open questions
Untuk user (belum dijawab; product memakai asumsi di atas):
1. Setuju use case A dan dogfooding sebagai target awal?
2. Benar Anda memakai Telegram sehari-hari? (MVP bergantung pada ini.)
3. Budget dogfooding: Rp0 ketat (Oracle, butuh kartu kredit untuk verifikasi) atau boleh ~Rp50-80 rb/bln (VPS)?

Untuk engineering: `docs/questions-for-engineering.md`.
