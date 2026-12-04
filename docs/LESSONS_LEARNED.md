# Lessons learned: Gemma 4 Developer Agent competition (2026-10-01 to 2026-12-03)

This is the post-mortem. It is built from four range reads of `GEMMA_EXPERIMENT_LOG.md` (`Outputs/_lessons/part1-4.md`,
about 480 cited items), the submission record (`Outputs/_submissions.json`) and the final leaderboards
(`Outputs/_leaderboard/`). Every claim points to a log line (`L<n>`) or a file. The companion document
`docs/NEXT_COMPETITION_HANDOFF.md` turns these lessons into a start-up checklist.

## The result in one table

| | Value | Source |
|---|---|---|
| Final private score | 0.13 (31B ca5), rank 3,497 of 7,238 | `Outputs/_lb_final.py` |
| Best private draw we had | 0.18, an unselected 31B draw from 10-20 (ranks 44-305, silver band) | L26823 |
| Board submissions | 55, of which 48 scored and 7 lost (3 runtime exceeded, 3 notebook exceptions, 1 system error) | `_submissions.json` |
| What moved the board | three early mechanical fixes, all by 10-20 (below) | L6598, L7331, L11965 |
| What did not | more than 40 prompt arms, every LoRA adapter, task memory, best-of-3 | sections 4-5 |
| Private / public | 31B packs keep 0.76-0.81 of public, E4B 0.55-0.68; both boards are 58 tasks | L26857 |

## 1. What actually moved the score

Three changes account for the whole 31B gain from 0.10 to the 0.17-0.18 band, and all three were mechanical:

1. **Copying the budget recipe of public reference kernels** (10-11). Pulling and diffing four leaderboard kernels showed
   our config was starved (thinking 256, 15 calls, 24 turns, 120 s). The 28/8/80/240 recipe took the board from 0.12 to
   0.15. (L6598-6640, L8424-8446)
2. **Restoring the native edit tools** that an earlier version had dropped. (L7331-7357)
3. **The A3 delimiter example**, which fixed a tool-call serialization defect (corruption 0.258 to 0.006 on E4B,
   z = -6.90) and scored 0.18 vs 0.15. It is the only prompt change that transferred. (L11699-11741, L11965-11983)

Everything after 10-20 left the private mean where it was: the A3 hard, ca5 and ca5-with-caps packs average 7.6, 8.0
and 7.9 private tasks of 58 (`Outputs/_best_draws.py`). **Lesson: the cheap wins were in reading other people's
configs and fixing mechanical defects; once those were taken, tuning stopped paying, and we kept tuning for six more
weeks.**

## 2. Measure the instrument before measuring the agent

The single most repeated lesson in the log, written down by the project itself several times:

- *"Two identical-config reps of the same 129 tasks should have been the first experiment of the project, not the
  fortieth."* (L15070) The noise floor (sd about 1.5 tasks per pass) was measured in early November (L17702). Until
  then about two weeks of single-run prompt arms were read below the noise. (part 3, section 1)
- *"Gold-patch and empty-patch validation should have been the first two runs."* (L15337)
- The public denominator (58 tasks, truncated scores) was worked out on day 26 from the score histogram, for free.
  Before that, task arithmetic like "0.18 = 23/129" was wrong. (L12936) The private denominator was assumed to be
  about 71 until the board closed; it was 58. (L12963, L26857)
- A byte-identical resubmission would have measured board variance on day 1. Same-bytes draws later ranged 0.13 to
  0.20 (L18241), and the first "0.18 replicated" claim was two identical artifacts, not two draws. (L12715)
- The 6-task rich gate ran for about three days before the log called it "1 deterministic win + 4 coin flips".
  (L7534-7543)

**Lesson: in week one, measure the noise of every instrument (local rig, practice set, board) and the denominator of
every score. Size every A/B from that noise.** The sizing rule we ended with: sd 1.47 per round, about 9 rounds per arm
to detect +1.0 task, about 35 for +0.5. (L22401)

## 3. Local parity: the local rig was wrong in many independent ways

Each of these produced results that looked like model behaviour and were not:

