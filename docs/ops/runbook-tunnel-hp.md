# Runbook: Cloudflare Tunnel `qr.notakilat.my.id` → HP listener (Termux)

Dasar: ADR-0004 (HP Android sebagai backend). Pemilik: Ops. Dibuat 2026-12-12.

```
backend CekServis ─HTTPS─▶ Cloudflare (qr.notakilat.my.id) ─tunnel─▶ cloudflared di Termux ─▶ 127.0.0.1:8766 (qr-notifier)
```

| Item | Nilai |
|---|---|
| HP | Samsung A04e SM-A042F, Android 14, ADB serial `R9RW400HKXA` |
| Origin | `http://127.0.0.1:8766` (app Python stdlib, kode milik Engineer) |
| Tunnel | Cloudflare named tunnel `qr-notifier`, **dikelola lokal lewat CLI** (`~/qr-notifier-ops/config.yml`), tanpa Zero Trust |
| Hostname | `qr.notakilat.my.id` |
| Tunnel ID | `0beb01a7-7861-46f2-959a-54bfc114f226` (dibuat 2026-12-12; CNAME `qr` → `<id>.cfargotunnel.com`) |
| Path yang diekspos | `POST /api/v1/transactions`, `GET /api/v1/transactions/{trx_id}`, `GET /healthz` (meniru QRISGate, lihat `docs/engineering/api-contract.md`). Yang lain → 404 |
| File di HP | `~/qr-notifier-ops/` (`tunnel.sh`, `autostart.sh`, `.env`, `logs/`) |
| Sumber script | repo `ops/termux/` |
| Secret | Kredensial tunnel `~/.cloudflared/<UUID>.json` (chmod 600); `HEALTHCHECKS_TUNNEL_PING_URL` di `~/qr-notifier-ops/.env`; `HEALTHCHECKS_PING_URL` di `.env` app. Tidak ada di repo. |

> ADB tidak bisa menjalankan perintah di dalam Termux (`run-as` ditolak, Termux bukan build debuggable).
> Semua langkah "di Termux" harus diketik user langsung di HP. ADB hanya untuk push file ke `/sdcard/Download`.

---

## 1. Pindah nameserver `notakilat.my.id` ke Cloudflare Free

### 1a. Snapshot zona lama (diambil 2026-12-12 dari `nsid1.rumahweb.com`, SOA serial 2026120402)

| Nama | Tipe | Nilai | TTL lama |
|---|---|---|---|
| `notakilat.my.id` | A | `168.231.119.79` | 14400 |
| `www` | A | `168.231.119.79` | 14400 |
| `dev` | A | `168.231.119.79` | 14400 |
| `notakilat.my.id` | MX 10 | `mx1.improvmx.com` | 14400 |
| `notakilat.my.id` | MX 20 | `mx2.improvmx.com` | 14400 |
| `notakilat.my.id` | TXT | `v=spf1 include:spf.improvmx.com include:spf.brevo.com ~all` | 14400 |

- Tidak ada AAAA, CAA, SRV, wildcard. **DNSSEC tidak aktif** (tidak ada DS di parent), jadi ganti NS tidak perlu mematikan DNSSEC dulu.
- `notakilat.my.id`, `www`, dan `dev` melayani HTTPS 200 (`server: gunicorn`) dari 168.231.119.79.
- Cek ini dilakukan dengan menebak nama subdomain umum, jadi belum pasti lengkap. **Wajib dicocokkan** dengan
  daftar di panel DNS Rumahweb (Clientzone → Domain → DNS Management) sebelum ganti NS.

