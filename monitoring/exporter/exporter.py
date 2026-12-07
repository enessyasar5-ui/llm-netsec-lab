# Small Prometheus exporter for the lab. It follows two log files and turns
# them into numbers Prometheus can scrape:
#   nginx access.jsonl -> requests by status (so 429s are visible), request time
#   suricata eve.json  -> alerts by rule
# nginx's own stub_status page can't do this, it doesn't split by status code.
import json
import os
import time

from prometheus_client import Counter, Histogram, start_http_server

LOG_DIR = os.environ.get("LOG_DIR", "/logs")
NGINX_LOG = os.path.join(LOG_DIR, "nginx", "access.jsonl")
EVE_LOG = os.path.join(LOG_DIR, "suricata", "eve.json")
PORT = int(os.environ.get("PORT", "9200"))

ROLES = {"172.28.0.10": "ollama", "172.28.0.11": "ratelimit",
         "172.28.0.20": "users", "172.28.0.30": "attacker",
         # secure mode (docker-compose.secure.yml) puts ollama and nginx's
         # second leg on the 172.29 network
         "172.29.0.10": "ollama", "172.29.0.11": "ratelimit"}

requests = Counter("lab_nginx_requests_total", "Requests seen by the rate limit",
                   ["role", "status", "uri"])
request_time = Histogram("lab_nginx_request_seconds", "How long nginx took per request",
                         ["role"], buckets=(0.1, 0.5, 1, 2, 5, 10, 20, 30, 60, 120, 300))
alerts = Counter("lab_suricata_alerts_total", "Suricata alerts", ["signature", "src_role"])

# URIs in the label are cut to the endpoint, so the number of series stays small
KNOWN_URIS = ("/api/chat", "/api/generate", "/api/embed", "/api/tags", "/api/show",
              "/api/version", "/api/ps", "/api/pull", "/api/push", "/api/copy",
              "/api/create", "/api/delete", "/v1/chat/completions")


def role(ip):
    return ROLES.get(ip, "other")


def short_uri(uri):
    return uri if uri in KNOWN_URIS else "other"


class Follower:
    """Reads new lines from a file, like tail -F. Starts over if the file is replaced."""

    def __init__(self, path):
        self.path = path
        self.f = None
        self.inode = None

    def lines(self):
        try:
            st = os.stat(self.path)
        except FileNotFoundError:
            return []
        if self.f is None or st.st_ino != self.inode or st.st_size < self.f.tell():
            if self.f:
                self.f.close()
            # kept open on purpose between calls, like tail -F
            self.f = open(self.path, encoding="utf-8")  # noqa: SIM115
            self.inode = st.st_ino
        out = []
        while True:
            pos = self.f.tell()
            line = self.f.readline()
            if not line:
                break
            if not line.endswith("\n"):   # half-written line, read it next time
                self.f.seek(pos)
                break
            out.append(line)
        return out


def handle_nginx(line):
    e = json.loads(line)
    r = role(e.get("src", ""))
    requests.labels(r, str(e.get("status")), short_uri(e.get("uri", ""))).inc()
    request_time.labels(r).observe(float(e.get("request_time", 0)))


def handle_eve(line):
    e = json.loads(line)
    if e.get("event_type") != "alert":
        return
    src = e.get("src_ip", "")
    # nginx forwarding a request to ollama = a copy of one already counted
    if role(src) == "ratelimit" and role(e.get("dest_ip", "")) == "ollama":
        return
    alerts.labels(e["alert"]["signature"], role(src)).inc()


def main():
    start_http_server(PORT)
    print(f"exporter on :{PORT}, reading {NGINX_LOG} and {EVE_LOG}", flush=True)
    sources = [(Follower(NGINX_LOG), handle_nginx), (Follower(EVE_LOG), handle_eve)]
    while True:
        for follower, handle in sources:
            for line in follower.lines():
                try:
                    handle(line)
                except (ValueError, KeyError):
                    pass   # one broken line shouldn't stop the exporter
        time.sleep(1)


if __name__ == "__main__":
    main()
