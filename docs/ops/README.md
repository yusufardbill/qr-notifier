# Ops qr-notifier

| Dokumen | Isi |
|---|---|
| [runbook-tunnel-hp.md](runbook-tunnel-hp.md) | Pindah NS notakilat.my.id ke Cloudflare, tunnel `qr.notakilat.my.id` → HP, autostart Termux, healthchecks.io |
| [changelog.md](changelog.md) | Catatan perubahan infra |
| [test-e2e-2026-12-12.md](test-e2e-2026-12-12.md) | Hasil tes E2E pertama di HP + validasi asumsi PRD |

Script untuk HP ada di repo `ops/termux/`.

Aksi produksi yang wajib dikonfirmasi user dulu: ganti nameserver, ubah/hapus record DNS yang sedang dipakai,
ubah `.env` HP produksi, rotasi token/secret, stop proses di HP.
