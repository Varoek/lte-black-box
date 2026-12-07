import asyncio
import os
import re
import time

import dns.asyncresolver
import httpx

from . import db

INTERVAL = int(os.getenv("INTERVAL", "30"))
TUNNEL_URL = os.getenv("TUNNEL_URL", "https://datanest.my.id")
PIHOLE_IP = os.getenv("PIHOLE_IP", "192.168.1.106")
DNS_NAME = os.getenv("DNS_NAME", "cloudflare.com")

# Thresholds: tune these after you have a day of data.
SLOW_MS = 250          # avg ping above this = degraded
RETENTION_DAYS = 90

PING_LOSS = re.compile(r"(\d+(?:\.\d+)?)% packet loss")
PING_RTT = re.compile(r"= [\d.]+/([\d.]+)/")


async def ping(host):
    """Return (loss_percent, avg_ms). avg_ms is None when nothing replied."""
    try:
        proc = await asyncio.create_subprocess_exec(
            "ping", "-c", "3", "-i", "0.3", "-W", "2", "-w", "8", host,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=15)
    except Exception:
        return 100.0, None
    text = out.decode(errors="ignore")
    loss = PING_LOSS.search(text)
    rtt = PING_RTT.search(text)
    return (float(loss.group(1)) if loss else 100.0,
            float(rtt.group(1)) if rtt else None)


async def dns_time(server):
    """Return DNS lookup time in ms via the given server, or None on failure."""
    resolver = dns.asyncresolver.Resolver(configure=False)
    resolver.nameservers = [server]
    resolver.lifetime = 3
    t0 = time.perf_counter()
    try:
        await resolver.resolve(DNS_NAME, "A")
    except Exception:
        return None
    return (time.perf_counter() - t0) * 1000


async def http_check(client):
    """Fetch the public tunnel URL. Returns (status_code, ms) or (None, None)."""
    t0 = time.perf_counter()
    try:
        r = await asyncio.wait_for(
            client.get(TUNNEL_URL, follow_redirects=True), timeout=10)
        return r.status_code, (time.perf_counter() - t0) * 1000
    except Exception:
        return None, None


def classify(cf_loss, cf_ms, g_loss, g_ms, dns_cf, http_code):
    # Pi-hole DNS is stored but NOT used here: if Pi-hole dies, that is a
    # local problem, not an LTE problem.
    if cf_loss >= 100 and g_loss >= 100:
        return "down"
    slow = any(m is not None and m > SLOW_MS for m in (cf_ms, g_ms))
    lossy = cf_loss > 0 or g_loss > 0
    dns_bad = dns_cf is None
    http_bad = http_code is None or http_code >= 500
    if slow or lossy or dns_bad or http_bad:
        return "degraded"
    return "ok"


async def one_round(client):
    (cf_loss, cf_ms), (g_loss, g_ms), dns_cf, dns_ph, (code, hms) = await asyncio.gather(
        ping("1.1.1.1"),
        ping("8.8.8.8"),
        dns_time("1.1.1.1"),
        dns_time(PIHOLE_IP),
        http_check(client),
    )
    state = classify(cf_loss, cf_ms, g_loss, g_ms, dns_cf, code)
    ts = int(time.time())
    with db.db() as c:
        c.execute(
            "INSERT OR REPLACE INTO rounds VALUES (?,?,?,?,?,?,?,?,?,?)",
            (ts, cf_loss, cf_ms, g_loss, g_ms, dns_cf, dns_ph, code, hms, state),
        )
    print(f"{ts} {state:8} cf={cf_ms} g={g_ms} dns={dns_cf} http={code}", flush=True)


async def ip_check(client):
    try:
        r = await asyncio.wait_for(client.get("https://api.ipify.org"), timeout=10)
        ip = r.text.strip()
    except Exception:
        return
    if not ip or len(ip) > 45:
        return
    with db.db() as c:
        last = c.execute("SELECT ip FROM ip_log ORDER BY ts DESC LIMIT 1").fetchone()
        if last is None or last["ip"] != ip:
            c.execute("INSERT OR REPLACE INTO ip_log VALUES (?,?)", (int(time.time()), ip))


def cleanup():
    cutoff = int(time.time()) - RETENTION_DAYS * 86400
    with db.db() as c:
        c.execute("DELETE FROM rounds WHERE ts < ?", (cutoff,))


async def run():
    n = 0
    async with httpx.AsyncClient(timeout=8) as client:
        while True:
            started = time.monotonic()
            try:
                await one_round(client)
                if n % 10 == 0:
                    await ip_check(client)
                if n % 2880 == 0:
                    cleanup()
            except Exception as e:
                print("round failed:", repr(e), flush=True)
            n += 1
            await asyncio.sleep(max(1, INTERVAL - (time.monotonic() - started)))
