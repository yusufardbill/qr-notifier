# ADR-0005: Layar riwayat transaksi di Relay Bridge

Status: Accepted (user, 2026-12-12) | Tanggal: 2026-12-12 | Owner: Engineering

## Konteks
User minta "APK untuk monitoring riwayat transaksi yang ditangkap qr-notifier, simple aja". PRD v1.1 menaruh
"dashboard web admin" di luar scope (cukup CLI + API). Sampai sekarang riwayat hanya bisa dilihat lewat CLI di
Termux (`status`, `list-unmatched`).

## Keputusan
1. **Tambah layar "Riwayat" di Relay Bridge (v1.4)**, bukan APK baru. Relay Bridge sudah terpasang, sudah
   menyimpan `LISTENER_TOKEN`, sudah bicara ke `127.0.0.1:8766`, dan sudah punya pipeline CI + kunci tanda tangan.
   APK terpisah berarti keystore, CI, dan penyimpanan token kedua tanpa manfaat tambahan.
2. **Endpoint `GET /admin/history`** di qr-notifier, **hanya baca**: ringkasan hari ini (WIB), transaksi terbaru,
   dan pembayaran yang ditangkap (cocok / tidak cocok + alasannya).
3. **Auth: Bearer `LISTENER_TOKEN`**, bukan API key aplikasi (aplikasi klien tidak boleh melihat transaksi app
   lain). Endpoint tidak dibuka ke internet: ingress tunnel hanya meneruskan `/api/v1/transactions*` dan
   `/healthz`; `/admin/*` sudah diuji 404 di Cloudflare (runbook Ops).
4. **Tidak ada aksi** (link / mark-paid / resend) dari layar ini. Aksi tetap lewat CLI, supaya kesalahan tap tidak
   bisa menandai lunas.
5. Notifikasi promo DANA (`note = noise`) tidak ditampilkan.

## Alternatif yang ditolak
- Halaman web admin lewat tunnel: membuka permukaan serangan dari internet untuk data keuangan.
- APK baru khusus monitoring: lihat poin 1.
- Membaca SQLite langsung dari APK: file ada di sandbox Termux, tidak bisa dibaca app lain.

## Konsekuensi
- `LISTENER_TOKEN` sekarang juga memberi akses baca riwayat. Siapa pun yang memegangnya sudah bisa memalsukan
  notifikasi, jadi risikonya tidak bertambah berarti.
- Perubahan scope PRD ("dashboard admin" → layar riwayat hanya-baca di HP) perlu dicatat PM.