| Parity break | Effect | Line |
|---|---|---|
| Interactive Kaggle session faster than the committed run | v10 "2/10" was 0/10 committed (both wins past the 300 s cap) | L4777 |
| Parallel scoring in one process | v9 1/10 parallel vs 0/10 serial | L4312 |
| 10-day-old harness README | compaction interval 5 vs the real 15; the whole compact5 arm rested on it | L8595 |
| Dev loop ignored `eval_config` caps | gates ran at 40/10 instead of 28/5 | L6464 |
| `swegemma eval` run without the grader's caps | "phantom budget"; uncapped numbers were upper bounds | L14098 |
| Declared model id mismatch | E4B kernel 0/129 in an hour of 4xL4 | L14240 |
| Editable install skipped for src-layout tasks | phantom `requests` solves | L14858, L16994 |
| Colab graded against Colab's own packages | needed a Kaggle-matched env tarball | L18774 |
| Workspaces on `/kaggle/working` instead of `/tmp` | tool output order differed in 35% of commands; a fake "adapter effect" of 60% vs 15% | L25538, L25502 |
| Test wheels missing or misconfigured | 74 of 129 tasks gradable vs 127 in a scorer-like env | L26734 |
| CRLF control prompt vs LF treatment | a confound in every E4B A/B for weeks | L17776 |
| vLLM with CUDA graphs skipped the LoRA on 25-30% of requests | earlier LoRA A/Bs partly measured base | L26170, L26412 |

The last environment gap was a known limit of the provided setup, and staying on the 74 gradable tasks was a
deliberate choice; the full 129-task run later showed the arm ranking was the same on both subsets (L26864). The rest
were our own reproduction errors.

**Lesson: build a parity checklist (caps, model id, workspace path, per-task environment, line endings, sequential
execution, adapter applied) and test the rig against a known board result before trusting it.**

## 4. For a weak model, local gains did not transfer; only board draws counted

| Pack | Local evidence | Board |
|---|---|---|
| E4B fresh retry | +1.7 to +2.2 tasks per pass, t = 3.2 and 3.9 | 0.01 and 0.06 public (L18697) |
| E4B search-rule pack | +1.6 per round, t 1.86 | timed out unscored (L26027) |
| E4B best-of-3 | +2.1 per round, z +2.45; 28 vs 19 on all 129 tasks | 0.025 private mean over 4 draws vs 0.037 for the single-attempt pack, plus 1 timeout (L26849) |

The forum showed on 11-08 that hidden tasks come from private repositories (L18587). Board/public ratios are about
0.35 for both models (L26298). On hidden tasks E4B solves about 2.4 of 58, so levers that convert "sometimes solved"
tasks have little to work on. **Lesson: treat a local gain for a weak model as a reason to spend a board draw, not as
evidence. Prefer levers that act on every task (mechanical fixes) over levers that act on the sometimes-solved middle.**

## 5. Big efforts that produced nothing on the board

| Effort | Duration | Outcome | Lines |
|---|---|---|---|
| Prompt arms (v3-v20, A4-A25, E4B H/L/R/V/T5 families, H3P2) | most of October and early November | more than 40 arms; one transferred (A3) | L5340, L12922, L19010, L26680 |
| LoRA, 31B and small models (Oct) | about 3 days plus audits | eight 31B levers closed; best board 0.05 | L9457 |
| LoRA, E4B (p5 tool-state, repair-decisions, multiflaw) | about 2 weeks | no checkpoint beat no-LoRA; the shipped "LoRA" was a 3-update pilot | L22099, L22848, L26063, L26401 |
| CPU corpus / training-data qualification | about 4 days | 0/0/0 qualified families | L25371 |
| Task memory (Kaggle v2-v10) | about 4 days | two paired results, both null or negative; the model never loaded the skill | L20211, L21203 |
| 12B serving tracks | about 2 days, twice | prize-excluded model; the same serving fix was rebuilt from scratch | L13755, L11350 |
| Best-of-3 | 5 days | locally the largest gain; on the board worse | L26849 |

**Lesson: set a kill date and a board checkpoint for every multi-day line before starting it, and stop when the cheap
test (pressure test, offline replay, one board draw) says no.** The pressure tests and offline replays that did run
were cheap and decisive (L6058, L25953).

## 6. The project kept re-learning what it already knew

- A self-audit found that **30% of corrected errors were retrieval failures**: the fact was already in the log. (L15549)
- The 12B `--hf-overrides` serving fix was rebuilt from scratch a week after it was found. (L11350)
- Four levers called "untested" in late November had been tested in October. (L22894, L22911, L23343)
- Sub-agents were recorded as refuted twice by 10-12 and built again on 10-27 (A25, 0.13). (L8339, L13449)
- "E4B ignores added prompt rules" was in the log by early November and re-learned with H3P2 on 12-01. (L26683)

