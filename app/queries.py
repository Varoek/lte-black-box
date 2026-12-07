import os
import time

from . import db

RANK = {"ok": 0, "degraded": 1, "down": 2}
UTC_OFFSET_HOURS = int(os.getenv("UTC_OFFSET_HOURS", "0"))
TZ = f"{UTC_OFFSET_HOURS:+d} hours"   # used inside SQLite date functions
INTERVAL = 30


def fmt_dur(sec):
    sec = int(sec)
    if sec < 60:
        return f"{sec}s"
    m, s = divmod(sec, 60)
    if m < 60:
        return f"{m}m {s}s"
    h, m = divmod(m, 60)
    return f"{h}h {m}m"


def current():
    with db.db() as c:
        row = c.execute("SELECT * FROM rounds ORDER BY ts DESC LIMIT 1").fetchone()
    if row is None:
        return None
    age = int(time.time()) - row["ts"]
    return {"row": dict(row), "age": age, "stale": age > 120}


def timeline(hours=24, bucket=600):
    now = int(time.time())
    end = (now // bucket + 1) * bucket
    start = end - hours * 3600
    with db.db() as c:
        rows = c.execute("SELECT ts, state FROM rounds WHERE ts >= ?", (start,)).fetchall()
    worst = {}
    for r in rows:
        b = r["ts"] // bucket * bucket
        if b not in worst or RANK[r["state"]] > RANK[worst[b]]:
            worst[b] = r["state"]
    return [
        {"state": worst.get(b, "nodata"),
         "label": time.strftime("%H:%M", time.localtime(b))}
        for b in range(start, end, bucket)
    ]


def stats(hours=24):
    since = int(time.time()) - hours * 3600
    with db.db() as c:
        r = c.execute(
            """SELECT COUNT(*) AS n,
                      SUM(state = 'ok') AS ok,
                      SUM(state = 'degraded') AS deg,
                      SUM(state = 'down') AS down,
                      AVG(cf_ms) AS avg_ms
               FROM rounds WHERE ts >= ?""", (since,)).fetchone()
        lat = [x[0] for x in c.execute(
            "SELECT cf_ms FROM rounds WHERE ts >= ? AND cf_ms IS NOT NULL ORDER BY cf_ms",
            (since,))]
        ip_changes = c.execute(
            """SELECT COUNT(*) FROM ip_log
               WHERE ts >= ? AND ts > (SELECT MIN(ts) FROM ip_log)""", (since,)).fetchone()[0]
    n = r["n"] or 0
    down = r["down"] or 0
    ok = r["ok"] or 0
    return {
        "n": n,
        "reachable": round((n - down) / n * 100, 2) if n else None,
        "clean": round(ok / n * 100, 2) if n else None,
        "avg_ms": round(r["avg_ms"], 1) if r["avg_ms"] is not None else None,
        "p95_ms": round(lat[min(len(lat) - 1, int(len(lat) * 0.95))], 1) if lat else None,
        "ip_changes": ip_changes,
    }


def incidents(hours=24, limit=10, gap=90):
    since = int(time.time()) - hours * 3600
    with db.db() as c:
        rows = c.execute(
            "SELECT ts, state FROM rounds WHERE ts >= ? AND state != 'ok' ORDER BY ts",
            (since,)).fetchall()
    groups = []
    for r in rows:
        if groups and r["ts"] - groups[-1]["end"] <= gap:
            g = groups[-1]
            g["end"] = r["ts"]
            if RANK[r["state"]] > RANK[g["worst"]]:
                g["worst"] = r["state"]
        else:
            groups.append({"start": r["ts"], "end": r["ts"], "worst": r["state"]})
    out = []
    for g in reversed(groups):
        out.append({
            "start": time.strftime("%H:%M:%S", time.localtime(g["start"])),
            "worst": g["worst"],
            "dur": fmt_dur(g["end"] - g["start"] + INTERVAL),
        })
    return out[:limit]


def daily(days=14):
    expected = 86400 // INTERVAL
    with db.db() as c:
        rows = c.execute(
            f"""SELECT date(ts, 'unixepoch', '{TZ}') AS day,
                       COUNT(*) AS n,
                       SUM(state = 'down') AS down,
                       SUM(state = 'degraded') AS deg,
                       ROUND(AVG(cf_ms), 1) AS avg_ms,
                       ROUND(MAX(cf_ms), 1) AS max_ms
                FROM rounds GROUP BY day ORDER BY day DESC LIMIT ?""", (days,)).fetchall()
        hours = c.execute(
            f"""SELECT day, hour, bad FROM (
                    SELECT date(ts, 'unixepoch', '{TZ}') AS day,
                           strftime('%H', ts, 'unixepoch', '{TZ}') AS hour,
                           SUM(state != 'ok') AS bad
                    FROM rounds GROUP BY day, hour)
                WHERE bad > 0 ORDER BY day, bad DESC""").fetchall()
        ips = c.execute(
            f"""SELECT date(ts, 'unixepoch', '{TZ}') AS day, COUNT(*) AS c
                FROM ip_log WHERE ts > (SELECT MIN(ts) FROM ip_log)
                GROUP BY day""").fetchall()
    worst_hour = {}
    for h in hours:
        worst_hour.setdefault(h["day"], f'{h["hour"]}:00 ({h["bad"]} bad)')
    ip_by_day = {i["day"]: i["c"] for i in ips}
    out = []
    for r in rows:
        n = r["n"]
        out.append({
            "day": r["day"],
            "coverage": round(n / expected * 100),
            "reachable": round((n - (r["down"] or 0)) / n * 100, 2),
            "down": r["down"] or 0,
            "deg": r["deg"] or 0,
            "avg_ms": r["avg_ms"],
            "max_ms": r["max_ms"],
            "worst_hour": worst_hour.get(r["day"], "-"),
            "ip_changes": ip_by_day.get(r["day"], 0),
        })
    return out
