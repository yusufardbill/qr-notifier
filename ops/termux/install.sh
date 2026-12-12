#!/data/data/com.termux/files/usr/bin/bash
# Pasang tunnel qr-notifier di Termux. Jalankan:  bash ~/storage/downloads/qr-notifier-ops/install.sh
# Aman dijalankan ulang (idempotent). Tidak menyentuh ~/ai-wa.
set -e
SRC=~/storage/downloads/qr-notifier-ops
DST=~/qr-notifier-ops

pkg install -y cloudflared curl python
mkdir -p "$DST/logs"
cp "$SRC/tunnel.sh" "$SRC/autostart.sh" "$SRC/setup-tunnel.sh" "$DST/"
chmod +x "$DST/tunnel.sh" "$DST/setup-tunnel.sh"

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

cloudflared --version
echo ">> Terpasang. Langkah berikutnya (sekali):  bash ~/qr-notifier-ops/setup-tunnel.sh"
