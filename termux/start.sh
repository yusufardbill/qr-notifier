#!/data/data/com.termux/files/usr/bin/bash
# Jalankan qr-notifier di Termux dengan loop restart (pola sama dengan ai-wa/start.sh).
cd "$(dirname "$0")/.."
mkdir -p logs
termux-wake-lock 2>/dev/null || true

port_busy() {
  python -c "import socket,sys; s=socket.socket(); s.settimeout(1); sys.exit(0 if s.connect_ex(('127.0.0.1',8766))==0 else 1)" 2>/dev/null
}

while true; do
  # Rotasi log sederhana: simpan 1 generasi, maks ~5 MB (sama dengan ops/termux/tunnel.sh).
  if [ -f logs/qr-notifier.log ] && [ "$(wc -c < logs/qr-notifier.log)" -gt 5000000 ]; then
    mv logs/qr-notifier.log logs/qr-notifier.log.1
  fi
  # Port sudah dipakai proses lain (mis. loop kedua dari autostart yang dobel): keluar, jangan crash-loop.
  if port_busy; then
    echo "$(date '+%F %T') port 8766 sudah dipakai proses lain, loop ini berhenti" >> logs/qr-notifier.log
    exit 0
  fi
  python -m qrnotifier serve >> logs/qr-notifier.log 2>&1
  echo "$(date '+%F %T') qr-notifier berhenti ($?), restart 5 detik" >> logs/qr-notifier.log
  sleep 5
done
