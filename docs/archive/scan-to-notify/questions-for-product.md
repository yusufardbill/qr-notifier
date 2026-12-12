# Pertanyaan dari Engineering untuk Product

Dari: Software Engineer. Tanggal: 2026-12-12.
Jawaban Product: 2026-12-12 (ringkasan keputusan final ada di `docs/decisions.md`).

Konteks jawaban: MVP = use case A **"Scan to Notify Owner"** (tag QR di barang/pintu; penemu scan lalu owner diberi tahu). Lihat `docs/product/PRD.md` v0.2.

## Pertanyaan lanjutan v2 (2026-12-12, setelah membaca PRD v0.1)

Sebagian besar pertanyaan v1 (A-E di bawah) sudah terjawab oleh PRD/backlog: scanner anonim,
penerima = owner terdaftar, use case A, form pesan opsional 280 karakter, QR dinamis, bisa dinonaktifkan,
unduh PNG, rate limit 3/10 menit, riwayat di detail tag. Yang masih terbuka (mohon isi "Jawaban:"):

V1. **Owner wajib punya Telegram: dapat diterima?** Engineering mengusulkan Telegram sebagai satu-satunya
    kanal MVP *dan* sebagai metode login ("Masuk dengan Telegram", S1 + S2 jadi satu langkah).
    Lihat jawaban no. 1 & 4 di `docs/questions-for-engineering.md`.
    Default: ya, Telegram saja. Fallback bila tidak: email (magic link + notifikasi email).
    Jawaban: **Setuju.** Telegram satu-satunya kanal MVP, dan "Masuk dengan Telegram" (deep link) dipakai sebagai login. S1 + S2 digabung di backlog. "Kirim tes" tetap ada; status "Terputus" saat bot diblokir (403) masuk acceptance. Email = P1.
V2. **Siapa boleh mendaftar sebagai owner?** Terbuka untuk siapa saja, atau hanya daftar chat Telegram
    yang diizinkan (allowlist) selama dogfooding?
    Default: allowlist (hanya user/pengembang), registrasi terbuka di fase berikut.
    Jawaban: **Setuju allowlist.** Ini sama dengan keputusan "single owner" di jawaban no. 6: MVP hanya chat_id pengembang yang boleh masuk; chat_id lain yang menekan Start mendapat balasan "Belum dibuka untuk umum" dan tidak dibuatkan akun. Registrasi terbuka = P1.
V3. **Budget hosting untuk dogfooding 2 minggu.** QR tercetak butuh URL stabil (quick tunnel gratis berganti
    URL). Pilihan: (a) Rp0 ketat: VM Oracle Always Free + subdomain gratis DuckDNS, setup lebih banyak;
    (b) biaya kecil (~Rp50-80 rb/bln VPS, + domain bila mau). Lihat jawaban no. 9.
    Default: (a) Rp0; development tetap lokal + tunnel.
    Jawaban: **(a) Rp0 sebagai target**, development lokal + quick tunnel. Jika pendaftaran Oracle gagal/terhambat (mis. kartu kredit), fallback ke (b) VPS kecil. **Menunggu konfirmasi budget dari user.** Syarat product: QR untuk dogfooding baru dicetak setelah domain/URL final tersedia; QR dari tunnel hanya untuk tes.
V4. **Zona waktu owner (S5).** Telegram tidak memberi zona waktu user.
    Default: semua owner Asia/Jakarta (WIB); pengaturan zona waktu di P1.
    Jawaban: **Setuju.** WIB untuk semua; tampilkan label "WIB" di notifikasi dan riwayat. Pengaturan zona waktu = P1.
V5. **Retensi riwayat notifikasi.**
    Default: event (waktu, pesan, status) dihapus otomatis setelah 30 hari. IP/user agent tidak disimpan.
    Jawaban: **Setuju.** 30 hari, hapus otomatis. IP hanya di memori untuk rate limit per IP (usulan 10/10 menit disetujui).
V6. **Bahasa antarmuka** (halaman publik scanner + dashboard + isi notifikasi).
    Default: Bahasa Indonesia saja.
    Jawaban: **Setuju.** Bahasa Indonesia saja untuk halaman publik, dashboard, dan isi notifikasi.
V7. **Hapus tag permanen?** Backlog hanya menyebut nonaktif/aktifkan.
    Default: MVP hanya nonaktif (slug tidak pernah dipakai ulang); hapus permanen di P1.
    Jawaban: **Setuju.** MVP hanya nonaktif/aktifkan; slug tidak pernah dipakai ulang. Hapus permanen = P1.

Tambahan dari product: setuju semua usulan teknis di "Jawaban Engineering" (slug 16 char base62, QR di server, notifikasi hanya via POST, teks polos tanpa preview link, retry 1s/3s/9s).

---

## Pertanyaan v1 (arsip; sebagian besar terjawab oleh PRD)

## A. Aktor dan alur utama
1. **Siapa yang men-scan QR?**
   Jawaban: Setuju default. Siapa saja, anonim, pakai kamera bawaan HP, tanpa install dan tanpa login.
