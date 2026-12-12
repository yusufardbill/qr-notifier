#!/data/data/com.termux/files/usr/bin/bash
# Sekali saja: buat ~/qr-notifier/.env dengan secret acak yang dibuat DI HP (tidak pernah keluar lewat chat/repo).
# Input (dihapus setelah dibaca): ~/storage/downloads/qr-notifier-ops/app-values.env berisi
#   QRIS_STATIC='...'  CALLBACK_URL='https://...'  HC_APP='https://hc-ping.com/...'
# Output:
#   ~/qr-notifier/.env                   (chmod 600) konfigurasi app; API key hanya disimpan hash-nya
#   ~/qr-notifier/handover-secrets.txt   (chmod 600) nilai mentah untuk backend CekServis + Relay Bridge
set -e
APP=~/qr-notifier
VALS=~/storage/downloads/qr-notifier-ops/app-values.env

[ -f "$APP/.env" ] && { echo "!! $APP/.env sudah ada, tidak ditimpa. Hapus dulu kalau memang mau buat ulang."; exit 1; }
[ -f "$VALS" ] || { echo "!! $VALS tidak ada"; exit 1; }
. "$VALS"
rm -f "$VALS"

cd "$APP"
LT=$(python -m qrnotifier gen-secret)
KEY=$(python -m qrnotifier gen-secret)
HMAC=$(python -m qrnotifier gen-secret)
HASH=$(python -m qrnotifier hash-key "$KEY")

umask 077
cat > .env <<EOF
# Dibuat ops/termux/setup-app-env.sh $(date '+%F %T'). JANGAN commit / kirim lewat chat.
PORT=8766
DATABASE_PATH=./data/qr.db
QRIS_STATIC=$QRIS_STATIC
LISTENER_TOKEN=$LT
CLIENTS={"cekservis":{"api_key_sha256":"$HASH","callback_url":"$CALLBACK_URL","hmac_secret":"$HMAC"}}
DANA_USER_ID=0
HEALTHCHECKS_PING_URL=$HC_APP
EOF

cat > handover-secrets.txt <<EOF
# Salin ke tujuan masing-masing, lalu HAPUS file ini:  rm ~/qr-notifier/handover-secrets.txt
# 1) Env backend CekServis (Dokploy):
QR_NOTIFIER_BASE_URL=https://qr.notakilat.my.id
QR_NOTIFIER_API_KEY=$KEY
QR_NOTIFIER_HMAC_SECRET=$HMAC
# 2) Relay Bridge (token Bearer untuk /webhook dan /heartbeat):
LISTENER_TOKEN=$LT
EOF
chmod 600 .env handover-secrets.txt

python -c "from qrnotifier import config; c=config.load(); print('config OK, clients:', list(c.clients), 'port', c.port)"
echo ">> .env dibuat. Nilai untuk CekServis/Relay Bridge: ~/qr-notifier/handover-secrets.txt"
