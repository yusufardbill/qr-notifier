# ADR-0004: qr-notifier jalan di HP Android (tanpa VPS/Dokploy)

Status: **Accepted** (disetujui user 2026-12-12) | Tanggal: 2026-12-12
Menggantikan (bila disetujui): ADR-0003 (hosting dogfooding). ADR-0002 (Telegram login) sudah tidak relevan
sejak pivot D1, jadi diusulkan ditandai Superseded juga.
Bertentangan dengan: `docs/decisions.md` D2 dan PRD §9 (backend di VPS). Perlu update dari Product.

## Konteks
User ingin qr-notifier **tidak** di-deploy ke Dokploy/VPS. Seluruh backend jalan di HP Android yang sama
dengan app DANA. Alur yang diminta:

```
APK CekServis ─▶ backend CekServis (Dokploy) ──HTTPS──▶ qr-notifier di HP  (POST /orders → QRIS + nominal unik)
Pembeli scan & bayar QRIS ─▶ DANA ─▶ notifikasi "uang masuk" di HP
HP: listener tangkap notifikasi ─▶ qr-notifier (localhost) cocokkan nominal ─▶ order PAID
qr-notifier ──HTTPS + HMAC──▶ callback_url backend CekServis ─▶ kuota user ditambah
```

Masalah yang harus dijawab:
1. HP di jaringan seluler (CGNAT, IP berubah) harus bisa dipanggil backend CekServis.
2. Android suka mematikan proses di background.
3. HP yang mati tidak bisa mengirim alert "aku mati" (PRD R6/S4).

## Kondisi HP yang sudah ada (dicek via ADB, 2026-12-12)
HP: Samsung A04e (SM-A042F), Android 14. Sudah terpasang dan jalan:
- **Relay Bridge** (`com.ucup.relaybridge` v1.2, buatan user; source di
  `~/Devs/mylearning/samsung-project/relay-bridge`): `NotificationListenerService` aktif yang mem-POST **setiap**
  notifikasi (app, title, text, channel, user, baterai) ke `http://127.0.0.1:8765/notify`, plus `Watchdog`
  (AlarmManager ~10 menit + BOOT_COMPLETED) yang membuka Termux bila `/health` mati.
- **Termux** + server Python stdlib `ai-wa/server.py` (WA relay + bot Telegram owner) di `127.0.0.1:8765`,
  dengan `termux-wake-lock` dan loop restart.
- Termux dan Relay Bridge sudah dikecualikan dari optimasi baterai. DANA v2.155.1 terpasang, notifikasi
  diizinkan. Ada juga DANA kloningan (Dual Messenger, user 95) dengan notifikasi mati.

## Keputusan (usulan)
- **Runtime:** proses terpisah di Termux yang sama, **Python 3 standard library saja** (`http.server`,
  `sqlite3`, `hmac`, `urllib`), mengikuti pola `ai-wa` yang sudah terbukti jalan di HP ini. Tanpa install
  Node/paket baru. Port sendiri (usulan `8766`), dinyalakan dari `start.sh`/autostart yang sama. Logika inti
  (QRIS, kode unik, parsing, matching, HMAC) dipisah dari HTTP supaya bisa diuji unit.
- **Penangkap notifikasi:** pakai ulang **Relay Bridge**, bukan qrishook (D10). Perubahan kecil di
  `NotifService`: untuk `pkg == "id.dana"` dan user 0, kirim juga ke `http://127.0.0.1:8766/webhook` dengan
  token Bearer, plus `sbn.getKey()` dan `sbn.getPostTime()` sebagai kunci idempotency (menjawab PRD R4).
  `Watchdog` diperluas untuk cek `/health` qr-notifier juga. `ai-wa` tidak disentuh.
  Webhook hanya listen di `127.0.0.1`.
- **Akses masuk dari CekServis:** **Cloudflare Tunnel bernama** (`cloudflared` dari `pkg install cloudflared`,
  jalan di Termux) dengan hostname tetap **`qr.notakilat.my.id`**.
  Hasil cek domain (2026-12-12): `notakilat.my.id` aktif (registrar Digital Registra, s/d 2027-12-02), DNS di
  Rumahweb, A record ke `168.231.119.79`. `microgreenbyucops.my.id` NXDOMAIN (tidak terdaftar/kedaluwarsa),
  jadi tidak bisa dipakai. Syarat: nameserver `notakilat.my.id` dipindah ke Cloudflare (paket Free) dengan
  semua record lama disalin dulu; ini aksi ops yang butuh izin user karena menyentuh domain notakilat yang
  sedang dipakai. Cadangan bila tidak mau memindah DNS: ngrok free dengan satu static domain
  (`*.ngrok-free.app`, batas kuota request bulanan, jadi CekServis harus mengandalkan callback, bukan polling).
  Hostname ini hanya dipakai server-ke-server, tidak pernah dilihat pembeli.
  **Disetujui user 2026-12-12: pakai `qr.notakilat.my.id`** (berarti NS dipindah ke Cloudflare; eksekusi oleh
  Ops, tetap konfirmasi ke user tepat sebelum ganti nameserver di registrar). Tanpa buka port, tembus CGNAT, HTTPS otomatis, gratis. Hanya rute
  `POST /orders`, `GET /orders/{id}`, dan `/healthz` yang diekspos lewat tunnel; `/webhook` dan `/heartbeat`
  tidak. Proteksi: API key per aplikasi (D6/D11) + opsional Cloudflare Access service token.
