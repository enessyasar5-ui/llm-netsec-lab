Is a difference bigger than what random runs give? Exact permutation test on the users' median (p50) of 5 runs against 5 runs. With 5 vs 5 the smallest possible p is 0.008, that means every run of one side was above every run of the other. p above 0.05 means I can't tell the two apart with this many runs.

| comparison | A mean (min-max) | B mean (min-max) | A / B | p |
|---|---|---|---|---|
| resource attack vs no attack (no limit, parallel 1) | 39.5 (29.77-47.03) | 2.45 (2.22-2.61) | 16.12 | 0.008 |
| flood vs no attack (no limit, parallel 1) | 6.4 (5.55-6.75) | 2.45 (2.22-2.61) | 2.61 | 0.008 |
| flood: no limit vs rate limit (parallel 1) | 6.4 (5.55-6.75) | 3.28 (3.1-3.4) | 1.95 | 0.008 |
| resource: no limit vs rate limit (parallel 1) | 39.5 (29.77-47.03) | 39.07 (29.08-50.95) | 1.01 | 0.913 |
| resource, no limit: parallel 1 vs parallel 4 | 39.5 (29.77-47.03) | 40.85 (21.81-48.89) | 0.97 | 0.817 |
| flood, no limit: parallel 1 vs parallel 4 | 6.4 (5.55-6.75) | 7.38 (6.8-7.85) | 0.87 | 0.008 |
| no attack: parallel 1 vs parallel 4 | 2.45 (2.22-2.61) | 2.64 (2.58-2.73) | 0.93 | 0.024 |
