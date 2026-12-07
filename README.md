# LTE Black Box

[![CI](https://github.com/Varoek/lte-black-box/actions/workflows/ci.yml/badge.svg)](https://github.com/Varoek/lte-black-box/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12-blue)
![License](https://img.shields.io/badge/license-MIT-green)

A flight recorder for an unreliable internet link. It checks connectivity every 30 seconds, stores every result in SQLite,
shows a live status page, and exports metrics to Prometheus and Grafana.

I built it for a homelab that sits behind a 4G/LTE connection with carrier-grade NAT (CGNAT). When something broke, I could not tell
whether the carrier, the Cloudflare tunnel or my local DNS was at fault. Now the data answers that.

## Screenshots

| Grafana: LTE Black Box dashboard | Grafana: Node Exporter (Docker host) |
|---|---|
| ![LTE Black Box dashboard](docs/images/grafana-dashboard.png) | ![Node Exporter dashboard](docs/images/node-exporter.png) |

## What it checks

Every 30 seconds, in parallel:

| Check | How | What a failure means |
|---|---|---|
| Ping 1.1.1.1 and 8.8.8.8 | 3 packets each, parses loss and average RTT | Both fail = the link is **down** |
| DNS via 1.1.1.1 | async DNS lookup with timing | DNS or UDP path problem on the carrier |
| DNS via a local resolver (Pi-hole) | same, stored but not counted against the link | Local problem, not the ISP |
| HTTP GET of a public URL | full path out through Cloudflare and back through a tunnel | Pings fine but this fails = tunnel or origin problem |
| Public IP (every 5 min) | logs only when it changes | Carrier reconnects / address changes |

Each round is classified as `ok`, `degraded` or `down` (see `classify()` in `app/collector.py`).

## Architecture

```mermaid
flowchart LR
  subgraph app [lteblackbox container]
    A[collector: ping, DNS, HTTP] --> B[(SQLite)]
    B --> C[FastAPI + HTMX: live page and daily summary]
    B --> D[/metrics endpoint/]
  end
  D --> E[Prometheus]
  F[node-exporter] --> E
  E --> G[Grafana]
```

Two views of the same data on purpose: a small custom page with SQL-based daily summaries, and the standard
Prometheus + Grafana stack for dashboards and alerting.

## Quick start

Requirements: Docker with the Compose plugin.

```bash
git clone https://github.com/Varoek/lte-black-box.git
cd lte-black-box
cp .env.example .env                      # then edit .env (set the Grafana password at least)
docker network create proxy-net           # once, if you do not already have this network
mkdir -p storage/data storage/prometheus-data storage/grafana-data
sudo chown -R 65534:65534 storage/prometheus-data    # Prometheus runs as "nobody"
sudo chown -R 472:472 storage/grafana-data           # Grafana runs as uid 472
docker compose -f docker-compose.yml -f docker-compose.local.yml up -d --build
```

Open the live page at http://localhost:8000 and Grafana at http://localhost:3000 (user `admin`, password from `.env`).

Behind a reverse proxy instead? Skip `docker-compose.local.yml` and point your proxy at `lteblackbox:8000` and `grafana:3000`.

## Configuration

All settings are environment variables, set in `.env`.

| Variable | Default | Meaning |
|---|---|---|
| `GRAFANA_ADMIN_PASSWORD` | (required) | Grafana admin password |
| `DATA_DIR` | `./storage` | Host folder for SQLite, Prometheus and Grafana data |
| `TZ` | `UTC` | Container timezone |
| `UTC_OFFSET_HOURS` | `0` | Offset used for the daily summary (e.g. `8` for UTC+8) |
| `INTERVAL` | `30` | Seconds between check rounds |
| `TUNNEL_URL` | `https://example.com` | Public URL fetched to test the tunnel / outbound path |
| `PIHOLE_IP` | `192.168.1.1` | Local DNS resolver to time (any resolver works) |
| `GRAFANA_ROOT_URL` | `http://localhost:3000` | Public address of Grafana behind a proxy |

## Prometheus metrics

Served at `/metrics`, scraped every 30 seconds.

| Metric | Type | Labels |
|---|---|---|
| `lte_ping_ms` | gauge | `target` |
| `lte_ping_loss_percent` | gauge | `target` |
| `lte_dns_ms` | gauge | `resolver` |
| `lte_http_ms`, `lte_http_status_code` | gauge | |
| `lte_state` | gauge | `state` (ok, degraded, down) |
| `lte_state_code` | gauge | 0 ok, 1 degraded, 2 down |
| `lte_ip_changes_total` | counter | |
| `lte_last_round_timestamp_seconds` | gauge | |

A failed check has no sample (a gap in the graph) instead of a fake zero.

## Grafana dashboard

The dashboard is saved as JSON in `grafana/dashboards/`. To import it: Grafana -> Dashboards -> New -> Import ->
Upload dashboard JSON file -> choose the Prometheus data source -> Import.

## Project structure

```
app/            collector, SQLite access, queries, metrics, FastAPI routes, HTML templates
tests/          pytest suite (classification, ping parsing, SQL queries, metrics output)
prometheus/     scrape configuration
grafana/        data source provisioning and the exported dashboard
.github/        CI: tests and Docker build on every push
```

## Tests and CI

```bash
pip install -r requirements.txt -r requirements-dev.txt
pytest -q
```

GitHub Actions runs the tests, validates `docker-compose.yml` and builds the image on every push and pull request.

## Design decisions

- **Failed checks are stored as missing values, not zeros**, so averages and graphs are not polluted.
- **Local DNS failures do not mark the link degraded.** If the local resolver dies, that is not the ISP's fault.
- **The HTTP check forces public DNS (1.1.1.1)**, so it really tests the tunnel path instead of a local split-horizon shortcut.
- **Raw numbers are kept in every row**, so the classification rules can be changed and old data re-evaluated with a single `UPDATE`.
- **The web page ships its own HTMX file**, because a connectivity monitor should not need the internet to draw its page.
- **Containers have memory and CPU limits**, and nothing is published to the internet.

## Results

My own link, measured with this tool:

- Monitoring period: [FILL] days
- Reachable: [FILL]%
- Worst hour of the day: [FILL]
- Public IP changes: [FILL]
- One thing that surprised me: [FILL]

## Limitations

- One vantage point: it measures the link from the inside only.
- ICMP can be rate-limited by some carriers, which may show as loss.
- If the whole link is down, alerts cannot be delivered until it recovers. A real outage alarm needs an external heartbeat.

## Roadmap

Planned work is tracked in the Issues tab.

## License

MIT, see `LICENSE`.
