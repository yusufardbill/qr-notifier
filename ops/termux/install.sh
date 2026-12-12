#!/data/data/com.termux/files/usr/bin/bash
# Pasang tunnel qr-notifier di Termux. Jalankan:  bash ~/storage/downloads/qr-notifier-ops/install.sh
# Aman dijalankan ulang (idempotent). Tidak menyentuh ~/ai-wa.
set -e
SRC=~/storage/downloads/qr-notifier-ops
DST=~/qr-notifier-ops

pkg install -y cloudflared curl
mkdir -p "$DST/logs"
cp "$SRC/tunnel.sh" "$SRC/autostart.sh" "$DST/"
chmod +x "$DST/tunnel.sh"

if [ ! -f "$DST/.env" ]; then
  cp "$SRC/env.example" "$DST/.env"
  chmod 600 "$DST/.env"
  echo ">> Isi CF_TUNNEL_TOKEN di $DST/.env  (nano $DST/.env)"
fi

# Sisipkan autostart di BARIS PERTAMA ~/.bashrc (sebelum autostart ai-wa yang memblokir).
LINE='[ -f ~/qr-notifier-ops/autostart.sh ] && . ~/qr-notifier-ops/autostart.sh'
touch ~/.bashrc
if ! grep -qF "qr-notifier-ops/autostart.sh" ~/.bashrc; then
  if [ -s ~/.bashrc ]; then sed -i "1i $LINE" ~/.bashrc; else echo "$LINE" > ~/.bashrc; fi
fi

cloudflared --version
echo ">> Selesai. Setelah .env diisi: tutup & buka ulang Termux, atau jalankan:  . ~/qr-notifier-ops/autostart.sh"
