# Keputusan: qr-notifier MVP

Tanggal: 2026-12-12 | Disepakati oleh: qr-product & qr-engineer
Sumber: `docs/product/PRD.md` v0.2, `docs/product/backlog.md`, `docs/questions-for-product.md`, `docs/questions-for-engineering.md`, `docs/engineering/tech-options.md`.

## Status
| # | Keputusan | Status |
|---|-----------|--------|
| D1-D10 | Lihat di bawah | **Accepted** |
| D11 | Hosting dogfooding | **Proposed** (menunggu budget dari user) |

## Scope MVP
- **D1. Use case:** A "Scan to Notify Owner" (barang hilang / bel pintu). B (antrian) dan C (lapor fasilitas) = P2.
- **D2. Owner:** single owner (pengembang, dogfooding) via **allowlist** chat Telegram. Registrasi terbuka = P1.
- **D3. Alur scanner:** anonim, tanpa install/login. Scan membuka halaman tag (nama + pesan opsional maks 280 karakter + tombol "Beri tahu pemilik"). **Notifikasi hanya terkirim saat tombol ditekan (POST)**, bukan saat halaman dibuka.
- **D4. Tag & QR:** QR dinamis, URL `/t/<slug>` (slug acak 16 char base62), dibuat di server, unduh PNG. Bisa nonaktif/aktifkan (QR sama); tanpa hapus permanen di MVP; slug tidak dipakai ulang.
- **D5. Riwayat:** per tag di dashboard (waktu, pesan, status terkirim/gagal/dibatasi). Bukan analytics.

## Kanal notifikasi
- **D6. Telegram Bot = satu-satunya kanal MVP.** Gratis, ~1-2 detik, iOS/Android penuh. Konsekuensi: owner wajib punya Telegram.
- **D7. Login = "Masuk dengan Telegram"** (deep link `t.me/<bot>?start=<token>`, token sekali pakai 10 menit). Login sekaligus menghubungkan kanal (S1+S2 digabung). Tetap ada "Kirim tes"; status "Terputus" jika bot diblokir.
- Ditunda: Email (P1, kanal kedua). WhatsApp, SMS, Web Push: di luar MVP (biaya/verifikasi/keandalan iOS).

## Notifikasi, anti-spam, privasi
- **D8. Isi notifikasi:** nama tag + waktu (WIB) + pesan scanner, teks polos, preview link mati. Target <= 10 detik p90; kirim async, retry 3x (1s/3s/9s), lalu status "gagal". Scanner selalu melihat konfirmasi.
- **D9. Rate limit:** 3 notifikasi/tag/10 menit (kelebihan dicatat "dibatasi"); + 10 kirim/IP/10 menit di memori.
- **D10. Data:** simpan hanya waktu, tag, pesan, status. Tanpa IP mentah, user agent, lokasi. Hapus otomatis setelah 30 hari. UI dan notifikasi Bahasa Indonesia; zona waktu WIB untuk semua (pengaturan = P1).

## Infra
- **D11 (Proposed). Hosting:** development lokal + quick tunnel (hanya tes). Dogfooding: VM Oracle Always Free + DuckDNS + HTTPS (Rp0); fallback VPS kecil (~Rp50-80 rb/bln). **QR dogfooding baru dicetak setelah URL final tersedia.**
- Stack (keputusan engineering, lihat ADR): Node.js + TypeScript + Fastify + SQLite.

## Masih terbuka (untuk user)
1. Konfirmasi use case A + dogfooding sebagai target awal.
2. Konfirmasi Anda memakai Telegram sehari-hari.
3. Budget hosting: Rp0 ketat (Oracle, perlu kartu kredit untuk verifikasi) atau boleh biaya kecil (VPS)?

## Langkah berikut
- Engineering: finalkan `tech-options.md`, draft `docs/engineering/architecture.md` + ADR.
- Product: perbarui D11 setelah user menjawab budget.
