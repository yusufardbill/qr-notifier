# Backlog: qr-notifier

MVP = Use case A (Scan to Notify Owner), single owner, kanal Telegram. Lihat `docs/product/PRD.md` v0.2.

## P0 (MVP)

### S1+S2. Owner masuk dengan Telegram (login + penghubungan kanal sekaligus)
**Story:** As the owner, I want to sign in with Telegram, so that only I can manage my tags and my alerts are connected in one step.
- Given saya belum masuk, When saya membuka halaman kelola tag, Then saya diarahkan ke halaman "Masuk dengan Telegram".
- Given chat Telegram saya ada di allowlist, When saya klik "Masuk dengan Telegram" dan menekan Start di bot dalam 10 menit, Then saya masuk ke dashboard dan status kanal tampil "Terhubung".
- Given chat Telegram tidak ada di allowlist, When menekan Start, Then bot membalas "Belum dibuka untuk umum" dan tidak ada akun/sesi dibuat.
- Given link masuk sudah kedaluwarsa (> 10 menit) atau sudah dipakai, When dipakai lagi, Then login ditolak.
- Given terhubung, When saya menekan "Kirim tes", Then saya menerima pesan tes di Telegram dalam <= 10 detik.
- Given saya memblokir bot, When notifikasi gagal terkirim karena itu, Then status kanal berubah "Terputus" di dashboard.

### S3. Owner membuat tag dan mengunduh QR
**Story:** As the owner, I want to create a tag with a name and download its QR, so that I can print and attach it.
- Given saya di halaman kelola, When saya mengisi nama tag (wajib, maks 50 karakter) dan menyimpan, Then tag dibuat dengan URL publik unik yang tidak bisa ditebak.
- Given tag ada, When saya membuka detailnya, Then saya bisa mengunduh QR PNG yang mengarah ke URL publik tag.
- Then URL dan QR tidak memuat nama, email, atau nomor HP owner.

### S4. Scanner mengirim notifikasi dari halaman tag
**Story:** As a person who scans the QR, I want to notify the owner without installing an app or logging in, so that I can help quickly.
- Given tag aktif, When saya scan QR, Then halaman publik menampilkan nama tag, kolom pesan opsional, dan tombol "Beri tahu pemilik"; **belum ada notifikasi terkirim**.
- Given halaman terbuka, When saya (opsional) menulis pesan maks 280 karakter dan menekan tombol, Then saya melihat "Pemilik sudah diberi tahu".
- Then tidak ada data kontak owner di halaman.
- Given tag nonaktif atau tidak ada, When saya membuka URL-nya, Then saya melihat "Tag tidak aktif" dan tidak ada tombol kirim.

### S5. Owner menerima notifikasi Telegram
**Story:** As the owner, I want a Telegram message with the tag name, time, and message, so that I know which item it is and can act.
- Given scanner menekan tombol, When pengiriman berhasil, Then saya menerima pesan Telegram dalam <= 10 detik berisi nama tag, waktu (WIB), dan pesan scanner jika ada.
- Given pesan berisi link/HTML, Then ditampilkan sebagai teks biasa.
- Given pengiriman gagal, When retry habis, Then kejadian tercatat berstatus "gagal" dan scanner tetap melihat konfirmasi.

### S6. Owner melihat riwayat dan menonaktifkan tag
**Story:** As the owner, I want to see per-tag history and deactivate a tag, so that I stay in control if a tag is lost or abused.
- Given saya membuka detail tag, Then saya melihat notifikasi 30 hari terakhir (waktu, pesan, status: terkirim/gagal/dibatasi).
- Given tag aktif, When saya menekan "Nonaktifkan", Then halaman publik menampilkan "Tag tidak aktif".
- Given tag nonaktif, When saya menekan "Aktifkan", Then tag berfungsi lagi dengan QR yang sama.

### S7. Perlindungan spam dasar
**Story:** As the owner, I want repeated notifications to be limited, so that I am not flooded by pranks.
- Given satu tag sudah mengirim 3 notifikasi dalam 10 menit terakhir, When scanner menekan tombol lagi, Then notifikasi tidak diteruskan ke Telegram, tercatat berstatus "dibatasi", dan scanner melihat "Pemilik sudah diberi tahu baru-baru ini".
- Given seseorang hanya membuka halaman tanpa menekan tombol (termasuk preview link/crawler), Then tidak ada notifikasi dan tidak dihitung dalam limit.
- Given satu IP sudah menekan tombol 10 kali dalam 10 menit (di tag mana pun), When menekan lagi, Then permintaan ditolak dengan pesan ramah.
- Data scanner yang disimpan hanya waktu, tag, pesan, status; tanpa IP/user agent/lokasi; dihapus otomatis setelah 30 hari.

**Assumption:** Rate limit per tag + per IP cukup; CAPTCHA belum diperlukan.

## P1 (setelah MVP)
- Registrasi owner terbuka (tanpa allowlist).
- Hapus tag permanen.
- Pengaturan zona waktu owner.
- Email sebagai kanal kedua.
- Field kontak opsional untuk scanner.
- Pesan publik kustom per tag (mis. "Ada hadiah jika ditemukan").
- Template cetak stiker / SVG / label pada QR.

## P2
- Use case C: kategori laporan + multi-penerima.
- Use case B: antrian/pickup.
- Lokasi perkiraan scanner (dengan izin).
- Web Push.
