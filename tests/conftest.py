import pytest

from app import db


@pytest.fixture()
def database(tmp_path, monkeypatch):
    """A fresh empty SQLite database for each test."""
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "test.db"))
    db.init()
    return db


@pytest.fixture()
def add_round(database):
    """Insert one check round. Defaults describe a perfectly healthy round."""
    def _add(ts, state="ok", cf_loss=0.0, cf_ms=40.0, g_loss=0.0, g_ms=42.0,
             dns_cf=20.0, dns_ph=2.0, code=200, http_ms=150.0):
        with database.db() as c:
            c.execute(
                "INSERT OR REPLACE INTO rounds VALUES (?,?,?,?,?,?,?,?,?,?)",
                (ts, cf_loss, cf_ms, g_loss, g_ms, dns_cf, dns_ph, code, http_ms, state),
            )
    return _add


@pytest.fixture()
def add_ip(database):
    def _add(ts, ip):
        with database.db() as c:
            c.execute("INSERT INTO ip_log VALUES (?,?)", (ts, ip))
    return _add