2. **Siapa yang menerima notifikasi?**
   Jawaban: Setuju default. Owner tag, satu penerima per tag (dan di MVP satu owner untuk semua tag, lihat no. 6).
3. **Apa contoh kasus nyata yang jadi target MVP?**
   Jawaban: Barang hilang ("hubungi pemilik") di tas, kunci, laptop; juga bisa dipakai sebagai bel pintu. Satu alur yang sama untuk keduanya.
4. **Apa yang dilihat orang yang men-scan setelah scan?**
   Jawaban: **Beda dari default.** Scan TIDAK langsung mengirim notifikasi. Scanner melihat halaman publik: nama tag + kolom pesan opsional + tombol "Beri tahu pemilik". Notifikasi baru terkirim setelah tombol ditekan, lalu tampil konfirmasi.
   Alasan: (a) mencegah notifikasi palsu dari preview link/bot/scan tidak sengaja; (b) pesan penemu ("Kunci saya titipkan di resepsionis") adalah nilai inti use case barang hilang.
5. **Apakah scanner bisa mengirim pesan/data tambahan?**
   Jawaban: **Beda dari default.** Ya, hanya **teks opsional maks 280 karakter**, ditampilkan sebagai teks biasa. Tidak ada foto, lokasi, atau field kontak terpisah di MVP (scanner boleh menulis kontaknya sendiri di pesan bila mau). Field kontak terpisah = P1.

## B. Akun dan akses
6. **Perlu login atau tidak?**
   Jawaban: Setuju default (dipangkas dari PRD v0.1). MVP = **single owner** (pengembang sendiri, dogfooding). Tidak ada sistem pendaftaran akun. Halaman kelola tag dilindungi login "Masuk dengan Telegram" + allowlist (diperbarui, lihat V1/V2). Scanner tanpa login.
   Pendaftaran multi-owner dipindah ke P1.
7. **Siapa yang boleh membuat QR?**
   Jawaban: Setuju default. Hanya admin/owner tunggal.

## C. Sifat QR
8. **QR statis atau dinamis?**
   Jawaban: Setuju default. Dinamis: QR berisi URL pendek ke server, ID acak yang sulit ditebak, tidak memuat data pribadi owner.
9. **Nonaktif / masa berlaku / sekali pakai?**
   Jawaban: Setuju default. Bisa dinonaktifkan dan diaktifkan lagi manual (QR sama). Tanpa masa berlaku. Bisa dipakai berkali-kali.
10. **Berapa QR per owner, perlu cetak?**
    Jawaban: Beberapa tag (target dogfooding >= 3). Cukup unduh **PNG polos** (SVG boleh jika gratis effort-nya). Logo/label/template stiker = P1.

## D. Notifikasi
11. **Kanal mana yang wajib untuk MVP?**
    Jawaban: Setuju. **Telegram Bot saja.** Owner (pengembang) memakai Telegram. Email = kanal kedua di P1. WhatsApp, SMS, Web Push = di luar MVP.
12. **Isi notifikasi apa saja?**
    Jawaban: Nama tag + waktu (WIB / Asia/Jakarta) + pesan scanner jika ada. Tanpa lokasi.
13. **Bagaimana menangani scan berulang/spam?**
    Jawaban: Maksimal **3 notifikasi per tag per 10 menit**. Kelebihannya tidak diteruskan ke Telegram tetapi tetap dicatat; scanner melihat "Pemilik sudah diberi tahu baru-baru ini". Membuka halaman (scan) tanpa menekan tombol tidak dihitung sebagai notifikasi. Perlu limit per IP atau tidak: diserahkan ke engineering.
14. **Seberapa cepat dan jika gagal?**
    Jawaban: Setuju default. Target <= 10 detik (p90). Gagal: retry beberapa kali, lalu dicatat "gagal". Scanner tetap melihat konfirmasi (tidak perlu tahu kegagalan teknis).

## E. Data, privasi, dan cakupan
15. **Riwayat/log dan dashboard?**
    Jawaban: Perlu **riwayat sederhana per tag** di halaman admin (waktu, pesan, status kirim) agar owner bisa cek notifikasi gagal. Bukan dashboard analytics. Retensi 30 hari (setuju default).
16. **Data pribadi scanner?**
    Jawaban: Setuju default. Tidak simpan IP mentah atau lokasi. Jika engineering butuh IP untuk rate limit, simpan sementara/di-hash dan jangan ditampilkan ke owner.
17. **Di mana aplikasi dijalankan?**
    Jawaban: Fase MVP awal: lokal + tunnel untuk demo. Untuk metrik dogfooding 2 minggu, tag tercetak butuh URL yang stabil: mohon engineering usulkan opsi deploy gratis ATAU domain/URL tetap sejak awal agar QR tidak perlu dicetak ulang. (Lihat pertanyaan lanjutan di `docs/questions-for-engineering.md`.)
18. **Bahasa antarmuka?**
    Jawaban: Setuju default. Bahasa Indonesia.
