# Contoh notifikasi DANA asli

Diambil via `adb shell dumpsys notification --noredact` dari HP listener (Samsung A04e, DANA v2.155.1).
Dipakai sebagai fixture test parser (`tests/test_parser.py`). Tambahkan contoh baru di sini setiap uji E2E.

| # | Tanggal | Sumber bayar | Nominal dibayar | Field notifikasi |
|---|---|---|---|---|
| 1 | 2026-12-12 10:21 WIB | (belum dicatat) | Rp519 (dikonfirmasi user) | lihat di bawah |
| 2 | 2026-12-12 16:08 WIB | aplikasi lain (QRIS dinamis, tes E2E Ops) | Rp1.477 | lihat di bawah |
| P1 | 2026-12-12 | — (promo, bukan pembayaran) | — | lihat di bawah |

### #1
```
pkg=id.dana user=0 id=21003 tag=null key=0|id.dana|21003|null|10262
channel=kyb_transaction_channel_silent   flags=0x10 (AUTO_CANCEL)   template=BigTextStyle
android.title   = Pembayaran Masuk
android.text    = Rp519 diterima di ShaziaDev, Service.
android.bigText = Rp519 diterima di ShaziaDev, Service.
android.subText = null
```
Catatan:
- Channel `kyb_*` = notifikasi akun merchant (DANA Bisnis). Ini kandidat filter yang lebih ketat setelah ada
  contoh notifikasi non-pembayaran dari akun yang sama.
- Nominal tanpa titik ribuan untuk < 1.000; format ribuan (`Rp20.137`) belum terlihat langsung, diasumsikan titik.
- **Nominal di notifikasi = nominal yang dibayar** (Rp519 dibayar, Rp519 di notifikasi): tidak ada potongan
  MDR di teks notifikasi. Asumsi PRD R10 terkonfirmasi untuk 1 sampel; sumber bayar belum dicatat.
- Perlu dicatat ke depan: bayar dari e-wallet lain vs DANA ke DANA, transfer biasa (bukan QRIS), dan apakah
  nominal = bruto (PRD R10).

### #2 (tes E2E, `docs/ops/test-e2e-2026-12-12.md`)
```
title   = Pembayaran Masuk
text    = Rp1.477 diterima di ShaziaDev, Service.
channel = kyb_transaction_channel_sound_2131951642
```
- Format ribuan dengan titik terkonfirmasi (`Rp1.477`). Cocok otomatis ke transaksi total Rp1.477.
- Channel bisa `..._silent` atau `..._sound_<id>`; jangan filter dengan nama channel persis.

### P1 — promo DANA (bukan pembayaran)
```
title   = DANA
text    = Peluang menang trip Korea…   (tanpa nominal)
channel = fcm_default_channel_sound_…
```
- Ditangani: notifikasi tanpa nominal **dan** tanpa kata uang masuk disimpan dengan `note = noise` (raw tetap
  ada, D7), disembunyikan dari `list-unmatched` (lihat dengan `--all`) dan layar riwayat. Promo yang menyebut
  nominal ("Cashback Rp10.000") tetap tampil sebagai `not_incoming`, supaya format pembayaran baru tidak hilang.
