#!/data/data/com.termux/files/usr/bin/bash
# Guard: pastikan tunnel, app qr-notifier (8766), dan ai-wa (8765) hidup; nyalakan yang mati.
# Menutup celah "proses mati tapi Termux masih hidup" (Watchdog Relay Bridge hanya membuka Termux).
#   bash guard.sh          -> loop tiap 60 detik (dijalankan autostart-guard.sh dari ~/.bashrc)
#   bash guard.sh once     -> cek sekali lalu keluar (untuk Watchdog via RUN_COMMAND / manual)
# Tidak mengubah file ai-wa; ai-wa yang dinyalakan guard jalan di background, log ke ~/ai-wa/ai-wa.log.
set -m   # job control: proses yang dinyalakan dapat process group sendiri (supaya `kill -- -PID` di runbook jalan)
OPS=~/qr-notifier-ops
mkdir -p "$OPS/logs"
log() { echo "[guard] $(date '+%F %T') $*" >> "$OPS/logs/guard.log"; }

port_up() {
  python -c "import socket,sys; s=socket.socket(); s.settimeout(2); sys.exit(0 if s.connect_ex(('127.0.0.1',$1))==0 else 1)" 2>/dev/null
}
# ada proses yang cmdline-nya cocok regex $1 ? (pakai pola [x]yz agar grep tidak menemukan dirinya sendiri)
proc_running() {
  local f
  for f in /proc/[0-9]*/cmdline; do
    [ "$f" = "/proc/$$/cmdline" ] && continue
    grep -qaE -- "$1" "$f" 2>/dev/null && return 0
  done
  return 1
}

check() {
  if ! proc_running "qr-notifier-ops/[t]unnel.sh"; then
    log "tunnel mati, menyalakan"; . "$OPS/autostart.sh" >/dev/null 2>&1
  fi
  if ! proc_running "qr-notifier/termux/[s]tart.sh" && ! port_up 8766; then
    log "app qr-notifier mati, menyalakan"; . ~/qr-notifier/termux/autostart.sh >/dev/null 2>&1
  fi
  if ! proc_running "ai-wa/[s]tart.sh" && ! port_up 8765; then
    log "ai-wa mati, menyalakan di background"
    nohup bash ~/ai-wa/start.sh >> ~/ai-wa/ai-wa.log 2>&1 &
  fi
}

# rotasi log guard (~1 MB)
[ -f "$OPS/logs/guard.log" ] && [ "$(wc -c < "$OPS/logs/guard.log")" -gt 1000000 ] && mv "$OPS/logs/guard.log" "$OPS/logs/guard.log.1"

if [ "$1" = "once" ]; then
  check
  . "$OPS/autostart-guard.sh"   # pastikan loop guard sendiri juga jalan (mis. dipanggil Watchdog setelah Termux dibunuh)
  exit 0
fi

log "guard mulai (pid $$)"
sleep 60   # beri waktu autostart di ~/.bashrc (terutama ai-wa foreground) menyala dulu
while true; do
  check
  sleep 60
done