- **Callback ke CekServis:** sesuai S1b (HMAC-SHA256, retry backoff ≥5x). Antrean retry disimpan di SQLite,
  jadi tetap terkirim setelah HP restart/sinyal kembali.
- **Deteksi HP mati:** dead-man switch eksternal. HP ping keluar tiap 5 menit ke healthchecks.io (gratis);
  bila berhenti > 10 menit, healthchecks.io kirim alert (email/Telegram). Menggantikan alert dari server di S4.
  Di sisi CekServis: `POST /orders` gagal/timeout → tampilkan "Pembayaran sedang tidak tersedia", jangan hang.

## Alternatif
- **VPS/Dokploy (D2 lama):** paling andal, tapi ditolak user.
- **Node.js/TypeScript di Termux (rencana awal arsitektur):** perlu install Node di HP dan beda bahasa dengan
  `ai-wa`. Tidak ada keuntungan nyata untuk skala < 200 order/hari.
- **qrishook / NotificationForwarder:** app kedua dengan izin baca notifikasi, padahal Relay Bridge sudah ada
  dan source-nya milik user.
- **Lewat `ai-wa/server.py` (tambah `id.dana` di sana):** mencampur pembayaran dengan bot WA/AI. Ditolak.
- **Tailscale:** privat (tidak publik sama sekali), tapi backend CekServis di container Dokploy harus ikut join
  tailnet; lebih repot. Jadi cadangan bila tidak mau ada endpoint publik.
- **Quick tunnel (`trycloudflare.com`) / ngrok gratis:** URL berubah tiap restart, CekServis harus diupdate. Ditolak.
- **App Android native (Kotlin, satu APK: listener + HTTP server + SQLite):** paling tahan dibunuh Android
  (satu foreground service), tanpa Termux. Tapi usaha bangun jauh lebih besar dan logika inti harus ditulis ulang.
  Kandidat bila Termux terbukti tidak stabil saat uji 2 minggu.

## Konsekuensi
- HP jadi satu titik gagal: mati/tanpa sinyal = tidak bisa buat order dan tidak bisa konfirmasi bayar.
  Pembayaran yang masuk saat qr-notifier mati tetap ada notifikasinya di HP; listener/fallback CLI (S5) menautkan manual.
- Relay Bridge sekarang punya peran ganda (WA relay + pembayaran). Perubahan APK-nya harus menjaga perilaku
  WA relay tetap sama.
- Bot Telegram `ai-wa` bisa dipakai untuk alert yang dikirim selagi HP hidup (mis. "Order lunas", P1), tapi
  tidak bisa mengabarkan HP mati; untuk itu tetap healthchecks.io.
- Butuh domain yang DNS-nya di Cloudflare untuk hostname tunnel tetap.
- **Tidak ada halaman bayar publik `/pay/{id}` di HP** (disetujui user 2026-12-12): trafik pembeli tidak boleh
  lewat HP. `POST /orders` mengembalikan string QRIS, nominal, `expires_at`, **dan gambar QR siap tampil**
  (SVG, data URI), jadi CekServis cukup menaruhnya di `<img>` tanpa library QR sendiri. Status pembayaran
  diketahui CekServis dari callback HMAC; UI CekServis polling ke backend CekServis sendiri, bukan ke HP.
  Gambar QR dibuat dengan `segno` (pure Python, tanpa dependensi turunan, lisensi BSD), satu-satunya paket
  di luar stdlib; dibenarkan karena encoder QR buatan sendiri berisiko salah dan sulit diuji.
- Backup: SQLite di HP berisi order transien; sumber kebenaran kuota ada di CekServis. Backup harian ke
  penyimpanan HP/cloud bersifat opsional.
- Logika inti tetap portabel: kalau nanti pindah ke VPS, cukup pindah runtime, kode sama.
