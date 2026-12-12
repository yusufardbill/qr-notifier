#!/data/data/com.termux/files/usr/bin/bash
# Pasang tunnel qr-notifier di Termux. Jalankan:  bash ~/storage/downloads/qr-notifier-ops/install.sh
# Aman dijalankan ulang (idempotent). Tidak menyentuh ~/ai-wa.
set -e
SRC=~/storage/downloads/qr-notifier-ops
DST=~/qr-notifier-ops

# Hanya pasang yang belum ada. JANGAN `pkg install` paket yang sudah terpasang: bisa ikut meng-upgrade sebagian
# library (2026-12-12: curl rusak karena libcurl naik tanpa libngtcp2) atau mengganti versi Python ai-wa/app.
for p in cloudflared curl python; do command -v "$p" >/dev/null || pkg install -y "$p"; done
mkdir -p "$DST/logs"
cp "$SRC/tunnel.sh" "$SRC/autostart.sh" "$SRC/setup-tunnel.sh" "$SRC/guard.sh" "$SRC/autostart-guard.sh" "$DST/"
chmod +x "$DST/tunnel.sh" "$DST/setup-tunnel.sh" "$DST/guard.sh"

if [ ! -f "$DST/.env" ]; then
  cp "$SRC/env.example" "$DST/.env"
  chmod 600 "$DST/.env"
fi

# Sisipkan autostart di BARIS PERTAMA ~/.bashrc (sebelum autostart ai-wa yang memblokir).
LINE='[ -f ~/qr-notifier-ops/autostart.sh ] && . ~/qr-notifier-ops/autostart.sh'
touch ~/.bashrc
if ! grep -qF "qr-notifier-ops/autostart.sh" ~/.bashrc; then
  if [ -s ~/.bashrc ]; then sed -i "1i $LINE" ~/.bashrc; else echo "$LINE" > ~/.bashrc; fi
fi
# Guard: sebelum baris ai-wa (kalau ada), selain itu di akhir file.
GLINE='[ -f ~/qr-notifier-ops/autostart-guard.sh ] && . ~/qr-notifier-ops/autostart-guard.sh'
if ! grep -qF "qr-notifier-ops/autostart-guard.sh" ~/.bashrc; then
  if grep -q "ai-wa/autostart.sh" ~/.bashrc; then sed -i "/ai-wa.autostart.sh/i $GLINE" ~/.bashrc; else echo "$GLINE" >> ~/.bashrc; fi
fi

cloudflared --version
echo ">> Terpasang. Langkah berikutnya (sekali):  bash ~/qr-notifier-ops/setup-tunnel.sh"
