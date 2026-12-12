"""python -m qrnotifier <perintah>

  serve                         jalankan server (127.0.0.1:PORT) + worker callback + ping healthchecks
  create-order <harga> [--client NAMA] [--ref REF]   buat order untuk testing, tampilkan nominal + QR di terminal
  status <order_id>             tampilkan status order
  list-unmatched [--all]        pembayaran yang belum tertaut ke order (--all: termasuk promo/noise)
  link <payment_id> <order_id>  tautkan pembayaran ke order (order -> PAID, sumber manual)
  mark-paid <order_id>          tandai order PAID manual tanpa pembayaran tercatat
  resend-callback <order_id>    jadwalkan ulang callback transaction.paid
  hash-key <api_key>            sha256 untuk CLIENTS.api_key_sha256
  gen-secret                    buat token/secret acak (LISTENER_TOKEN, api key, hmac_secret)
"""
import argparse
import logging
import secrets
import signal
import sys
import threading
import time

from . import callbacks, config, health, service, signing
from .db import Store
from .http_app import App, make_server
from .views import iso


def now_ms() -> int:
    return int(time.time() * 1000)


def cmd_serve(cfg) -> None:
    store = Store(cfg.database_path)
    stop = threading.Event()
    threading.Thread(target=callbacks.run_worker, args=(store, cfg.clients, stop), daemon=True).start()
    threading.Thread(target=health.run, args=(store, cfg.healthchecks_ping_url, stop), daemon=True).start()
    server = make_server(App(cfg, store), "127.0.0.1", cfg.port)

    def shutdown(*_):
        stop.set()
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)
    logging.info("qr-notifier listen di 127.0.0.1:%d, aplikasi: %s", cfg.port, ", ".join(cfg.clients))
    server.serve_forever()


def print_order(row) -> None:
    status = service.order_status(row, now_ms())
    print(f"order   {row['id']}  ({row['client']}, ref {row['external_ref']})")
    print(f"status  {status}{' (late)' if row['late'] else ''}  sumber={row['paid_source'] or '-'}")
    print(f"nominal Rp{row['amount']:,}".replace(",", ".") + f"  (harga {row['price']} + kode unik {row['unique_code']})")
    print(f"expired {iso(row['expires_at'])}   cadangan s/d {iso(row['reserved_until'])}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="qrnotifier", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--env", default=".env", help="file .env (default: .env)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("serve")
    p = sub.add_parser("create-order")
    p.add_argument("price", type=int)
    p.add_argument("--client", default=None)
    p.add_argument("--ref", default=None)
    sub.add_parser("status").add_argument("order_id")
    sub.add_parser("list-unmatched").add_argument("--all", action="store_true")
    p = sub.add_parser("link")
    p.add_argument("payment_id", type=int)
    p.add_argument("order_id")
    sub.add_parser("mark-paid").add_argument("order_id")
    sub.add_parser("resend-callback").add_argument("order_id")
    sub.add_parser("hash-key").add_argument("api_key")
    sub.add_parser("gen-secret")
    args = ap.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    if args.cmd == "hash-key":
        print(signing.sha256_hex(args.api_key))
        return 0
    if args.cmd == "gen-secret":
        print(secrets.token_urlsafe(32))
        return 0

    try:
        cfg = config.load(args.env)
    except config.ConfigError as e:
        print(f"konfigurasi salah: {e}", file=sys.stderr)
        return 2
    if args.cmd == "serve":
        cmd_serve(cfg)
        return 0

    store = Store(cfg.database_path)
    try:
        if args.cmd == "create-order":
            client = args.client or next(iter(cfg.clients))
            ref = args.ref or f"cli:{now_ms()}"
            ref, price = service.validate_create({"external_order_id": ref, "amount": args.price})
            row, _ = service.create_order(store, cfg.qris_static, client, ref, price, now_ms())
            print_order(row)
            print(f"qris    {row['qris']}\n")
            import segno
            segno.make(row["qris"], error="m").terminal(compact=True)
        elif args.cmd == "status":
            row = service.get_order(store, args.order_id)
            if row is None:
                print("order tidak ada", file=sys.stderr)
                return 1
            print_order(row)
        elif args.cmd == "list-unmatched":
            rows = service.list_unmatched(store, include_noise=args.all)
            if not rows:
                print("tidak ada pembayaran unmatched")
            for r in rows:
                amount = "?" if r["amount"] is None else f"Rp{r['amount']:,}".replace(",", ".")
                print(f"#{r['id']:<5} {iso(r['paid_at'])}  {amount:>14}  {r['kind']:<8} {r['note'] or ''}")
        elif args.cmd == "link":
            service.mark_paid_manual(store, args.order_id, now_ms(), payment_id=args.payment_id)
            print(f"payment #{args.payment_id} ditautkan ke {args.order_id}, order PAID, callback dijadwalkan")
        elif args.cmd == "mark-paid":
            service.mark_paid_manual(store, args.order_id, now_ms())
            print(f"{args.order_id} ditandai PAID (manual), callback dijadwalkan")
        elif args.cmd == "resend-callback":
            callbacks.resend(store, args.order_id, now_ms())
            print(f"callback {args.order_id} dijadwalkan ulang (dikirim oleh proses serve)")
    except (service.ApiError, ValueError) as e:
        print(f"gagal: {getattr(e, 'message', e)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
