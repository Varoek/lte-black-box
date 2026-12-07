from . import db

STATE_CODE = {"ok": 0, "degraded": 1, "down": 2}


def _line(name, labels, value):
    if value is None:
        return None
    lab = ""
    if labels:
        lab = "{" + ",".join(f'{k}="{v}"' for k, v in labels.items()) + "}"
    return f"{name}{lab} {float(value)}"


def render():
    """Return the latest check round in Prometheus text format."""
    with db.db() as c:
        row = c.execute("SELECT * FROM rounds ORDER BY ts DESC LIMIT 1").fetchone()
        ip_changes = c.execute(
            "SELECT COUNT(*) FROM ip_log WHERE ts > (SELECT MIN(ts) FROM ip_log)"
        ).fetchone()[0]

    out = []

    def metric(name, typ, help_text, samples):
        out.append(f"# HELP {name} {help_text}")
        out.append(f"# TYPE {name} {typ}")
        for labels, value in samples:
            line = _line(name, labels, value)
            if line:
                out.append(line)

    if row is not None:
        state = row["state"]
        metric("lte_ping_ms", "gauge",
               "Average ping in ms (no sample = no reply)",
               [({"target": "1.1.1.1"}, row["cf_ms"]), ({"target": "8.8.8.8"}, row["g_ms"])])
        metric("lte_ping_loss_percent", "gauge", "Packet loss in percent",
               [({"target": "1.1.1.1"}, row["cf_loss"]), ({"target": "8.8.8.8"}, row["g_loss"])])
        metric("lte_dns_ms", "gauge", "DNS lookup time in ms (no sample = failed)",
               [({"resolver": "1.1.1.1"}, row["dns_cf_ms"]), ({"resolver": "pihole"}, row["dns_ph_ms"])])
        metric("lte_http_ms", "gauge", "Tunnel URL total time in ms (no sample = failed)",
               [({}, row["http_ms"])])
        metric("lte_http_status_code", "gauge", "HTTP status of the tunnel URL (no sample = failed)",
               [({}, row["http_code"])])
        metric("lte_state", "gauge", "1 for the current link state, 0 for the others",
               [({"state": s}, 1 if state == s else 0) for s in STATE_CODE])
        metric("lte_state_code", "gauge", "Link state as a number: 0 ok, 1 degraded, 2 down",
               [({}, STATE_CODE[state])])
        metric("lte_last_round_timestamp_seconds", "gauge", "Unix time of the latest check round",
               [({}, row["ts"])])
    metric("lte_ip_changes_total", "counter", "Public IP changes seen since the first one",
           [({}, ip_changes)])
    return "\n".join(out) + "\n"
