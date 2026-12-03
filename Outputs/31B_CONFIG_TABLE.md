| config | solved | tasks | local_rate | lb_draws | task set |
| --- | --- | --- | --- | --- | --- |
| ca5 (anchor-grep rule, no sub-agents) | 159 | 425 | 37.4% | 0.20, 0.18, 0.17, 0.17, 0.17, 0.13 | 85 live (5 runs; one from the log) |
| ca5 + presubmit check | 33 | 85 | 38.8% |  | 85 live |
| ca5 + ayush adapter | 63 | 170 | 37.1% |  | 85 live x2 |
| sibling-rule arm (log) | 33 | 85 | 38.8% |  | 85 live |
| public: ayush prompt + adapter | 34 | 85 | 40.0% |  | 85 live |
| public: ayush prompt | 32 | 85 | 37.6% |  | 85 live |
| public: bliverrigpdoge (40 calls) | 31 | 85 | 36.5% |  | 85 live |
| public: denpugovkin | 30 | 85 | 35.3% | (their 0.22) | 85 live |
| public: flexonafft v2 | 29 | 85 | 34.1% |  | 85 live |
| v7 uncapped (log) | 35 | 129 | 27.1% | 0.13 (v7-D) | full 129, includes dead tasks |
| B+C (ca5 + 10-min cap + 60 s cmd) | 53 | 96 | 55.2% | 0.15, 0.17, 0.13, 0.18, 0.15, 0.18, 0.17 | 16 flaky tasks x6 |
| B+C + search rule | 46 | 96 | 47.9% |  | 16 flaky x6 |
| B+C regression check | 22 | 24 | 91.7% |  | always-solved tasks |
| B+C + harness-facts prompt | 13 | 18 | 72.2% |  | 1 round, stopped (B+C 10/18) |
| facts, 40 calls | 7 | 13 | 53.8% |  | 1 round, stopped (28 calls: 6/14) |
| time10 (10-min cap) | 19 | 36 | 52.8% |  | 6 time-bound tasks x6 |
| cmd60 (60 s command timeout) | 16 | 36 | 44.4% |  | 6 time-bound tasks x6 |
| ca5 on the timeout set | 9 | 36 | 25.0% |  | 6 time-bound tasks x6 |
| A3 (delimiter fix) |  |  |  | 0.18, 0.18, 0.12, 0.17, 0.17 | board only |
| A23 / A17 / v6w |  |  |  | 0.15 / 0.15 / 0.15 | board only |
| A25 router / v6w temp 1.0 |  |  |  | 0.13 / 0.13 | board only |
| v6 / per-task branching |  |  |  | 0.12 / 0.12 | board only |
| v1 / v15 / v10 |  |  |  | 0.10 / 0.10, 0.08 / 0.08 | board only |
| v19v3 (LoRA) |  |  |  | 0.05 | board only |
| ca5 cap50-20 |  |  |  | Notebook Timeout | board only |
