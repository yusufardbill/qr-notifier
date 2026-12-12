# qr-notifier

Backend pembayaran QRIS DANA pribadi untuk aplikasi Shazia Dev (CekServis dulu). Jalan di **HP Android**
(Termux), bukan VPS. Lihat `docs/engineering/adr/0004-backend-on-android-phone.md`.

```
backend CekServis ─POST /api/v1/transactions─▶ qr.notakilat.my.id ─(Cloudflare Tunnel)─▶ HP: qr-notifier 127.0.0.1:8766
pembeli bayar QRIS ─▶ notifikasi DANA ─▶ Relay Bridge ─POST /webhook─▶ qr-notifier ─callback HMAC─▶ CekServis
```

- Kontrak API untuk aplikasi klien: `docs/engineering/api-contract.md`
- Arsitektur: `docs/engineering/architecture.md`
- Tunnel & monitoring (Ops): `docs/ops/runbook-tunnel-hp.md`

Stack: Python 3 standard library + `segno` (gambar QR). SQLite. Tanpa framework.

## Development (Mac/Linux)

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -t .     # semua test
```

Jalan lokal:
```bash
cp .env.example .env && chmod 600 .env
.venv/bin/python -m qrnotifier gen-secret               # untuk LISTENER_TOKEN, api key, hmac_secret
.venv/bin/python -m qrnotifier hash-key <api_key>       # isi ke CLIENTS.api_key_sha256
# isi QRIS_STATIC, LISTENER_TOKEN, CLIENTS di .env
.venv/bin/python -m qrnotifier serve
curl http://127.0.0.1:8766/healthz
```

## CLI (fallback manual, S5)

```bash
python -m qrnotifier create-order 20000          # order tes, tampilkan nominal + QR di terminal
python -m qrnotifier status <order_id>
python -m qrnotifier list-unmatched              # pembayaran yang belum tertaut
python -m qrnotifier link <payment_id> <order_id>
python -m qrnotifier mark-paid <order_id>
python -m qrnotifier resend-callback <order_id>  # dikirim oleh proses `serve` yang sedang jalan
```

## Pasang di HP (Termux)

ADB tidak bisa menjalankan perintah di dalam Termux, jadi langkah ini diketik langsung di HP.

1. Salin repo ke HP, mis. dari Mac:
   `adb push qrnotifier requirements.txt termux .env.example /sdcard/Download/qr-notifier/`
   lalu di Termux: `mkdir -p ~/qr-notifier && cp -r ~/storage/downloads/qr-notifier/. ~/qr-notifier/`
2. `cd ~/qr-notifier && pip install -r requirements.txt`
3. `cp .env.example .env && chmod 600 .env && nano .env` (isi semua nilai; jangan lewat chat/repo)
4. Tes: `python -m qrnotifier create-order 1000`
5. Autostart: tambahkan ke `~/.bashrc` **sebelum** baris autostart ai-wa (dan setelah baris tunnel Ops):
   `[ -f ~/qr-notifier/termux/autostart.sh ] && . ~/qr-notifier/termux/autostart.sh`
6. Log: `tail -f ~/qr-notifier/logs/qr-notifier.log`

Relay Bridge perlu update agar mengirim notifikasi DANA ke `/webhook` (architecture.md §7, belum dikerjakan).

## Status

- Selesai: buat order + QRIS dinamis + kode unik, reuse `external_ref`, matching nominal (tepat waktu / late /
  unmatched / bayar dobel / dedup), callback HMAC + retry, heartbeat, healthchecks, CLI manual.
- **Parser notifikasi DANA masih provisional**: menunggu contoh teks asli dari uji E2E. Sampai itu, hanya teks
  yang jelas "uang masuk" yang dicocokkan otomatis; sisanya masuk `list-unmatched` (tidak hilang).