### 1b. Tambah zona di Cloudflare (belum berdampak ke produksi)
1. dash.cloudflare.com → Add a domain → `notakilat.my.id` → paket **Free** → biarkan Cloudflare scan record.
2. Cocokkan hasil scan dengan tabel 1a dan panel Rumahweb. Tambahkan yang kurang.
3. **Semua record A/CNAME diset DNS only (awan abu-abu).** Jangan di-proxy dulu: layanan di 168.231.119.79
   sudah punya sertifikat sendiri, dan proxy bisa mengubah perilaku (SSL mode, challenge Let's Encrypt).
   Mengaktifkan proxy itu keputusan terpisah nanti.
4. Catat 2 nameserver Cloudflare yang diberikan: **`amber.ns.cloudflare.com`**, **`bryce.ns.cloudflare.com`**
   (zona ditambahkan 2026-12-12, paket Free).
5. Verifikasi sebelum ganti NS: bandingkan `dig @nsid1.rumahweb.com` dengan `dig @amber.ns.cloudflare.com` untuk
   semua record di 1a. Hasilnya harus identik, dan A harus mengembalikan `168.231.119.79` (bukan IP Cloudflare = DNS only).
   Dicek 2026-12-12: identik.

### 1c. Ganti NS di registrar ⚠️ AKSI PRODUKSI, minta konfirmasi user tepat sebelum langkah ini
1. Panel Digital Registra → domain `notakilat.my.id` → Nameserver → ganti `nsid1-4.rumahweb.*` dengan 2 NS Cloudflare.
2. **Jangan hapus zona di Rumahweb** selama minimal 7 hari (jalur rollback; selama propagasi resolver bisa memakai NS lama atau baru, isinya harus sama).
3. Tunggu status zona di Cloudflare jadi **Active** (biasanya menit sampai beberapa jam, maks 24–48 jam).

### 1d. Verifikasi setelah ganti NS
```bash
dig +short NS notakilat.my.id @8.8.8.8          # harus NS cloudflare
for n in notakilat.my.id www.notakilat.my.id dev.notakilat.my.id; do dig +short A $n @1.1.1.1; done   # 168.231.119.79
dig +short MX notakilat.my.id @1.1.1.1; dig +short TXT notakilat.my.id @1.1.1.1
for h in notakilat.my.id www.notakilat.my.id dev.notakilat.my.id; do curl -s -o /dev/null -w "$h %{http_code}\n" https://$h; done
```
Uji juga kirim email ke alamat @notakilat.my.id (ImprovMX) dan kirim lewat Brevo kalau dipakai.

**Rollback:** kembalikan NS di Digital Registra ke `nsid1.rumahweb.com`, `nsid2.rumahweb.net`, `nsid3.rumahweb.biz`, `nsid4.rumahweb.org`.

---

## 2. Tunnel lokal via CLI (tanpa Zero Trust)
Dipilih 2026-12-12 karena aktivasi Zero Trust Free tertahan verifikasi kartu, dan user memilih jalur tanpa kartu.
Boleh dikerjakan saat zona masih Pending; hostname baru jalan setelah zona Active.

Semua dikerjakan `ops/termux/setup-tunnel.sh` di Termux (sekali, idempotent):
1. `cloudflared tunnel login`: buka URL di browser HP, login, pilih zona `notakilat.my.id`, Authorize.
   Menghasilkan `~/.cloudflared/cert.pem` (izin kelola tunnel + DNS akun).
2. `cloudflared tunnel create qr-notifier` → `~/.cloudflared/<UUID>.json` (kredensial untuk menjalankan tunnel).
3. `cloudflared tunnel route dns qr-notifier qr.notakilat.my.id` → CNAME `qr` → `<UUID>.cfargotunnel.com` (proxied).
4. Menulis `~/qr-notifier-ops/config.yml`:
   ```yaml
   tunnel: <UUID>
   credentials-file: /data/data/com.termux/files/home/.cloudflared/<UUID>.json
   no-autoupdate: true
   ingress:
     - hostname: qr.notakilat.my.id
       path: ^/(api/v1/transactions(/[^/]*)?|healthz)$
       service: http://127.0.0.1:8766
     - service: http_status:404
   ```
   lalu `ingress validate` dan menampilkan aturan mana yang kena untuk tiap path.
   Diuji 2026-12-12 (cloudflared 2024.10 di Mac, config dummy): `/api/v1/transactions`, `/api/v1/transactions/{id}`
   (termasuk dengan query string), `/healthz` → app; `/webhook`, `/heartbeat`, `/`, `/healthz/x`,
   `/api/v1/transactions/a/b`, hostname lain → 404.
   Catatan 2026-12-12: callback login tidak sampai ke cloudflared ("Waiting for login..." terus) karena Authorize
   dilakukan di browser HP yang **mengunduh** `cert.pem` ke `/sdcard/Download`. Solusi: Ctrl+C, lalu
   `mv ~/storage/downloads/cert.pem ~/.cloudflared/cert.pem && chmod 600 ~/.cloudflared/cert.pem`, jalankan ulang
   script. Jangan biarkan `cert.pem` di `/sdcard` (bisa dibaca app lain).
5. Setelah selesai: **`rm ~/.cloudflared/cert.pem`**. Menjalankan tunnel hanya butuh `<UUID>.json`.
   Login ulang hanya kalau perlu create/delete tunnel atau route DNS.

Opsional (nanti): Cloudflare Access service token sebagai lapisan kedua (butuh Zero Trust aktif).

> Catatan keamanan untuk app: request dari tunnel sampai ke app dari **127.0.0.1** (dari cloudflared).
> Jadi app tidak boleh menganggap "datang dari localhost = tepercaya". `/webhook` dan `/heartbeat` tetap wajib
> pakai token Bearer. IP asli pemanggil ada di header `CF-Connecting-IP`.

---

## 3. Pasang di HP (Termux)

Dari Mac (push script ke penyimpanan HP):
```bash
adb -s R9RW400HKXA shell mkdir -p /sdcard/Download/qr-notifier-ops
adb -s R9RW400HKXA push ops/termux/. /sdcard/Download/qr-notifier-ops/
```
Di Termux (user mengetik di HP):
```bash
termux-setup-storage                                   # sekali, kalau ~/storage belum ada
bash ~/storage/downloads/qr-notifier-ops/install.sh   # pkg install cloudflared, salin ke ~/qr-notifier-ops, pasang autostart
bash ~/qr-notifier-ops/setup-tunnel.sh                 # login + create + route dns + config.yml (§2)
rm ~/.cloudflared/cert.pem                             # setelah setup sukses
. ~/qr-notifier-ops/autostart.sh                       # nyalakan sekarang (atau buka ulang Termux)
tail -n 30 ~/qr-notifier-ops/logs/cloudflared.log      # cari "Registered tunnel connection" (biasanya 4x)
```

Autostart: `install.sh` menyisipkan baris `. ~/qr-notifier-ops/autostart.sh` di **baris pertama** `~/.bashrc`,
sebelum autostart ai-wa (karena autostart ai-wa menjalankan `start.sh` di foreground dan memblokir shell).
Tunnel jalan di background (`nohup`), loop restart 10 detik kalau cloudflared keluar.

Urutan wajib `~/.bashrc` (cek dengan `head -5 ~/.bashrc`):
```
[ -f ~/qr-notifier-ops/autostart.sh ] && . ~/qr-notifier-ops/autostart.sh        # 1. tunnel (Ops)
[ -f ~/qr-notifier/termux/autostart.sh ] && . ~/qr-notifier/termux/autostart.sh  # 2. app (README "Pasang di HP")
[ -f ~/ai-wa/autostart.sh ] && . ~/ai-wa/autostart.sh                            # 3. ai-wa, terakhir (memblokir)
```
Baris app ditambahkan manual sesuai README. Sisipkan sebelum baris ai-wa, jangan di-append ke akhir file.
Kalau Android membunuh Termux, Watchdog Relay Bridge membuka ulang Termux (karena ai-wa `/health` ikut mati),
lalu `.bashrc` menyalakan tunnel dan ai-wa lagi. `ai-wa/` tidak diubah sama sekali.

> **Celah yang diketahui (2026-12-12):** Watchdog Relay Bridge saat ini hanya mengecek ai-wa (8765).
> - App 8766 mati tapi ai-wa hidup: Watchdog tidak membuka ulang Termux. Yang menolong hanya loop restart di
>   `start.sh` app dan alert `qr-notifier-app`.
> - Proses `tunnel.sh` sendiri terbunuh (bukan cuma cloudflared) tapi ai-wa hidup: tunnel tidak menyala lagi
>   sampai Termux dibuka ulang. Alert `qr-notifier-tunnel` yang memberi tahu; perbaikannya restart manual (§5).
>
> Engineer akan memperluas Watchdog ke `/healthz` 8766 di APK Relay Bridge (architecture §7). Setelah itu,
> app mati → Termux dibuka ulang → `.bashrc` menyalakan app dan tunnel.

Verifikasi dari luar:
```bash
curl -i https://qr.notakilat.my.id/healthz     # app belum ada: 502 dari Cloudflare (wajar). App jalan: 200
curl -i https://qr.notakilat.my.id/webhook     # harus 404
curl -i https://qr.notakilat.my.id/heartbeat   # harus 404
curl -i https://qr.notakilat.my.id/            # harus 404
```

---

## 4. Monitoring: healthchecks.io (dead-man switch)

Dua check (akun gratis, user yang mendaftar):

| Check | Siapa yang ping | Period | Grace | Env var (di HP) |
|---|---|---|---|---|
| `qr-notifier-app` | app qr-notifier, POST tiap 5 menit (body = alasan). Ke `/fail` kalau listener Relay Bridge diam > 10 menit setelah pernah heartbeat. Tidak ping kalau SQLite rusak. | 5 menit | 5 menit | `HEALTHCHECKS_PING_URL` di `~/qr-notifier/.env` |
| `qr-notifier-tunnel` | `tunnel.sh`: cek `https://qr.notakilat.my.id/healthz` lewat internet, lalu ping (gagal → `/fail`) | 5 menit | 5 menit | `HEALTHCHECKS_TUNNEL_PING_URL` di `~/qr-notifier-ops/.env` |

Period 5 + grace 5 = alert kalau tidak ada ping > 10 menit. Integrasi alert: email + Telegram (Integrations → Telegram).
`qr-notifier-tunnel` membuktikan jalur lengkap (app + tunnel + sinyal), `qr-notifier-app` membantu membedakan
"app mati" dari "tunnel/sinyal putus".

Cara membaca alert:
| `qr-notifier-app` | `qr-notifier-tunnel` | Arti |
|---|---|---|
| merah (`/fail`, body sebut listener) | hijau | Relay Bridge tidak kirim heartbeat (izin notifikasi dicabut / app dibunuh). Cek HP. |
| merah (tidak ada ping) | merah | App mati, atau HP mati/tanpa sinyal. |
| hijau | merah | Tunnel/Cloudflare bermasalah, app sendiri sehat. | **Isi `HEALTHCHECKS_TUNNEL_PING_URL` setelah app hidup**, kalau tidak
check itu langsung merah.

---

## 5. Troubleshooting

| Gejala | Cek |
|---|---|
| `curl https://qr.notakilat.my.id/healthz` → 530 / error 1033 | Tunnel tidak tersambung. Di Termux: `tail ~/qr-notifier-ops/logs/cloudflared.log`, `cat ~/qr-notifier-ops/logs/tunnel.log`. Cek sinyal/kuota data HP. |
| → 502 Bad Gateway | Tunnel sehat, app di 8766 mati. `tail ~/qr-notifier/logs/qr-notifier.log` (loop restart 5 detik di `~/qr-notifier/termux/start.sh`). |
| `curl` di Termux: `CANNOT LINK EXECUTABLE ... ngtcp2_...` | libcurl ter-upgrade tanpa dependensinya (terjadi 2026-12-12 saat `pkg install curl`). Perbaiki: `apt install -y --only-upgrade libngtcp2 libnghttp3 libnghttp2 openssl`. Jangan `pkg upgrade` penuh tanpa rencana (bisa mengganti versi Python yang dipakai ai-wa/app). |
| → 503 `/healthz` | App jalan tapi SQLite tidak sehat (`~/qr-notifier/data/qr.db`: disk penuh / file rusak). Cek log app. |
| → 404 untuk `/api/v1/transactions` | Regex path di Public Hostname salah, atau zona belum Active. |
| Tunnel tidak menyala setelah Termux dibuka | `config.yml` belum ada (`logs/tunnel.log`: jalankan setup-tunnel.sh), atau baris autostart tidak ada di `.bashrc` (`head -3 ~/.bashrc`). |
| Restart manual tunnel | `kill -- -$(cat ~/qr-notifier-ops/tunnel.pid); sleep 2; . ~/qr-notifier-ops/autostart.sh` (bunuh seluruh process group: tunnel.sh + loop ping + cloudflared) |

**Rotasi kredensial tunnel** (⚠️ produksi, konfirmasi user; downtime ~1 menit), mis. kalau HP hilang/dicuri:
di perangkat mana pun yang sudah `cloudflared tunnel login`: `cloudflared tunnel cleanup qr-notifier && cloudflared tunnel delete qr-notifier`
(atau hapus dari dashboard), hapus `~/.cloudflared/<UUID>.json` lama di HP, lalu jalankan ulang `setup-tunnel.sh`
(route dns menimpa CNAME ke UUID baru), restart manual seperti di atas.

---

## 6. Menjalankan perintah Termux dari Mac via ADB
ADB tidak bisa masuk shell Termux, tapi bisa mengetik ke layar (HP menyala & tidak terkunci, Termux di depan):
```bash
adb -s R9RW400HKXA shell input keyevent 224                 # bangunkan layar kalau dozing
adb -s R9RW400HKXA shell am start -n com.termux/.app.TermuxActivity
adb -s R9RW400HKXA shell input keycombination 113 57 31     # Ctrl+Alt+C = sesi baru (jangan ketik di sesi ai-wa!)
adb -s R9RW400HKXA shell "input text 'perintah%sdengan%sspasi%s>%s~/storage/downloads/out.log%s2>&1'"; adb -s R9RW400HKXA shell input keyevent 66
adb -s R9RW400HKXA shell cat /sdcard/Download/out.log      # baca hasil
adb -s R9RW400HKXA shell input keycombination 113 31        # Ctrl+C
```
Spasi ditulis `%s`. Pakai `~` literal (jangan biarkan shell Mac meng-expand-nya), hindari tanda kutip tunggal di dalam teks.
Jangan pernah mencetak secret ke file output. Hapus file output di `/sdcard` setelah dibaca.
Sesi Termux pertama menjalankan ai-wa di foreground: jangan kirim Ctrl+C ke sana.

---

## 7. App qr-notifier di HP (dipasang 2026-12-12)
Kode dari repo (`qrnotifier/`, `termux/`, `requirements.txt`, `.env.example`) di-push ke `/sdcard/Download/qr-notifier/`,
disalin ke `~/qr-notifier/`, `pip install -r requirements.txt` (segno 1.6.6).
`.env` dibuat `ops/termux/setup-app-env.sh`: secret (`LISTENER_TOKEN`, API key CekServis, HMAC secret) di-generate **di HP**
dengan `python -m qrnotifier gen-secret`; `.env` hanya menyimpan sha256 API key. Nilai mentah untuk pihak lain ada di
`~/qr-notifier/handover-secrets.txt` (chmod 600) → salin ke env backend CekServis (Dokploy) dan Relay Bridge, lalu hapus file itu.
`callback_url` CekServis saat ini **kosong** (keputusan user 2026-12-12, usulan Engineer): callback langsung `failed`
tanpa retry, CekServis mengandalkan polling.

Saat endpoint CekServis siap (urutan wajib, ⚠️ produksi, konfirmasi user):
1. **Update kode app dulu.** Kode di HP (dipasang 2026-12-12) masih mengirim header `X-QRN-Event: order.paid`;
   versi repo sudah `transaction.paid` sesuai kontrak (`docs/engineering/api-contract.md` §6). Lihat "Update kode app" di bawah.
2. Isi URL https di `CLIENTS` `~/qr-notifier/.env`, restart app.
3. `python -m qrnotifier resend-callback <order_id>` untuk order PAID yang perlu dikirim ulang.

### Update kode app (redeploy) ⚠️ produksi, konfirmasi user
Dari Mac (test lulus dulu: `.venv/bin/python -m unittest discover -s tests -t .`):
```bash
adb -s R9RW400HKXA shell rm -r /sdcard/Download/qr-notifier        # sisa deploy lama, kalau ada
adb -s R9RW400HKXA shell mkdir -p /sdcard/Download/qr-notifier
adb -s R9RW400HKXA push qrnotifier termux requirements.txt /sdcard/Download/qr-notifier/
```
Di Termux (sesi kedua, bukan sesi ai-wa). `.env`, `data/`, `logs/` tidak disentuh:
```bash
cd ~/qr-notifier && cp -r ~/storage/downloads/qr-notifier/. . && find qrnotifier -name __pycache__ -prune -exec rm -r {} +
pip install -r requirements.txt
python -c "from qrnotifier import config; config.load(); print('config OK')"
kill -- -$(cat logs/start.pid); sleep 2; . termux/autostart.sh
tail -n 3 logs/qr-notifier.log          # "qr-notifier listen di 127.0.0.1:8766"
```
Cek dari luar: `curl https://qr.notakilat.my.id/healthz` → 200. Catat versi/commit yang dideploy di `changelog.md`.
Rollback: push ulang kode versi sebelumnya dengan cara yang sama. Ubah `.env` app = ⚠️ produksi, konfirmasi user.

Restart app: `kill -- -$(cat ~/qr-notifier/logs/start.pid); sleep 2; . ~/qr-notifier/termux/autostart.sh`

Urutan `~/.bashrc` saat ini (terverifikasi): tunnel → app → ai-wa.

---

## 8. Ketahanan background (2026-12-12)
Target: semua proses tetap hidup kecuali HP mati (baterai habis) atau tanpa internet.

### Lapisan perlindungan
| Lapisan | Menangani | Waktu pulih |
|---|---|---|
| Whitelist Doze + standby bucket EXEMPTED (Termux & Relay Bridge) | Android membatasi app di background | – |
| `termux-wake-lock` (TermuxService `PARTIAL_WAKE_LOCK`) | CPU tidur saat layar mati | – |
| Phantom process killer **dimatikan** (`settings put global settings_enable_monitor_phantom_procs false`) | Android 12+ membunuh proses anak Termux (python, cloudflared) | – |
| Loop `start.sh` app (5 dtk) / `tunnel.sh` (10 dtk) | proses python/cloudflared crash | ±7 dtk (diuji) |
| **Guard** `~/qr-notifier-ops/guard.sh` (tiap 60 dtk, dari `.bashrc`) | loop app/tunnel/ai-wa mati padahal Termux hidup | app 39 dtk, tunnel 29 dtk, ai-wa 26 dtk (diuji, layar mati) |
| Watchdog Relay Bridge (AlarmManager tiap 10 mnt + BOOT_COMPLETED) | Termux dibunuh / HP reboot → buka Termux → `.bashrc` | 2 mnt 13 dtk pada tes force-stop (maks ±10 mnt) |
| healthchecks.io `qr-notifier-app` & `qr-notifier-tunnel` | semua lapisan gagal / HP mati / tanpa internet | alert > 10 mnt |

Urutan `~/.bashrc`: tunnel → app → guard → ai-wa (ai-wa terakhir karena autostart-nya memblokir shell).
Guard menunggu 60 dtk sebelum cek pertama agar tidak balapan dengan autostart ai-wa (cegah dua loop ai-wa).
ai-wa yang dinyalakan guard jalan di background dan log-nya ke `~/ai-wa/ai-wa.log` (bukan layar Termux).

Cek guard: `tail ~/qr-notifier-ops/logs/guard.log`. Cek sekali manual: `bash ~/qr-notifier-ops/guard.sh once`.

### Mengganti script yang sedang berjalan
Bash membaca script sambil jalan; **jangan `cp` menimpa `guard.sh`/`tunnel.sh` yang sedang dieksekusi**. Salin ke file
sementara lalu `mv` (inode baru), kemudian restart prosesnya:
```bash
cp ~/storage/downloads/qr-notifier-ops/guard.sh ~/qr-notifier-ops/guard.sh.new && mv ~/qr-notifier-ops/guard.sh.new ~/qr-notifier-ops/guard.sh
kill -- -$(cat ~/qr-notifier-ops/guard.pid); . ~/qr-notifier-ops/autostart-guard.sh
```

### Restart manual & process group
Proses yang dinyalakan guard atau dari shell interaktif punya process group sendiri, jadi `kill -- -$(cat <file>.pid)` jalan.
Proses yang dinyalakan `.bashrc` saat Termux baru dibuka **berbagi satu process group** (job control belum aktif saat
`.bashrc` dibaca), sehingga `kill -- -PID` gagal "No such process" (aman, tidak membunuh apa pun). Untuk kasus itu:
force-stop Termux (`adb shell am force-stop com.termux`) lalu buka Termux lagi (atau tunggu Watchdog ≤10 mnt).
**Jangan** `kill -- -<PGID bersama>`: itu membunuh semua (tunnel, app, guard, ai-wa) sekaligus.

### Celah tersisa (diterima user 2026-12-12)
- **Termux hidup tapi loop guard ikut mati**: tidak ada yang menyalakan guard lagi sampai Termux dibuka ulang. Mitigasi:
  healthchecks.io alert. Watchdog `RUN_COMMAND` (Relay Bridge v1.5, e234a13) **tidak bisa dipakai**: Termux di HP ini
  build Google Play (`googleplay.2026.10.09`) yang tidak punya `RunCommandService`/izin `RUN_COMMAND`; v1.5 otomatis
  fallback ke buka Termux. Opsi bila perlu: pindah ke Termux F-Droid/GitHub (uninstall + pasang ulang semua).
  `allow-external-apps` tidak di-set.
- Setelah reboot, bila HP memakai PIN/pola, data Termux baru bisa dibaca setelah unlock pertama.
- Samsung "Auto optimization / restart otomatis" (Device care) → sama dengan reboot.
