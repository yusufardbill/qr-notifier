# ADR-0003: Hosting untuk dogfooding

Status: **Superseded** oleh ADR-0004 (backend di HP Android) | Tanggal: 2026-12-12

## Konteks
QR yang dicetak butuh URL stabil selamanya. Quick tunnel gratis berganti URL. Render/Railway free tier
tidur saat idle dan disk tidak persisten (melanggar target 10 detik dan menghapus SQLite).

## Keputusan (usulan)
- Development: lokal + quick tunnel; QR tidak dicetak.
- Dogfooding: VM Oracle Cloud Always Free + subdomain DuckDNS + Caddy (HTTPS otomatis) + systemd,
  backup SQLite harian. Fallback bila pendaftaran Oracle terhambat: VPS kecil (~Rp50-80 rb/bln, perkiraan).

## Konsekuensi
QR dogfooding baru dicetak setelah `BASE_URL` final. Aplikasi tetap portabel, jadi pindah hosting tidak mengubah kode.
