#!/data/data/com.termux/files/usr/bin/bash
# Tes API qr-notifier lewat URL publik. API key dibaca di HP, tidak dicetak.
#   bash trx-test.sh create <amount>      -> buat transaksi
#   bash trx-test.sh status <trx_id>      -> cek status
OUT=~/storage/downloads/qr-notifier-ops/trx.json
KEY=$(grep ^QR_NOTIFIER_API_KEY= ~/qr-notifier/handover-secrets.txt | cut -d= -f2-)
BASE=https://qr.notakilat.my.id/api/v1/transactions
case "$1" in
  create) curl -s -m 20 -X POST "$BASE" -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" \
            -d "{\"external_order_id\":\"ops-test-$(date +%s)\",\"amount\":$2,\"customer_name\":\"Ops test\"}" \
            -w "\nHTTP%{http_code}\n" > "$OUT" ;;
  status) curl -s -m 20 "$BASE/$2" -H "Authorization: Bearer $KEY" -w "\nHTTP%{http_code}\n" > "$OUT" ;;
esac
