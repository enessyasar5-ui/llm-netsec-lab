# scripts

Small shell scripts so I don't have to remember the long docker commands. Run them from the repo root.

**start-lab.sh** starts Ollama, the nginx rate limit and Suricata. It makes the log folders first, for the same root-owned-folder reason as below.

**pull-model.sh** downloads the two models into the Ollama container: `qwen2.5:0.5b` for chat and `all-minilm` for embeddings. Only needed once, because the models are kept in a Docker volume (`ollama-models`) and survive `docker compose down`. About 450 MB in total.

**smoke-test.sh** checks that the server is up and actually answers: it asks for the version, lists the installed models and generates one sentence. It also shows the problem this lab is about: none of these requests need a password or a token, anyone who can reach the port can do all of it.

**run-traffic.sh** starts the normal-users client (see `client/README.md`).

**run-attack.sh** starts the attacker (see `attacker/README.md`). Pick the attacks with `ATTACK=...`.

**run-experiments.sh** runs all six experiments one after the other (no attack, flood and resource, each without and with the rate limit) and keeps each run's logs in `results/runs/`. About 40 minutes. The scenarios, durations and seed can be changed with env vars, they're listed at the top of the script.

**analyze.sh** reads `results/runs/` and writes `results/summary.md`, `summary.json` and the charts. It runs in its own small container (`analysis/`), so matplotlib doesn't have to be installed, and that container has no network at all.

The run scripts do `mkdir -p logs` first. I found out that if the `./logs` folder doesn't exist, Docker creates it as root, and then the containers (which run as a normal user) can't write their logs.

If a script says "permission denied", it lost its executable bit. That happened to me when I edited the files from the Windows side. Fix it with `chmod +x scripts/*.sh`.
