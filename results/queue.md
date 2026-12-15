The gate's line off and on. mean (min-max) over the runs, user numbers are for requests that started while the attack was running (baseline: the same part of the run).

| run | n | user p50 s | user p95 s | user max s | user requests | user errors | attacker ok | attack lasted s |
|---|---|---|---|---|---|---|---|---|
| baseline | 5 | 2.31 (2.27-2.35) | 3.46 (2.53-4.03) | 3.82 (2.69-4.54) | 32.6 (25-38) | 0 (0-0) | 0 (0-0) | 240.44 (240.4-240.6) |
| one-off | 5 | 9.72 (7.21-11.02) | 18.52 (15.97-20.5) | 18.52 (15.97-20.5) | 5.8 (4-8) | 0 (0-0) | 4 (4-4) | 60.0 (56.7-67.7) |
| one-on | 5 | 5.58 (3.44-6.99) | 10.72 (7.0-14.79) | 10.72 (7.0-14.79) | 5.6 (4-8) | 0 (0-0) | 4 (4-4) | 40.68 (36.7-44.0) |
| atonce-off | 5 | 26.92 (20.05-34.25) | 31.78 (29.32-34.98) | 31.78 (29.32-34.98) | 2 (2-2) | 0 (0-0) | 4 (4-4) | 33.28 (29.7-35.7) |
| atonce-on | 5 | 7.12 (3.23-9.07) | 11.7 (8.38-13.95) | 11.7 (8.38-13.95) | 5.4 (3-8) | 0 (0-0) | 4 (4-4) | 45.24 (33.9-49.5) |

Line off vs on, exact permutation test on the runs' values:

| attack | number | off | on | p |
|---|---|---|---|---|
| one | user p50 s | 9.72 (7.21-11.02) | 5.58 (3.44-6.99) | 0.008 |
| one | user p95 s | 18.52 (15.97-20.5) | 10.72 (7.0-14.79) | 0.008 |
| one | user max s | 18.52 (15.97-20.5) | 10.72 (7.0-14.79) | 0.008 |
| atonce | user p50 s | 26.92 (20.05-34.25) | 7.12 (3.23-9.07) | 0.008 |
| atonce | user p95 s | 31.78 (29.32-34.98) | 11.7 (8.38-13.95) | 0.008 |
| atonce | user max s | 31.78 (29.32-34.98) | 11.7 (8.38-13.95) | 0.008 |

The attacker's own requests, all runs together:

| run | requests | median s | slowest s |
|---|---|---|---|
| one-off | 20 | 13.6 | 23.1 |
| one-on | 20 | 10.5 | 14.8 |
| atonce-off | 20 | 17.4 | 34.8 |
| atonce-on | 20 | 25.7 | 48.6 |
