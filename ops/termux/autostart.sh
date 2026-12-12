# Disource dari ~/.bashrc SEBELUM baris ai-wa (autostart ai-wa memblokir shell).
# Menyalakan tunnel di background kalau belum jalan. Tidak memblokir shell.
_qrops_pid=~/qr-notifier-ops/tunnel.pid
if [ -f "$_qrops_pid" ] && grep -qa "tunnel.sh" "/proc/$(cat "$_qrops_pid")/cmdline" 2>/dev/null; then
  :  # tunnel sudah jalan
else
  echo "[qr-ops] menyalakan cloudflared tunnel..."
  nohup bash ~/qr-notifier-ops/tunnel.sh >/dev/null 2>&1 &
  echo $! > "$_qrops_pid"
fi
unset _qrops_pid
