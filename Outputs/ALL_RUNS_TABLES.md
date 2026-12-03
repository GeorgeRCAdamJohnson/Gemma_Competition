All our runs, Gemma 4 31B and E4B. "solved / tasks" counts graded local attempts (deduplicated); lb_draws are our public leaderboard scores for that exact config. Local rates only compare within the same task set: "85 live" and "39 cohort" are fixed sets of tasks whose gold patch passes in our environment, the other sets were picked for hard, flaky or time-bound tasks, so their rates run higher or lower by design.

**Gemma 4 31B**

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

**Gemma 4 E4B**

| config | solved | tasks | local_rate | lb_draws | task set |
| --- | --- | --- | --- | --- | --- |
| H3P: best-of-3 + provisional root (submitted 12-01) | 57 | 156 | 36.5% | pending | 39 cohort x4 (vs H3 53/156) |
| H3P on the hard subset | 44 | 176 | 25.0% |  | 22 hardest tasks x8 |
| H3P2: H3P + re-read / skill_name prompt rules | 51 | 176 | 29.0% |  | 22 hardest tasks x8 (vs H3P 44/176) |
| H3: best-of-3 hybrid (submitted 11-30) | 182 | 507 | 35.9% | 0.06 | 39 cohort x13 (Kaggle 6 + Colab 3 + H3P run 4) |
| H3L: best-of-3 + fresh-context loop (stopped) | 2 | 11 | 18.2% |  | first tasks only; ~2x slower |
| v1.1 no-LoRA, 15-min cap (H3 baseline) | 839 | 2691 | 31.2% | 0.01 | 39 cohort x69 (6 kernels + H3 A/B) |
| v1.1 + repair-decisions LoRA, 15-min cap | 240 | 780 | 30.8% | 0.06 | 39 cohort x20 |
| v1.1 + multi-flaw LoRA ep2 | 242 | 780 | 31.0% |  | 39 cohort x20 |
| v1.1 + multi-flaw LoRA ep3 | 119 | 390 | 30.5% |  | 39 cohort x10 |
| v1.1 + multi-flaw LoRA ep4 (guarded) | 122 | 390 | 31.3% |  | 39 cohort x10 |
| repair-decisions v1 + search rule (LoRA) | 130 | 390 | 33.3% | Notebook Timeout | 39 cohort x10, /tmp |
| repair-decisions v1 + search rule, no LoRA | 118 | 390 | 30.3% |  | 39 cohort x10, /tmp |
| repair-decisions v1 (LoRA) | 233 | 780 | 29.9% | 0.05, 0.06, 0.08, 0.05, 0.05, 0.03, 0.06 | 39 cohort x20 |
| repair-decisions v1 + localize rule | 118 | 390 | 30.3% |  | 39 cohort x10 (control 115/390) |
| repair-decisions v1 + verifier include_contents none | 110 | 390 | 28.2% |  | 39 cohort x10 |
| gate v1.1 (vs gate v1 27/80) | 35 | 80 | 43.8% |  | 8 cannot-compare tasks x10 |
| evidence-to-edit seed LoRA | 101 | 351 | 28.8% | 0.05 | 39 cohort x9 |
| tool-state p5 base / adapter | 189 | 624 | 30.3% |  | 39 cohort x16 (adapter 178/624) |
| pack2 retry, verifier none | 252 | 858 | 29.4% |  | 39 cohort x22 |
| pack1 fresh retry (80 calls / 30 min) | 240 | 780 | 30.8% | 0.01, 0.06 | 39 cohort x20 |
| fresh retry repro | 184 | 624 | 29.5% |  | 39 cohort x16 (retry repro 71/312) |
| cap 50 calls / 20 min | 110 | 422 | 26.1% |  | 39 cohort (cap 40/12: 83/381) |
| slots per lane 8 vs 12 | 48 | 156 | 30.8% |  | 39 cohort x4 (12 slots: 45/156) |
| sequential vote V_vote | 124 | 260 | 47.7% |  | 26 cohort x10 (pack1 119/260) |
| fixer thinking 4096 / 2048 / 0 | 35 | 100 | 35.0% |  | 20 tasks x5 (2048: 28, 0: 24) |
| swing baseline (repeats) | 594 | 1700 | 34.9% |  | 17 swing tasks x100 |
| multi-flaw LoRA ep2 / ep4 / ep7 | 329 | 850 | 38.7% |  | 17 swing x50: ep4 329, ep2 314/850, ep7 79/233 |
| E4B ca5 anchor-grep |  |  |  | 0.03 | board only |

Notes:
- 31B: every config on the 85 live tasks lands at 34-40%, ours and the public ones alike, and the board draws of one config spread more (0.13-0.20) than the gaps between configs.
- E4B: every single-attempt config sits at 28-33% on the 39 cohort, whatever the prompt, rule, retry loop or LoRA. Only the best-of-3 arms (three attempts in parallel, test-checked, majority pick) are higher, at 36-37%. On the board the E4B packs score 0.01-0.08.
- "board only" rows are configs whose local runs were small gates not stored as graded attempts.