# Disource dari ~/.bashrc, SETELAH baris tunnel Ops dan SEBELUM baris autostart ai-wa (ai-wa memblokir shell).
# Menyalakan loop qr-notifier di background kalau belum jalan. Tidak memblokir shell.
# Pidfile mencegah loop dobel saat .bashrc disource dua kali; start.sh juga keluar kalau port sudah dipakai.
_qrn_pid=~/qr-notifier/logs/start.pid
mkdir -p ~/qr-notifier/logs
if [ -f "$_qrn_pid" ] && grep -qa "qr-notifier/termux/start.sh" "/proc/$(cat "$_qrn_pid")/cmdline" 2>/dev/null; then
  :  # loop qr-notifier sudah jalan
else
  echo "[autostart] menyalakan qr-notifier di background"
  nohup bash ~/qr-notifier/termux/start.sh > /dev/null 2>&1 &
  echo $! > "$_qrn_pid"
fi
unset _qrn_pid
