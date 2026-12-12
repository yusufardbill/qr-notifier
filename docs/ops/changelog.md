# Changelog infra

## 2026-12-12
- Snapshot zona DNS `notakilat.my.id` di Rumahweb (lihat runbook §1a). DNSSEC tidak aktif.
- Dibuat script Termux `ops/termux/` (install, autostart, loop tunnel + ping e2e) dan runbook tunnel.
- Runbook §3: dicatat celah Watchdog (hanya cek 8765). Engineer akan memperluasnya ke 8766.
- Runbook disesuaikan dengan app dari Engineer: urutan `.bashrc`, arti alert healthchecks (ping app POST + `/fail` saat listener diam), 503 = SQLite.
- Zona `notakilat.my.id` ditambahkan ke Cloudflare Free oleh user (NS `amber`/`bryce.ns.cloudflare.com`, status Pending). Record dicek identik dengan Rumahweb, semua DNS only.
- **NS diganti ke Cloudflare** (dikonfirmasi user; dikerjakan user di Clientzone Rumahweb). Registry PANDI: `AMBER/BRYCE.NS.CLOUDFLARE.COM`, updated 2026-12-12T03:24:36Z. Resolver publik masih cache NS Rumahweb (TTL ≤ 6 jam); isi kedua zona identik. Web @/www/dev 200, MX/SPF benar. Rollback: NS kembali ke `nsid1-4.rumahweb.*`, zona Rumahweb tidak dihapus (simpan s/d ≥ 2026-12-19).
- **Belum dieksekusi:** verifikasi zona Active, tunnel, pemasangan di HP, check healthchecks.io.
  Menunggu tindakan/konfirmasi user.
- Path tunnel diganti ke API gaya QRISGate (permintaan Engineer): regex `^/(api/v1/transactions(/[^/]*)?|healthz)$`. Tunnel di dashboard belum dibuat, jadi belum ada yang perlu diubah di sana.
