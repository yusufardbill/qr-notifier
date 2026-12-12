# Disource dari ~/.bashrc (setelah tunnel & app, SEBELUM ai-wa). Menyalakan guard.sh di background kalau belum jalan.
_qrg_pid=~/qr-notifier-ops/guard.pid
if [ -f "$_qrg_pid" ] && grep -qa "guard.sh" "/proc/$(cat "$_qrg_pid")/cmdline" 2>/dev/null; then
  :  # guard sudah jalan
else
  nohup bash ~/qr-notifier-ops/guard.sh >/dev/null 2>&1 &
  echo $! > "$_qrg_pid"
fi
unset _qrg_pid
