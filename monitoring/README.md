# monitoring

An optional live dashboard. The experiments don't need it; it's for watching an attack while it happens.

```bash
./scripts/start-lab.sh
./scripts/start-monitoring.sh   # then open http://127.0.0.1:3000
```

Three containers, all in the `monitoring` compose profile so they only start when asked:

- **exporter** (`exporter/exporter.py`): my own small Prometheus exporter. It follows nginx's `access.jsonl` and Suricata's `eve.json` like `tail -F` and turns them into counters: requests by who sent them and by status (so the 429s and 403s are visible), how long nginx took, and alerts by rule. I wrote my own because nginx's built-in status page only counts connections and requests, without status codes, and Suricata doesn't export alerts to Prometheus by itself.
- **prometheus**: collects the exporter's numbers every 5 seconds. It keeps them only in memory (tmpfs), so they're gone when it stops.
- **grafana**: the dashboard (`grafana/dashboards/lab.json`) with four panels: requests per second by status, 429s by sender, slowest 5% of request times by sender, and Suricata alerts per minute by rule. It's provisioned from files, so there's nothing to click together.

Grafana only listens on `127.0.0.1`. Login is switched off completely and everyone gets a read-only view, so there's no admin password in the repo or a default one left on. I checked that `admin:admin` gets a 403 on the admin API.

All three run without capabilities and with memory limits (64 MB, 256 MB, 512 MB). Grafana needed 512 MB: with 256 MB it got killed on start. Grafana is also the only one not on a read-only file system, because it copies its plugins into its data folder and runs them from there.

In a test with a short flood and the admin attack through nginx, Prometheus showed the attacker's 200s, 429s and 403s, and the flood and admin alerts, and Grafana returned the same data for its panels.

The cloud version of this would be CloudWatch, or Amazon Managed Prometheus and Managed Grafana, see [docs/cloud-mapping.md](../docs/cloud-mapping.md).
