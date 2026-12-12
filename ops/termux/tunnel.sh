#!/data/data/com.termux/files/usr/bin/bash
# Loop cloudflared (named tunnel qr.notakilat.my.id) + ping end-to-end ke healthchecks.io.
# Dijalankan di background oleh ~/qr-notifier-ops/autostart.sh. Jangan jalankan dua kali.
cd "$(dirname "$0")" || exit 1
mkdir -p logs
set -a; . ./.env; set +a          # CF_TUNNEL_TOKEN, HEALTHCHECKS_TUNNEL_PING_URL (opsional)
termux-wake-lock 2>/dev/null || true

if [ -z "$CF_TUNNEL_TOKEN" ]; then
  echo "[tunnel] CF_TUNNEL_TOKEN kosong di ~/qr-notifier-ops/.env, berhenti." >> logs/tunnel.log
  exit 1
fi

# Ping e2e: cek https://qr.notakilat.my.id/healthz lewat Cloudflare (app + tunnel + internet).
# Hanya jalan kalau HEALTHCHECKS_TUNNEL_PING_URL diisi (isi setelah app qr-notifier hidup).
e2e_loop() {
  while true; do
    if [ -n "$HEALTHCHECKS_TUNNEL_PING_URL" ]; then
      if curl -fsS -m 10 -o /dev/null https://qr.notakilat.my.id/healthz; then
        curl -fsS -m 10 --retry 3 -o /dev/null "$HEALTHCHECKS_TUNNEL_PING_URL"
      else
        curl -fsS -m 10 --retry 3 -o /dev/null "$HEALTHCHECKS_TUNNEL_PING_URL/fail"
      fi
    fi
    sleep 300
  done
}
e2e_loop &

export TUNNEL_TOKEN="$CF_TUNNEL_TOKEN"   # lewat env, supaya token tidak kelihatan di `ps`
while true; do
  # rotasi log sederhana: simpan 1 generasi, maks ~5 MB
  if [ -f logs/cloudflared.log ] && [ "$(wc -c < logs/cloudflared.log)" -gt 5000000 ]; then
    mv logs/cloudflared.log logs/cloudflared.log.1
  fi
  echo "[tunnel] $(date '+%F %T') start cloudflared" >> logs/tunnel.log
  cloudflared tunnel --no-autoupdate --loglevel info run >> logs/cloudflared.log 2>&1
  echo "[tunnel] $(date '+%F %T') cloudflared keluar ($?), restart 10 detik" >> logs/tunnel.log
  sleep 10
done
