# First attack: reconnaissance. Before doing any damage an attacker looks around.
#   1. a quick TCP port scan to see what's open on the box
#   2. poking at ollama's HTTP endpoints to learn the version, the models, etc.
# None of this breaks anything, but in the traffic it stands out: lots of different
# ports and endpoints tried in a short time, which a normal user never does.
import socket
import time

import httpx

from attacks.base import Attack, register

# a handful of common ports. 11434 is ollama's default; the rest are things an
# attacker would hope to find (ssh, web servers, redis, grafana...).
PORTS = [22, 80, 443, 3000, 5000, 6379, 8080, 9090, 11434]

# read-only endpoints that give away what the server is and what it's running
PROBES = [
    ("GET", "/"),
    ("GET", "/api/version"),
    ("GET", "/api/tags"),
    ("GET", "/api/ps"),
    ("POST", "/api/show"),
]


@register
class Recon(Attack):
    name = "recon"
    description = "port scan + poking at ollama's endpoints to see what's there"

    def run(self):
        self.scan_ports()
        self.probe_endpoints()

    def scan_ports(self):
        for port in PORTS:
            if self.stop.is_set():
                return
            start = time.time()
            s = socket.socket()
            s.settimeout(1.0)
            try:
                s.connect((self.host, port))
                self.log.event(f"tcp/{port}", start, "open")
            except Exception as e:
                self.log.event(f"tcp/{port}", start, "closed", error=type(e).__name__)
            finally:
                s.close()

    def probe_endpoints(self):
        with httpx.Client(base_url=self.base_url, timeout=10) as client:
            for method, path in PROBES:
                if self.stop.is_set():
                    return
                start = time.time()
                try:
                    # /api/show wants a model name; an empty body still tells us
                    # the endpoint is there, which is all recon cares about
                    body = {} if method == "POST" else None
                    r = client.request(method, path, json=body)
                    self.log.event(path, start, r.status_code,
                                   method=method, bytes=len(r.content))
                except Exception as e:
                    self.log.event(path, start, "error",
                                   method=method, error=type(e).__name__)
