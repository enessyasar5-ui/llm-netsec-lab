# sensor

Suricata, an open source IDS (intrusion detection system). It reads the network traffic, checks it against rules and writes an alert when a rule matches. It doesn't block anything, it only watches.

## Where it listens

At first I wanted to put Suricata inside the Ollama container's network (`network_mode: service:llm-server`), so it sees what reaches the server. The problem showed up once nginx was in front of Ollama: then every request reaching Ollama comes from nginx, and Suricata can't tell the attacker from a normal user anymore.

So it listens on the Docker network's bridge instead (`br-llmlab`). The bridge is like the switch all the containers are plugged into, and listening on it is like a mirror port on a real switch: Suricata sees every container talking to every other one. For that it runs with `network_mode: host` (host here is Docker's Linux VM, not my Windows) and all other capabilities are dropped. It needs `NET_ADMIN` and `NET_RAW` to capture packets and `SYS_NICE`; with those the image switches from root to its own `suricata` user (with my user id) before starting. The image's start script also needs `CHOWN`, `DAC_OVERRIDE`, `FOWNER`, `SETUID`, `SETGID` and `SETPCAP` for that switch, which I found out one error at a time after dropping everything. Once it runs, only the three capture ones are left (checked in `/proc/1/status`: uid 1000, capabilities `NET_ADMIN`, `NET_RAW`, `SYS_NICE`).

Two flags matter in `docker-compose.yml`:

- `-k none` turns off checksum checks. Inside Docker the network card leaves checksums for "later", so captured packets look broken and Suricata would ignore them.
- `-S /rules/local.rules` loads only my rules, no downloaded rule sets. I wanted to see what my own rules catch and keep the lab offline.

Every container has a fixed IP (see `docker-compose.yml`), so in an alert I can see who it was: `.10` Ollama, `.11` nginx, `.20` normal users, `.30` attacker.

Alerts go to `logs/suricata/eve.json` (or the run's folder in `results/runs/`), one JSON object per line.

## The rules

All in `rules/local.rules`, each with a comment on why it's there.

**recon.** A port scan hits many closed ports, and closed ports answer with a TCP reset. Normal users only use the one open port, so they don't get resets. The rule alerts when one address gets 5+ resets in 10 seconds. The first version didn't fire at all: I matched only the RST flag, but a closed port sends RST+ACK. `flags:R+` (RST plus anything) fixed it. Two more rules catch `/api/version` and `/api/ps`, which tell you what's running and which my normal client never calls. I left out `/api/tags` and `/api/show` on purpose, because a normal chat app calls those too.

**admin.** Any use of `/api/copy`, `/api/create`, `/api/delete`, `/api/pull` or `/api/push`. A chat app never needs them.

**flood.** More than 30 generate/chat requests in 10 seconds from one address. Two normal users together send about one every 4 seconds.

**cost.** This is where it gets interesting. Suricata can't count tokens, but Ollama speaks plain HTTP and the JSON body is readable, so it can look at what the request asks for:

- a body over 20 KB (the long-prompt attack is ~36 KB, normal prompts are a few hundred bytes)
- `num_predict` or `max_tokens` of 1000 or more
- the client setting `num_ctx`
- `"raw": true`

## What it caught

When I ran each attack once against Ollama directly (`logs/validate`), with 2 minutes of normal traffic first:

- normal traffic, 23 requests in 2 minutes: 0 alerts
- recon: the version and ps probes; the port scan rule only after the RST+ACK fix
- admin: copy, create, pull and both deletes
- flood: the flood rule
- resource: all four cost rules

The numbers from the full experiments are in [results/RESULTS.md](../results/RESULTS.md).

## Limits

These rules work because I know my own lab: I know what my normal client sends, so I could pick thresholds it never reaches. On a real server with real users, a 20 KB prompt or `max_tokens: 2000` can be completely normal (pasting a document, asking for a long text). Then the cost rules would either fire all the time or need thresholds so high that they miss attacks.

Also everything here is plain HTTP. With TLS in front of Ollama (which a real deployment should have), Suricata only sees encrypted bytes and the cost and admin rules can't see anything. Only the port scan and flood (connection counting) would still work.

And it only detects. Even when the alert fires, the expensive request still runs.
