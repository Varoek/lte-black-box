import calendar
import time

from app import queries


def test_stats_on_empty_database(database):
    st = queries.stats()
    assert st["n"] == 0
    assert st["reachable"] is None


def test_stats_percentages(add_round):
    now = int(time.time())
    for i in range(8):
        add_round(now - 60 - i * 30)
    add_round(now - 400, state="degraded")
    add_round(now - 430, state="down", cf_loss=100, cf_ms=None, g_loss=100, g_ms=None)
    st = queries.stats()
    assert st["n"] == 10
    assert st["reachable"] == 90.0
    assert st["clean"] == 80.0


def test_current_marks_old_data_as_stale(add_round):
    add_round(int(time.time()) - 1000)
    assert queries.current()["stale"] is True


def test_incidents_merge_close_rounds_and_keep_worst_state(add_round):
    now = int(time.time())
    add_round(now - 1500, state="degraded")
    add_round(now - 1470, state="down")
    add_round(now - 1440, state="degraded")
    add_round(now - 300, state="degraded")
    result = queries.incidents()
    assert len(result) == 2
    assert result[0]["worst"] == "degraded"       # newest first
    assert result[1]["worst"] == "down"
    assert result[1]["dur"] == "1m 30s"


def test_timeline_has_144_blocks_and_shows_down(add_round):
    add_round(int(time.time()) - 120, state="down")
    blocks = queries.timeline()
    assert len(blocks) == 144
    assert any(b["state"] == "down" for b in blocks)
    assert any(b["state"] == "nodata" for b in blocks)


def test_daily_summary_counts(add_round, monkeypatch):
    monkeypatch.setattr(queries, "TZ", "+0 hours")
    base = calendar.timegm((2026, 1, 15, 12, 0, 0))
    add_round(base)
    add_round(base + 30)
    add_round(base + 60, state="down")
    add_round(base + 90, state="degraded")
    day = queries.daily()[0]
    assert day["day"] == "2026-01-15"
    assert day["down"] == 1
    assert day["deg"] == 1
    assert day["reachable"] == 75.0
    assert day["worst_hour"] == "12:00 (2 bad)"


def test_daily_summary_respects_utc_offset(add_round, monkeypatch):
    monkeypatch.setattr(queries, "TZ", "+8 hours")
    add_round(calendar.timegm((2026, 1, 15, 17, 0, 0)))   # 01:00 next day at UTC+8
    assert queries.daily()[0]["day"] == "2026-01-16"
