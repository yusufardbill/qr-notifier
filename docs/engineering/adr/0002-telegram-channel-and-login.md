# ADR-0002: Telegram Bot sebagai kanal notifikasi dan metode login

Status: **Superseded** oleh pivot D1 (QRIS DANA) dan ADR-0004 | Tanggal: 2026-12-12

## Konteks
Penerima notifikasi adalah owner terdaftar. Target notifikasi <= 10 detik (p90), biaya Rp0.
Product menyetujui (V1, V2): Telegram satu-satunya kanal, login via Telegram, allowlist single owner.

## Keputusan
- Notifikasi via Telegram Bot API `sendMessage` (teks polos, preview link mati), memakai `fetch` tanpa SDK.
- Login "Masuk dengan Telegram" via deep link `t.me/<bot>?start=<token>` (token sekali pakai, 10 menit,
  diikat ke nonce cookie browser). Akun hanya dibuat untuk chat_id di `OWNER_TELEGRAM_CHAT_IDS`.
- Update bot diterima dengan long polling `getUpdates` (tanpa webhook).
- Kanal di balik antarmuka `Notifier` agar email (P1) bisa ditambah.

## Alternatif
Email (risiko spam folder, butuh domain + SPF/DKIM), Web Push (iOS hanya PWA), WhatsApp Cloud API
(verifikasi bisnis + biaya), Telegram Login Widget (butuh domain terdaftar di bot).

## Konsekuensi
Owner wajib punya Telegram. Tidak butuh password/email. Satu bot hanya boleh punya satu konsumen
`getUpdates`, jadi bot dev dan prod harus berbeda.
