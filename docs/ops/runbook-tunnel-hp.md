# Runbook: Cloudflare Tunnel `qr.notakilat.my.id` → HP listener (Termux)

Dasar: ADR-0004 (HP Android sebagai backend). Pemilik: Ops. Dibuat 2026-12-12.

```
backend CekServis ─HTTPS─▶ Cloudflare (qr.notakilat.my.id) ─tunnel─▶ cloudflared di Termux ─▶ 127.0.0.1:8766 (qr-notifier)
```

| Item | Nilai |
|---|---|
| HP | Samsung A04e SM-A042F, Android 14, ADB serial `R9RW400HKXA` |
| Origin | `http://127.0.0.1:8766` (app Python stdlib, kode milik Engineer) |
| Tunnel | Cloudflare named tunnel `qr-notifier`, dikelola dari dashboard (mode token) |
| Hostname | `qr.notakilat.my.id` |
| Path yang diekspos | `POST /api/v1/transactions`, `GET /api/v1/transactions/{trx_id}`, `GET /healthz` (meniru QRISGate, lihat `docs/engineering/api-contract.md`). Yang lain → 404 |
| File di HP | `~/qr-notifier-ops/` (`tunnel.sh`, `autostart.sh`, `.env`, `logs/`) |
| Sumber script | repo `ops/termux/` |
| Secret | `CF_TUNNEL_TOKEN`, `HEALTHCHECKS_TUNNEL_PING_URL` di `~/qr-notifier-ops/.env`; `HEALTHCHECKS_PING_URL` di `.env` app. Tidak ada di repo. |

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

## 2. Buat tunnel (Cloudflare Zero Trust)
Boleh dikerjakan saat zona masih Pending; hostname baru jalan setelah zona Active.

1. one.dash.cloudflare.com → Networks → Tunnels → Create tunnel → **Cloudflared** → nama `qr-notifier`.
2. Salin token dari perintah install (`cloudflared service install <TOKEN>`): ambil bagian `<TOKEN>` saja.
   Ini secret: simpan hanya di `.env` HP (dan password manager).
3. Public Hostname → Add:
   - Subdomain `qr`, domain `notakilat.my.id`
   - **Path:** `^/(api/v1/transactions(/[^/]*)?|healthz)$`
   - Service: `HTTP` → `127.0.0.1:8766`
4. Pastikan tidak ada public hostname lain di tunnel ini. Request yang tidak cocok dengan path di atas
   jatuh ke catch-all `http_status:404`, jadi `/webhook` dan `/heartbeat` tidak bisa diakses dari internet.
5. Opsional (nanti): Cloudflare Access service token di depan hostname sebagai lapisan kedua selain API key.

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
bash ~/storage/downloads/qr-notifier-ops/install.sh   # pkg install cloudflared, salin ke ~/qr-notifier-ops, pasang autostart
nano ~/qr-notifier-ops/.env                            # isi CF_TUNNEL_TOKEN=...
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
| → 503 `/healthz` | App jalan tapi SQLite tidak sehat (`~/qr-notifier/data/qr.db`: disk penuh / file rusak). Cek log app. |
| → 404 untuk `/api/v1/transactions` | Regex path di Public Hostname salah, atau zona belum Active. |
| Tunnel tidak menyala setelah Termux dibuka | `.env` belum diisi (`logs/tunnel.log` bilang token kosong), atau baris autostart tidak ada di `.bashrc` (`head -3 ~/.bashrc`). |
| Restart manual | `kill $(cat ~/qr-notifier-ops/tunnel.pid); pkill cloudflared; . ~/qr-notifier-ops/autostart.sh` |

**Rotasi token tunnel** (⚠️ produksi, konfirmasi user): Zero Trust → Tunnels → `qr-notifier` → Refresh token,
ganti `CF_TUNNEL_TOKEN` di `.env` HP, lalu restart manual seperti di atas.
