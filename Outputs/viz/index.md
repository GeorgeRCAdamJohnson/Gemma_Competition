# Visualizations - built 2026-12-02 18:45

Regenerate: `python Outputs/_viz_all.py`

Four-tab HTML record: `Write-up/gemma-agent-score-record.html` (hand-maintained; its score chart is rebuilt from the submission cache by `python Write-up/_rebuild_score_svg.py`, checks: `python Write-up/_check_score_record.py`).

## Board submissions over time (public and private)
![Board submissions over time (public and private)](01_board_timeline.png)

31B draws fall from public 0.12-0.20 to private 0.08-0.18. The selected finals (stars) scored 0.13 and 0.03 private; an unselected 10-20 draw held 0.18 on both boards.

## E4B arms on the 39
![E4B arms on the 39](02_e4b_arms_39.png)

Fresh retry ~11.5-12 vs plain 9.8 locally - but pack 1 scored 0.01 on the board (transfer).

## 31B rounds on 85 live
![31B rounds on 85 live](03_31b_85_rounds.png)

Rock-steady 32-34 regardless of prompt add-ons; uncapped v7 also 34.

## Timeout recovery A/B
![Timeout recovery A/B](04_timeout_ab.png)

10-min cap converts the time-bound tasks (12 of 19 C solves landed after 8 min).

## 31B server telemetry
![31B server telemetry](05_telemetry.png)

Power-limited at ~69 W; per-sequence speed drops 30 -> 23 tok/s at 4 in flight; chunk tails idle.

## E4B fresh-retry mechanism
![E4B fresh-retry mechanism](06_e4b_retry_mechanism.png)

80% of solves are attempt 1; the retry adds 31 conversions, half via the syntax check.

## Practice vs board transfer
![Practice vs board transfer](07_transfer.png)

Hidden repos != practice repos (host-confirmed). Weaker model + task-specific gains transfer worst.

## 31B per-task heatmap
![31B per-task heatmap](08_31b_task_heatmap.png)

~28 always / ~8 flippy / ~49 never - the flippy middle is where every lever lives.

## 31B model-turn time distribution
![31B model-turn time distribution](09_31b_turn_times.png)

Turns > 60 s are a small share of turns but a large share of the clock in timeout runs; they carry ~10k chars of text before a run_command.

## Board history by phase (paper Fig. 1)
![Board history by phase (paper Fig. 1)](10_phase_timeline.png)

Fast start, a 10-day plateau during the 31B-only/LoRA phase, gains to ca5's 0.20 by 10-30, then a month of E4B work (intel DB, adapters, best-of-3) whose board draws stayed at 0.01-0.08.

## Model-size ladder
![Model-size ladder](11_size_ladder.png)

Identical v6w prompt + 6 rich tasks: 31B 4, 12B 3, E4B 3, E2B 0 (log L11433-11452). Tiny n - it showed small models were viable proxies, not that they match the 31B.

## Private vs public, every draw
![Private vs public, every draw](12_private_vs_public.png)

Private keeps about 0.82 of public for the 31B and less for E4B. Within a pack, a draw's public score did not predict its private score.

## Private leaderboard distribution
![Private leaderboard distribution](13_private_leaderboard.png)

The board is compressed: 0.18 shares ranks 44-305 (inside the top 5%), 0.13 shares 3,000-4,460. One task (0.017) moves a team hundreds of places.

## E4B best-of-3 results
![E4B best-of-3 results](14_best_of_3.png)

Locally +2.1 tasks per round over the baseline, x1.47 on all 129 public tasks in a scorer-like sandbox, and a steady 23.2 of 49 over 14 rounds. Board draws 0.06 and 0.05 public, 0.03 private.

## Gradable tasks: old env vs scorer-like
![Gradable tasks: old env vs scorer-like](15_env_gap.png)

install_test_dependencies returned early for the subprocess sandbox, so 55 public tasks could never pass. 10 of best-of-3's 28 solves in the scorer-like run were on tasks we had never measured.