The fixes, the FTS-indexed log (`kb/logdb.sqlite`, early November, L15613) and the per-attempt intel DB with
`q.py --prior` (11-21 onwards, L22307, L22903), came late. **Lesson: the searchable record is day-one infrastructure,
and the rule "search before proposing" belongs in steering from the start.**

## 7. Diagnose from traces, never from aggregates or a single example

- "Serialization is the root cause" from one trace was reversed by a 66-trajectory tally (search-death about 60%). (L6226)
- The fastapi_14492 "adapter effect" was a filesystem-order artifact, written from aggregates without reading traces. (L25502)
- "31% malformed tool names" came from 16 contexts selected because they had malformed calls. (L13909)
- "0 overflow attempts were ever resolved" was a recording artifact: the harness clears `error` on resolved attempts. (L25722)
- Outside review found three blocking errors in numbers logged as measured the same day. (L16332)

**Lesson: read all traces of an arm and its control before stating a mechanism; check whether the sample was
selected on the outcome; get an independent review of any number a decision rests on.**

## 8. Infrastructure that broke, and the guard each one needed

| Failure | Guard |
|---|---|
| Concurrent runs shared one git tree: 91 of 124 patches corrupted | per-run worktree, process lock (L12155) |
| Kaggle mount paths changed mid-competition; 3 GPU-hours burned before printing `is_dir()` | CPU-only mount smoke kernel (L10643) |
| Generated notebook cell had a syntax error; a full GPU run wasted | syntax pre-flight of every generated cell (L5458) |
| Suppressed `kaggle kernels push` output; a retry created a duplicate 4xL4 run | never retry a push; list versions first (L25836) |
| A dead vLLM lane produced 41 zero-call timeouts | dead-lane guard in `gpu_ab_run.py` (L26659) |
| Colab driver never exited; about 40 CU lost in one incident | ALL_DONE plus hard exit, billing watchdog (L18944) |
| Scheduler slept across Windows suspend and missed the reset | wall-clock polling, duplicate-submit check (L18423, L18723) |
| Kaggle 4xL4 bills 4x wall time; assumed 1x until 11-26 | quota ledger (L25917) |
| A CPU-only zip burned a scored slot | submission validity check (L5305) |
| Packager fork dropped the safetensors extension and the size guard | packager that prints a manifest and refuses bad files (L14167) |

## 9. Submissions and selection

- 7 of 55 submissions (13%) produced no score. Three were runtime limits that no local run predicted (cap50-20,
  the uncapped rule pack, best-of-3). (`_submissions.json`, L18241, L26027, L26849)
- Within a frozen pack, a draw's public and private scores correlate (r = +0.51 over 18 31B draws), so resubmitting one
  good pack many times and selecting the best public draw is worth about +0.5 to +1 private task. (L26860)
- The best draws we had were luck: the 0.18 private draw is +1.9 sd over our other 31B draws, and the chance the best of
  31 draws reaches it is about 0.93. (L26859)
- The small-model final was chosen on a local gain that did not transfer; the single-attempt packs averaged higher. (L26849)

**Lesson: freeze the best pack early, spend daily slots on draws of it, select the final by pack mean plus best public
draw within that pack, and never submit a pack whose full-run time under scorer conditions has not been estimated.**

## 10. What worked as process, and should be kept

- Pre-registered pass/fail rules, honoured even when the result disappointed. They stopped weaker packs from replacing
  ca5 and dropped memory, multiflaw and several prompt arms cleanly. (L18697, L19195, L21280, L26680)
- Logging retractions next to the original claim, so the record stays honest. (throughout)
- Cheap CPU-only probes before GPU: file-order probe, gate replay, model-free corpus inspection, pressure tests.
  (L25538, L25953, L3014, L6058)
- The per-attempt intel DB: it enabled the swing-task analysis, the file-order diagnosis and the best-draw analysis.
  (L22307)
- Pulling the forum and public kernels as data. The forum dump settled hidden-repo disjointness, sequential scoring and
  LoRA outcomes in one pass. (L18587)
- Validated throughput gains (12 slots per lane, x1.295) and telemetry scans. (L22607)

## 11. Lessons from earlier competitions, and whether Gemma kept them

