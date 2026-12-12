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
5. Autostart: `~/.bashrc` di HP sudah berisi baris 1 = tunnel (Ops), baris 2 = ai-wa. Baris app harus
   **disisipkan sebagai baris 2** (di antara keduanya), jangan di-append di akhir:
   ```bash
   sed -i '2i [ -f ~/qr-notifier/termux/autostart.sh ] \&\& . ~/qr-notifier/termux/autostart.sh' ~/.bashrc
   head -3 ~/.bashrc    # cek: tunnel, qr-notifier, ai-wa
   ```
6. Log: `tail -f ~/qr-notifier/logs/qr-notifier.log`
7. Relay Bridge (v1.3+): tempel `LISTENER_TOKEN` yang sama di app, tekan **Simpan token**.

Kalau mengetik ke Termux lewat ADB, buka sesi baru dulu (Ctrl+Alt+C). Sesi pertama menjalankan ai-wa di
foreground; jangan kirim tombol ke sana.

Cek dari internet (tunnel Ops sudah live): `curl https://qr.notakilat.my.id/healthz` → `200` bila app jalan,
`502` bila app mati.

## Status

- Selesai: buat order + QRIS dinamis + kode unik, reuse `external_ref`, matching nominal (tepat waktu / late /
  unmatched / bayar dobel / dedup), callback HMAC + retry, heartbeat, healthchecks, CLI manual.
- Relay Bridge v1.3 mengirim notifikasi DANA ke `/webhook` (antrean bila server mati, heartbeat dari Watchdog).
- Parser notifikasi DANA sudah diuji dengan 1 sampel asli ("Rp519 diterima di ...",
  `docs/engineering/dana-notification-samples.md`). Teks yang tidak jelas "uang masuk" tetap masuk
  `list-unmatched` (tidak hilang).
- Belum: uji E2E di HP (install Termux + token Relay Bridge).
