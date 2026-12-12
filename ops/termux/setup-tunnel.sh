#!/data/data/com.termux/files/usr/bin/bash
# Sekali saja, setelah install.sh: buat named tunnel lokal (tanpa Zero Trust/dashboard).
# Jalankan:  bash ~/qr-notifier-ops/setup-tunnel.sh
# Aman dijalankan ulang: tunnel/DNS yang sudah ada dipakai ulang.
set -e
NAME=qr-notifier
HOST=qr.notakilat.my.id
OPS=~/qr-notifier-ops
CF=~/.cloudflared

# 1. Login: buka URL yang muncul di browser HP, login Cloudflare, pilih zona notakilat.my.id -> Authorize.
if [ ! -f "$CF/cert.pem" ]; then
  echo ">> Login Cloudflare. Salin URL di bawah ke browser HP kalau tidak terbuka otomatis."
  cloudflared tunnel login
fi

# 2. Buat tunnel kalau belum ada.
if ! cloudflared tunnel info "$NAME" >/dev/null 2>&1; then
  cloudflared tunnel create "$NAME"
fi
UUID=$(cloudflared tunnel list -n "$NAME" -o json | python -c 'import sys,json; print(json.load(sys.stdin)[0]["id"])')
CRED="$CF/$UUID.json"
[ -f "$CRED" ] || { echo "!! Kredensial $CRED tidak ada (tunnel dibuat di perangkat lain?). Hapus tunnel lalu ulangi."; exit 1; }
chmod 600 "$CRED"

# 3. CNAME qr.notakilat.my.id -> <UUID>.cfargotunnel.com (proxied).
cloudflared tunnel route dns "$NAME" "$HOST" || echo "(route dns gagal/sudah ada, lanjut)"

# 4. Config + aturan path. Hanya API transaksi dan /healthz yang diteruskan, sisanya 404.
cat > "$OPS/config.yml" <<EOF
tunnel: $UUID
credentials-file: $CRED
no-autoupdate: true
ingress:
  - hostname: $HOST
    path: ^/(api/v1/transactions(/[^/]*)?|healthz)\$
    service: http://127.0.0.1:8766
  - service: http_status:404
EOF

echo ">> Validasi aturan:"
cloudflared tunnel --config "$OPS/config.yml" ingress validate
for p in /api/v1/transactions /api/v1/transactions/abc /healthz /webhook /heartbeat /; do
  printf "  %-28s -> " "$p"; cloudflared tunnel --config "$OPS/config.yml" ingress rule "https://$HOST$p" 2>&1 | grep -E -o "service: .*|http_status:404" | head -1
done

# 5. cert.pem = izin kelola tunnel & DNS akun. Tidak dibutuhkan untuk menjalankan tunnel.
echo
echo ">> Selesai. Tunnel $NAME ($UUID)."
echo ">> Disarankan hapus sertifikat akun dari HP:  rm ~/.cloudflared/cert.pem"
echo "   (login ulang hanya kalau perlu membuat/menghapus tunnel atau route DNS lagi)"
echo ">> Nyalakan:  . ~/qr-notifier-ops/autostart.sh"