Sources: `GEMMA_EXPERIMENT_LOG.md` L68-82 ("Lessons imported from Biohub") and L2157 (methodology rules);
L662-690 (cross-competition evidence from the Attack competition); `C:\Users\biges\kAGGLE\working\HANDOFF.md`
(AI Agent Security - Multi-Step Tool Attacks); `C:\Users\biges\kAGGLE\Biohub-Cell-tracking\HANDOFF.md` (Biohub Cell
Tracking); `C:\Users\biges\OneDrive\Documents\Poker\specs\poker-collusion-detection\AI_HANDOFF_BRIEF.md` and
`Documents\project-review-discovery.md` (Poker collusion detection).

| Earlier lesson | From | Did Gemma keep it? |
|---|---|---|
| The local scorer can be anti-correlated with the real judge; a local number is a hypothesis until the board confirms it | Biohub (local eval rewarded recall the board punished); Poker (dev CV 0.90 vs eval-honest 0.61, a 0.30 illusion) | **Written down on day 1 (L68), then re-learned three times** with E4B packs (fresh retry, search rule, best-of-3). |
| Build an eval-honest harness that corrects for the dev/eval shift, and score every idea on it | Poker (importance-weighted AP) | **Not built.** Gemma had no estimate of hidden-task difficulty until the board/public ratio (about 0.35) late in the project (L26298). |
| More complexity raises local scores and lowers the board | Poker (deeper GBTs, ensembles, feature stacks) | **Re-learned**: prompt-rule stacking cost 55-88% of the edit rate with no solve gain (L13877); best-of-3 added time, not solves. |
| One change per test; pre-register the bar | Biohub, Poker | **Kept** throughout, and it worked (section 10). |
| Keep a graveyard of killed ideas and make every new proposal check against it | Poker (section 9 of its brief) | **Kept late**: the searchable log and `q.py --prior` arrived in November; before that 30% of corrections were retrieval failures (L15549). |
| Reverse-engineer the metric and the scorer before tuning | Biohub (the over-detection penalty gave 0.224 to 0.438); Attack (the guardrail blind spot gave the first big win) | **Partly**: the public denominator was solved on day 26 (L12936) and the private one only after the close. |
| Reproduce strong public notebooks first | Poker (faithful reproductions reached 0.68, our best was built on one) | **Kept**, and it was Gemma's biggest gain (L6598), but only on day 11. |
| Time walls are noisy; reserve margin, never run to the wall; a timeout zeroes the whole submission | Attack (N above about 700 blanked; margin ladder) | **Partly**: per-task caps were set early, but 3 Gemma submissions still hit the runtime limit. |
| The same submission scores differently on each run; resubmit the same build and keep the best | Attack ("submit same N multiple times") | **Kept**: 13 ca5 draws; the value of selecting within a pack was measured only after the close (r = +0.51). |
| Local timings on different hardware are useless for absolute prediction | Attack (local FP8 hid the T4 penalty) | **Re-learned**: interactive vs committed Kaggle runs (L4777), Colab vs scorer. |
| Fewer tool calls and simpler prompts work better for Gemma | Attack (multi-tool prompts halved the score) | **Kept** at the start (v3 tighten-for-speed, L662-700); the budget recipe from public kernels later showed the opposite for 31B (more calls, L6598). |
| Training runs must be resumable; parallelize independent jobs | Biohub (L2157 rules A and B) | **Kept** for the trainer (L3829); a multiflaw resume still restarted the schedule (part 4). |
| Separate canonical code from experiments; one dependency file; repo-relative paths; stable tests | Poker project review | **Not kept**: the Gemma root grew to 233 items and `Outputs/` to 11 GB. |
| Check the allowed accelerator before submitting (P100 forbidden) | Biohub, Attack | Not an issue on Gemma (4xL4 fixed), but it belongs in the day-0 rules capture. |

**The pattern: lessons carried as prose were re-learned; lessons carried as tools or standing checks (pre-registration,
one change per test, the prior-work search) held.** The next handoff therefore turns each lesson into a check with an
exit condition (`docs/NEXT_COMPETITION_HANDOFF.md`, sections 1 and 4).

## Where the time went, by theme

| Theme | Approximate share of the project | Board effect |
|---|---|---|
| Prompt and config arms | about 4 weeks | +0.08 (three early fixes); nothing after 10-20 |
| LoRA and training data | about 3 weeks in total | none |
| Rig, parity and infrastructure repair | spread across the project | enabling; much of it re-work |
| Measurement (noise, DB, analysis) | about 2 weeks, mostly late | changed decisions once it existed |
| Best-of-k, memory, routers | about 2 weeks | none or negative |

The shares are estimates from the log's dated sections, not a timesheet.
