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
