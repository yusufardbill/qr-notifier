# Keputusan: qr-notifier — Pembayaran QRIS DANA

Tanggal: 2026-12-12 | Diputuskan oleh: Product (mandat penuh dari user); D2, D5, D8, D10, D14, D15 oleh user lewat ADR-0004
Sumber: `docs/product/PRD.md` v1.1, `docs/product/backlog.md`, `docs/engineering/adr/0004-backend-on-android-phone.md`.
ADR-0002 dan ADR-0003 berstatus Superseded oleh ADR-0004.

| # | Keputusan |
|---|---|
| D1 | **Pivot:** MVP sekarang = pembayaran QRIS DANA otomatis. MVP lama "Scan to Notify Owner" diarsipkan di `docs/archive/scan-to-notify/`. |
| D2 | **(Diubah 2026-12-12, ADR-0004)** Seluruh qr-notifier jalan di **HP Android** (Samsung A04e) di Termux, Python stdlib (+ `segno` untuk gambar QR). **Tidak ada VPS/Dokploy.** Backend CekServis memanggil HP lewat Cloudflare Tunnel `https://qr.notakilat.my.id`. |
| D3 | Kode unik 1–999 **ditambahkan** ke harga, ditampilkan jelas ke pembeli. |
| D4 | TTL 15 menit + grace 30 menit (nominal tetap dicadangkan; bayar telat → PAID `late`). |
| D5 | **(Diubah 2026-12-12, ADR-0004)** **Tidak ada** halaman bayar publik `/pay/{id}` di HP; trafik pembeli tidak boleh lewat HP. `POST /orders` mengembalikan string QRIS, nominal, `expires_at`, dan gambar QR SVG (data URI). CekServis yang menampilkan QR, nominal, hitung mundur, dan status. |
| D6 | `POST /orders` dilindungi API key per aplikasi; webhook dilindungi token Bearer terpisah dan hanya listen di `127.0.0.1`; HTTPS wajib (dari tunnel). |
| D7 | Tidak ada pembayaran yang dibuang: tidak cocok / bayar dobel → `unmatched_payments` + CLI untuk tautkan manual. |
| D8 | **(Diubah 2026-12-12, ADR-0004)** Alert "HP/qr-notifier/listener mati" dikirim oleh **healthchecks.io** (dead-man switch eksternal) bila ping dari HP berhenti > 10 menit, karena HP yang mati tidak bisa mengirim alert sendiri. |
| D9 | Harga Rp1.000–Rp9.999.000. |
| D10 | **(Diubah 2026-12-12, ADR-0004)** Listener = **Relay Bridge** (`com.ucup.relaybridge`, app milik user, sudah terpasang), bukan qrishook. Hanya notifikasi `id.dana` akun utama (user 0) yang diproses; DANA kloningan diabaikan. |
| D11 | Pemakaian personal; pembeli datang dari aplikasi Shazia Dev (CekServis dulu, sebuah **web app**). **Kode unik hanya dikelola qr-notifier.** Frontend web → backend aplikasi → qr-notifier (API key per aplikasi, tidak pernah di frontend). |
| D12 | `external_ref` dari aplikasi klien; order PENDING dengan `external_ref` sama dipakai ulang. |
| D13 | Callback HMAC ke aplikasi klien saat PAID = **P0** (pemberian kuota otomatis), dengan retry yang antreannya tahan restart HP. Polling `GET /orders/{id}` server-ke-server hanya cadangan. UI CekServis polling ke backend CekServis sendiri, **bukan** ke HP. |
| D14 | **(Baru, ADR-0004)** HP = satu titik gagal, diterima. Bila `POST /orders` gagal/timeout, CekServis menampilkan "Pembayaran sedang tidak tersedia" (tidak hang). |
| D15 | **(Baru, ADR-0004)** Lewat tunnel hanya diekspos `POST /orders`, `GET /orders/{id}`, `/healthz`. `/webhook` dan `/heartbeat` tidak bisa diakses dari internet. |

## Asumsi yang wajib divalidasi saat uji E2E
- Nominal di notifikasi DANA = bruto (bukan neto setelah MDR).
- Format teks notifikasi QRIS bisa dibedakan dari transfer DANA biasa.
- Termux + Relay Bridge di Samsung A04e stabil selama uji 2 minggu (bila tidak: kandidat app Android native, P2).
