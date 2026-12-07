| run | user p50 | user p95 | user TTFT p95 | user errors | attacker ok / 429 | attacker tokens | alerts on attacker | false alarms | first alert |
|---|---|---|---|---|---|---|---|---|---|
| baseline-direct | 3.07 s | 3.5 s | 0.27 s | 0/28 | 0 / 0 | 0 | 0 | 0 | - |
| flood-direct | 13.46 s | 19.62 s | 13.72 s | 0/15 | 349 / 0 | 14236 | 1 | 0 | 2.35 s |
| resource-direct | 129.87 s | 161.9 s | 156.07 s | 0/4 | 4 / 0 | 16262 | 12 | 0 | 15.19 s |
| baseline-ratelimit | 3.16 s | 5.97 s | 2.74 s | 0/28 | 0 / 0 | 0 | 0 | 0 | - |
| flood-ratelimit | 7.97 s | 19.22 s | 11.73 s | 0/17 | 201 / 26022 | 8197 | 18 | 0 | 0.56 s |
| resource-ratelimit | 107.15 s | 109.82 s | 106.13 s | 0/4 | 4 / 0 | 15375 | 12 | 0 | 106.17 s |
