"""SQLite: skema dan transaksi. Satu koneksi per operasi (aman untuk ThreadingHTTPServer)."""
import contextlib
import os
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
  id             TEXT PRIMARY KEY,
  client         TEXT NOT NULL,
  external_ref   TEXT NOT NULL,
  price          INTEGER NOT NULL,
  unique_code    INTEGER NOT NULL,
  amount         INTEGER NOT NULL,
  qris           TEXT NOT NULL,
  status         TEXT NOT NULL CHECK (status IN ('PENDING', 'PAID')),
  late           INTEGER NOT NULL DEFAULT 0,
  paid_source    TEXT,
  payment_id     INTEGER REFERENCES payments(id),
  created_at     INTEGER NOT NULL,
  expires_at     INTEGER NOT NULL,
  reserved_until INTEGER NOT NULL,
  paid_at        INTEGER
);
CREATE INDEX IF NOT EXISTS orders_amount ON orders (amount, reserved_until);
CREATE INDEX IF NOT EXISTS orders_ref ON orders (client, external_ref, status);

CREATE TABLE IF NOT EXISTS payments (
  id          INTEGER PRIMARY KEY,
  dedup_key   TEXT NOT NULL UNIQUE,
  amount      INTEGER,
  kind        TEXT NOT NULL,           -- incoming | unknown
  matched     INTEGER NOT NULL DEFAULT 0,
  note        TEXT,                    -- alasan tidak cocok (no_order, already_paid, ...)
  raw         TEXT NOT NULL,
  paid_at     INTEGER NOT NULL,        -- waktu notifikasi (post_time bila wajar)
  received_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS callbacks (
  id              INTEGER PRIMARY KEY,
  order_id        TEXT NOT NULL REFERENCES orders(id),
  delivery_id     TEXT NOT NULL,
  status          TEXT NOT NULL CHECK (status IN ('pending', 'sent', 'failed')),
  attempts        INTEGER NOT NULL DEFAULT 0,
  next_attempt_at INTEGER NOT NULL,
  last_error      TEXT,
  updated_at      INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS callbacks_due ON callbacks (status, next_attempt_at);

CREATE TABLE IF NOT EXISTS state (k TEXT PRIMARY KEY, v TEXT NOT NULL);
"""


class Store:
    def __init__(self, path: str):
        self.path = path
        if path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        con = self.connect()
        try:
            con.execute("PRAGMA journal_mode=WAL")
            con.executescript(SCHEMA)
            # Data sebelum aturan `noise` (2026-12-12): tanpa nominal + bukan uang masuk = promo. Idempoten.
            con.execute("UPDATE payments SET note = 'noise' WHERE matched = 0 AND amount IS NULL "
                        "AND kind = 'unknown' AND note = 'amount_unparsed'")
            con.commit()
        finally:
            con.close()

    def connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        return con

    @contextlib.contextmanager
    def tx(self):
        """Transaksi tulis yang diserialkan (BEGIN IMMEDIATE), dipakai untuk alokasi kode dan matching."""
        con = self.connect()
        try:
            con.execute("BEGIN IMMEDIATE")
            yield con
            con.execute("COMMIT")
        except BaseException:
            con.execute("ROLLBACK")
            raise
        finally:
            con.close()

    @contextlib.contextmanager
    def read(self):
        con = self.connect()
        try:
            yield con
        finally:
            con.close()

    def get_state(self, key: str) -> str | None:
        with self.read() as con:
            row = con.execute("SELECT v FROM state WHERE k = ?", (key,)).fetchone()
            return row["v"] if row else None

    def set_state(self, key: str, value: str) -> None:
        with self.tx() as con:
            con.execute("INSERT INTO state (k, v) VALUES (?, ?) ON CONFLICT (k) DO UPDATE SET v = excluded.v",
                        (key, value))

    def ping(self) -> bool:
        try:
            with self.read() as con:
                con.execute("SELECT 1 FROM orders LIMIT 1").fetchall()
            return True
        except sqlite3.Error:
            return False
