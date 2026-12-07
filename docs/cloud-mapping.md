# How this lab maps to the cloud

The lab runs on my laptop, but every piece has a cloud version. I wrote this down to make clear what the lab results say about a real deployment and what they don't. Nothing here has been deployed or tested in a cloud account yet; that's the v1.5 plan at the end.

## Piece by piece

**The Docker network → a VPC with a private subnet.** In the lab, Ollama sits on its own Docker network and its port is only published on `127.0.0.1`. In AWS the same idea is a private subnet (no public IP) plus a security group that only allows port 11434 from the front-end, not from the internet. GCP: VPC firewall rules. Kubernetes: a NetworkPolicy.

This matters more than it sounds. Ollama has no login at all, so whoever can reach the port can chat, pull and delete models (see the admin attack). An Ollama port open to the internet is a fully open admin API.

**No authentication → IAM / an API gateway.** Ollama has nothing like IAM. In the cloud you'd put something in front that checks who's calling: API Gateway with API keys or a JWT authorizer, or a load balancer with OIDC login. The lab doesn't have this yet; it's part of the gate I want to build after v1.

**Suricata on the bridge → traffic mirroring + an IDS.** My sensor listens on the Docker bridge like a mirror port. AWS has VPC Traffic Mirroring (copies the packets of a network interface to another instance, where Suricata can run), GCP has Packet Mirroring. That's the full-packet version.

The cheaper and more common thing is VPC Flow Logs. Those only have metadata: who talked to whom, on which port, how many bytes. No URL, no JSON body. So in the cloud, without mirroring, only my "network-level" rules would still work (the port scan, maybe the flood by counting connections). The admin and cost rules need to read the request, so they'd be blind. Same thing happens with TLS, as noted in [sensor/README.md](../sensor/README.md).

**nginx rate limit → WAF rate-based rules / API Gateway throttling.** AWS WAF rate-based rules count requests per IP (or per header, etc.) over a time window and block above a limit. API Gateway usage plans throttle requests per second per API key. GCP Cloud Armor has rate limiting too. All of them count requests, exactly like my nginx config. So whatever my experiments show for nginx should also hold for them: they can stop a request flood, but two very expensive requests look like nothing to them.

**Logs and charts → CloudWatch / Managed Prometheus and Grafana.** The JSON logs from the client, attacker, nginx and Suricata would go to CloudWatch Logs or a similar place. The optional Prometheus + Grafana setup in this repo maps to Amazon Managed Service for Prometheus and Amazon Managed Grafana.

## The main point

The classic cloud controls (security groups, flow logs, WAF rate limits, API throttling) all work on connections, packets or request counts. None of them know that one request can cost 100 times more than another, because the cost is in tokens and only the LLM server knows the token count.

The big hosted LLM APIs do know this: they limit tokens per minute, not only requests. But if you run your own model on your own GPUs, which is what this lab copies, you don't get that for free. Some newer "AI gateway" products add token-based limits in front of self-hosted models, and that's the direction I want to try with my own gate after v1.

## v1.5: the same lab in AWS (plan)

- one small EC2 instance in a private subnet running Ollama with the same small model (whether it fits into a free tier instance's memory is something I still have to test)
- a second instance or container with nginx in a public subnet, security group only allowing it to reach Ollama
- VPC Flow Logs on, to compare what they show against Suricata
- Traffic Mirroring to a Suricata instance, if the cost is acceptable (it isn't free)
- everything written as Terraform so it can be created and destroyed in one command and I don't forget something running
