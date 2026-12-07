import os
import sqlite3
from contextlib import contextmanager

DB_PATH = os.getenv("DB_PATH", "/data/blackbox.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS rounds (
    ts         INTEGER PRIMARY KEY,   -- unix seconds, one row per check round
    cf_loss    REAL,                  -- % packet loss to 1.1.1.1
    cf_ms      REAL,                  -- avg ping ms to 1.1.1.1 (NULL = no reply)
    g_loss     REAL,                  -- % packet loss to 8.8.8.8
    g_ms       REAL,                  -- avg ping ms to 8.8.8.8
    dns_cf_ms  REAL,                  -- DNS lookup ms via 1.1.1.1 (NULL = failed)
    dns_ph_ms  REAL,                  -- DNS lookup ms via Pi-hole (NULL = failed)
    http_code  INTEGER,               -- HTTP status of the tunnel URL (NULL = failed)
    http_ms    REAL,                  -- HTTP total ms
    state      TEXT NOT NULL          -- ok / degraded / down
);
CREATE TABLE IF NOT EXISTS ip_log (
    ts  INTEGER PRIMARY KEY,          -- when this public IP was first seen
    ip  TEXT NOT NULL
);
"""


@contextmanager
def db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init():
    with db() as c:
        c.executescript(SCHEMA)
