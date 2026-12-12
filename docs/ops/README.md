# Ops qr-notifier

| Dokumen | Isi |
|---|---|
| [runbook-tunnel-hp.md](runbook-tunnel-hp.md) | Pindah NS notakilat.my.id ke Cloudflare, tunnel `qr.notakilat.my.id` → HP, autostart Termux, healthchecks.io |
| [changelog.md](changelog.md) | Catatan perubahan infra |

Script untuk HP ada di repo `ops/termux/`.

Aksi produksi yang wajib dikonfirmasi user dulu: ganti nameserver, ubah/hapus record DNS yang sedang dipakai,
ubah `.env` HP produksi, rotasi token/secret, stop proses di HP.
