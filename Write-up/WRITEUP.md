# Measure Before You Tune: Building and Auditing a Gemma 4 Coding Agent

*Gemma 4 Developer Agent competition (Kaggle), 2026-10-01 to 2026-12-02. Version 3, 2026-12-03, with final
private scores (v1 of 2026-11-23 kept as `WRITEUP_v1_20261123.md`). Sources: `GEMMA_EXPERIMENT_LOG.md` (the dated
record of every experiment) and the project intel database (`kb/attemptdb/`).*

## Summary

We built coding agents on Gemma 4 for a benchmark where an agent reads a Python repository and an issue, edits the
code, and is scored by hidden tests on private repositories. Our selected 31B agent ("ca5") scored **0.20 public
(rank 416 of 7,238) and 0.13 private**. Our best private result was an earlier 31B draw we did not select,
Sibling-Conform A3 hard version 2, at **0.18 on both boards**; on private, 0.18 shares ranks 44-305, inside the top
5%. Our best small-model (E4B) draw scored **0.08 private** (v1.1 LoRA pack, 0.06 public). The E4B pack we used most
(repair-decisions v1) averaged **3.4 of 58 public tasks over seven draws**. Section 16 covers the private board.

In the last week we built the E4B agent with the largest measured gain over our own baseline: three fixers work on private
copies of the repository in parallel, each checks its edit against the existing tests, and a selector submits the
fix most of them agree on. On our 39-task practice set it solved **+2.1 tasks per round (+17%)** against the
unchanged pack, paired over 351 task-rounds (z = +2.45), and three of its rounds solved 17 of 39, above the best of
208 earlier E4B rounds (16). In a scorer-like sandbox on all 129 public tasks it solved 28 against the baseline's 19
(z = +2.50). On the board it did not deliver: four scored draws averaged 0.048 public and 0.025 private, below the
single-attempt pack (0.054 and 0.037), and a fifth draw hit the 12-hour limit. Section 15 covers both sides.

The rest of what we can show is that we know *why* the agents succeed and fail, at the level of individual attempts,
and that we can tell a real improvement from noise:

1. **The leaderboard is a 58-task sample with truncated scores**, so byte-identical submissions of our best agent
   scored between 0.13 and 0.20. We worked out the denominator from the gaps in 3,712 team scores, and we sized
   every later experiment against that noise.
2. **We built a database of every agent attempt the project ran**: 28,088 unique attempts, 21,068 full traces,
   step- and tool-call-level detail, joined to GPU server logs, registrations and the experiment log. Every claim in
   this document can be re-derived from it.
3. **Both models fail the same way.** When our agents fail, they usually found the right file and wrote the wrong
   fix. The 31B reaches a file the reference fix touches in 74% of attempts but solves 37%. For E4B, "right file,
   wrong fix" is 55% of failures on the tasks it sometimes solves, and on several hard tasks it writes the *same*
   wrong fix every time.
4. **No single-attempt change moved fix correctness.** Across 32 measured E4B arms, and five LoRA adapters tested
   since, no prompt, skill, budget or adapter changed whether a fix is correct; arms changed how much work the agent
   did. Re-running the four public 0.22 notebooks on our rig showed none of them beats ca5, and a trained public 31B
   adapter swapped one failure type for another without adding solves.
5. **What worked was more attempts, checked by tests.** E4B solves most of its tasks only some of the time. Three
   independent attempts per task, with test-checked selection, turned more of those into solves without making any
   single attempt better. The scorer runs one task at a time on four GPUs, so the extra attempts cost little time
   locally. On the hidden tasks it did not help, and one draw ran out of time.

The rest of this document tells how we got there, including what did not work.

## 1. The task and its constraints

- **Agent format.** Declarative ADK YAML (agent, prompt, tools, sampling, per-task budget), optionally with LoRA
  adapters. No custom code runs in the scorer.
- **Scoring.** The scorer runs the agent sequentially over hidden tasks from private repositories on 4x L4 GPUs, with
  a 12-hour global limit. The public board scores 58 tasks, and the private board another 58 (we had assumed about 71; every one of the
15 distinct private scores on the final board is k/58, truncated).
- **Practice data.** 129 public tasks from 4 repositories (mostly `fastapi` and `rich`), with gold patches.
- **Budget.** One scored submission per day; weekly Kaggle GPU quota; Colab compute units bought separately.

Two facts shaped everything: the scored set is hidden and from different repositories, and each scored draw is
noisy. Practice-set results are hypotheses, and single leaderboard draws are weak evidence.

## 2. Phase 1: a fast start from written rules (10-01 to 10-03)

We did not start from zero. Each earlier competition left a lesson and some tooling, and we brought both:

- **The first idea is rarely the final one.** Across competitions we reused tools and adapters from earlier attempts
  instead of starting over, and expected to iterate past the first design.
- **Agent Attack** taught us not to rely on the public leaderboard, which is why we built a local testing framework
  before trusting any score.
- **Poker** extended that: we reverse-engineered the scorer and built our own tests and validators around it.
- **Biohub** is where we learned to train LoRAs and run work on Colab, and started building skills beyond our standard
  processes.
- **Across all of them:** trust your own measurements, and be persistent. Most of the useful results in this project
  came after a run of nulls.

From those we kept a working rule set: pre-register the success bar before each test, change one thing at a time,
treat any local score as a hypothesis, and log retractions next to the original claims.

The first agent resolved 0 of 6 tasks; the cause was four harness and loop bugs, not the method. A local
reproduction of the failure ("the agent explores until it runs out of budget") led to contract-anchored prompts and
**0.12 within three days**.

## 3. Phase 2: the 31B plateau and the first LoRA (10-03 to 10-12)

For ten days nothing beat 0.12 (board 0.08, 0.08, 0.10, 0.05). Every 31B iteration cost a Kaggle run, local proxies
were slow or a different model, and we attacked the diagnosis of the day ("the wall is commitment") with prompt rules
and a LoRA. The edit-discipline adapter made the agent worse and produced **our worst score, 0.05**. Our own
forensics later showed it trained the wrong target. The log's 31B adapter ledger closed eight such levers as negative,
with causes: adapters too strong for the data (rank 32 across 410 modules on ~46 examples), and fabricated training
trajectories that handed the model the target file.

## 4. Phase 3: small models make iteration cheap (10-12 onward)

When smaller Gemma 4 variants became legal, iteration speed changed: E4B ran at ~64 tok/s locally, and a Kaggle node
finished 129 tasks in ~75 minutes. A one-variable size ladder (31B 4/6, 12B 3/6, E4B 3/6, E2B 0/6) showed small models
were good enough to iterate on, not to replace the 31B. Board gains in this phase came from configuration:

| Version | Change | Board |
|---|---|---|
| v6w | budget recipe: 28 calls, 8 min, 80 turns | 0.15 |
| A3 | tool-call delimiter fix | 0.18 |
| **ca5** | anchor-grep rule before every edit, no sub-agents | **0.20** |

## 5. Measuring correctly

**The board denominator.** Only 14 distinct public scores existed across 3,712 teams. The unique fit is 58 tasks with
truncation (`floor(k/58*100)/100`), so one task is 0.017 and the 0.20 cluster is 12 tasks.

**The noise floor.** Byte-identical ca5 submissions scored 0.20, 0.18, 0.17, 0.17, 0.17 and 0.13: a spread of about 4
tasks on the same code. Today 615 teams share our 0.20 and 129 sit at 0.22; one task moves a team hundreds of places.

**Power.** On our 39-task practice cohort the per-round standard deviation is 1.47 tasks. Detecting +1.0 task per
round at t >= 2 needs about 9 rounds per arm; +0.5 needs 35. Our early 5-round A/Bs could only detect about +1.5,
so many early "nulls" said nothing about small real gains, and some early "wins" were noise.

**Scorer parity.** The scorer runs tasks one at a time; our rigs ran several at once, which slows each one (30 -> 23
tok/s per sequence at 4 in flight) and inflates timeouts. We later reproduced the scorer-like rig exactly: ca5 solved
32 of 85 live tasks on a Kaggle 4x L4 run and 32 of 85 on a single Colab G4 GPU a month later.

**What did not cause the variance.** Grading is deterministic: identical patches received identical grades in every
run but one. We also tested the suspicion that results degrade over long runs (server caching or state): solve rates
were flat by round number, by time since the inference server started (0 to 180+ minutes) and by prefix-cache hit
rate (which warms from 64% to 86% and then holds). The variance is the agent's sampling, not the infrastructure.

## 6. A practice win that did not transfer

E4B with a fresh-retry loop (fixer, verifier, deterministic gate) scored **11.5 vs 9.8 tasks per 39-task round
(t = 3.2)** on practice tasks. On the board it scored 0.01 and 0.06. The hidden repositories differ from the
practice ones (confirmed by the host), and small-model gains concentrated in a few practice tasks transferred worst
(board-to-practice ratio 0.2-0.33 for small models vs ~0.65 for the 31B). Lesson: practice A/Bs are necessary, not
sufficient, and gains tied to specific tasks are suspect.

## 7. The clock: the 31B's mechanical losses

About a quarter of 31B runs end mechanically, not on difficulty: 16% hit the 8-minute session limit and 8% overflow
the 32K context. We decomposed the timeouts: 3 of 19 were a single hung command, 16 of 19 were model time in long
deliberation turns (~10k characters before a command). A 6-task, 6-round A/B found a 10-minute cap recovered
time-bound tasks (19/36 vs 9/36, p = 0.03), and a regression check kept 18/18 always-solved tasks. On the board the
combined pack scored 0.15, 0.17 and 0.13, inside ca5's own spread, so we kept ca5.

## 8. An intelligence database for agent runs

By week seven the project held thousands of runs across Kaggle, Colab and local rigs, in a dozen formats. We built
`kb/attemptdb`:

- **Content.** 28,088 unique agent attempts (62,373 rows before deduplication; 17,601 at the 11-23 draft), 21,068
  traces decomposed into steps and tool calls (tool, arguments, file, command kind, latency, error, edit diff, whether the call touched a gold
  file), per-attempt behaviour features, inference-server metrics and errors joined to each attempt's GPU lane,
  agent bundles with diffs against the baseline, 34,000 crawled documents and all 2,600 experiment-log sections with
  full-text search.
- **Validation.** Checks re-derive previously recorded results (paired totals, per-round counts, bundle hashes,
  overflow errors matched to the right GPU lane in 306 of 306 cases) and run after every rebuild; the database now
  appends new runs instead of rebuilding. After the final append one check flags a single trace (rich_3063 in a
  v1.1 run) whose recorded prompt of 32,486 tokens is above the context limit minus the output reserve; unexplained.
- **Use as a guard.** `q.py --prior "<idea>"` searches the log and documents before any idea is called new. It caught
  us twice in one afternoon proposing levers the project had already tested.

## 9. What the database showed

**Rounds are coin flips over the same small set of tasks.** Across 49 experiment arms the round-to-round spread
matches independent per-task coin flips, and it is the same ~15 "swing" tasks that decide every round.

**Where the first edit lands decides the attempt.** Comparing winners and losers *on the same task* (103 strata,
1,106 attempts): winners' first edit is on a gold file in 52 strata and losers' in 0 (p = 4e-16). The number of files
edited and the calls before the first edit do not differ. An earlier lead, "incomplete multi-site fixes", turned out
to be a between-task difficulty effect and was retracted.

**Failure-first, not success-first.** We had spent most of our effort studying what made solves happen. Re-centring on
failures was more productive:

| Swing tasks (17, E4B) | Share of failures |
|---|---|
| Right file, wrong fix | 55% |
| Wrong file (one "attractor" file per task) | 19% |
| Context overflow | 19% |
| No edit | 5% |

On 16 hard tasks E4B almost never solves, several fail the same way every time: on `rich_3718`, 62% of failures add
the same symptom patch, while the reference fix and the 31B reuse an existing variable at the point the issue names.
The audit also found a mislabelled task (`fastapi_14851`): 15 of 16 winners never touched the "gold" file, so its
"wrong file" failures were a label error and it was excluded.

**Our arms changed effort, not decisions.** A task-adjusted scan of 32 E4B arms found no arm that moved first-edit
location, right-file conversion or recurring wrong fixes. Arms moved calls, overflow and empty attempts. Differences
between experiment days were as large as any arm effect (the same unchanged control ranged from -1.8 to +4.8 points),
so we compare arms only against their own control.

**Small shifts, stacked.** Instead of discarding arms that missed a single-run threshold, we built a register of each
arm against its own control on six mechanism measures. One pattern pointed the right way in two independent
experiments (read discipline: fewer empty attempts, less overflow); one flipped from 5/6 good to 0/6 good on
replication. The register now decides which patterns go into the training data for our next adapter.

## 10. Auditing the public field

The board's top cluster (0.22-0.24) includes public notebooks, so we checked whether we were missing something. We
re-ran our ca5 and four public 0.22-lineage notebooks byte-for-byte on one server, paired on the 85 live tasks:

| Agent | Solved /85 | 8-min timeouts | Overflow |
|---|---|---|---|
| **ca5 (ours)** | **32** | 15 | 6 |
| denpugovkin (scored 0.22) | 30 | 4 | 17 |
| flexonafft v2 | 29 | 11 | 19 |
| bliverrigpdoge (40 calls) | 31 | 12 | 25 |
| ayush04barai prompt | 32 | 5 | 14 |
| ayush04barai prompt + trained adapter | 34 | 10 | 9 |

None beats ca5 beyond noise. Two settings line up with the two failure types: a longer per-command timeout with more
8-minute timeouts, a larger output-token cap with more overflow. ca5's 5,000-token cap gives the least overflow;
the public configs fixed timeouts and paid for it in overflow. The 0.22s are top draws from families whose own
reported ranges run 0.12-0.22, like our 0.13-0.20.

A dedicated two-round test of ca5 with the public trained adapter (61 vs 63 of 170, bar +4) failed. Its traces show
why: the same reasoning (about 7,000 tokens per attempt), 8% slower generation from serving the adapter, more edits
and fewer empty patches, and the same number of right-file-wrong-fix failures (67 vs 65). The adapter pushes editing;
it does not improve the fix.

## 11. Throughput and infrastructure

Running hundreds of experiments under daily submission limits needed reliable machinery:

- **Kaggle experiment runner** with pre-registration receipts, frozen inputs checked by hash, read-only resume that
  never re-launches, and automatic results tables. Output collection now downloads in parallel (~4x faster).
- **GPU sizing, validated before adoption.** 12 concurrent attempts per L4 lane instead of 8: 1.295x attempts per
  lane-hour with solve rates within the pre-registered -2.0 point line.
- **Colab pipeline** for the 31B on one 96 GB G4: model, environment (19 GB) and snapshots staged from Drive with size
  and header verification, prep in ~12 minutes, a CPU dry-run mode that checks every input before a GPU is
  allocated, and a live status file on Drive.
- **Repeat measurements** as a baseline: 1,700 attempts (17 swing tasks x 100) of the current E4B submission give
  per-task solve rates to within about +-10 points, the reference for evaluating the next adapter.

## 12. The last adapter push, and what it taught (11-23 to 11-29)

The 11-23 draft ended with a plan: a multi-pattern repair LoRA trained on an independent public corpus, judged on
mechanism measures first. We ran it, and four things came out of it.

**No adapter moved solves.** Each checkpoint was tested against the same 850-attempt baseline (17 swing tasks x 50):

| Adapter | Gain vs baseline | Without fastapi_14492 |
|---|---|---|
| multi-flaw epoch 2 | +2.0 pts (t 1.16) | -0.7 pts |
| multi-flaw epoch 4 | +3.8 pts (t 2.22, bar +4.0) | +0.7 pts |
| multi-flaw epoch 7 (stopped at 232) | -2.5 pts | about -3.0 pts |

A 20-round A/B of the submitted repair-decisions adapter on the v1.1 pack (1,560 attempts) gave 12.00 vs 11.90 per
round (t 0.17). Reading its weights explained why: it was the engineering pilot, 3 optimizer updates at rank 8, and
its largest weight change is far below the int4 base model's quantization error. It still shifted the first edit
onto a gold file by +3.5 points (permutation p = 0.011), but that did not turn into solves.

**The one "adapter effect" was the filesystem.** All of the apparent gain sat on one task, fastapi_14492. Its gold
file is found by `grep -r` only when the directory listing happens to put it early; on the scorer-like `/tmp`
workspace the listing hides it. A CPU probe of 797 mined commands over 129 tasks confirmed it: the runs where the
adapter "worked" were runs with a favourable file order (94-97% of greps showed the gold file, against 0% in the
baseline). We retracted the effect the same day; the user's challenge ("you're making claims without looking at the
traces") was right.

**A search rule did help, and then timed out on the board.** Because of the file-order finding we tested one prompt
rule: list matching file names with `grep -rl ... | sort` before grepping inside them, since output is cut at 5,000
characters. It passed all four pre-registered criteria (+1.6 tasks per round over 39, t 1.86; +1.3 on the 13
order-sensitive tasks, t 3.28; no easy task lost; 5% faster). The submitted pack hit the scorer's 12-hour limit and
was not scored, although our runs showed no slowdown; most likely the pack was already close to the limit and
this draw went over (not proven). We
added a 15-minute per-task cap (cost: 1.8% of solves) and the capped packs completed (0.06, 0.01).

**Serving can silently drop the adapter.** An in-run monitor showed vLLM serving 25-30% of LoRA requests without the
adapter on CUDA-graph lanes (exact base-model logprobs); eager mode fixed it. The fully applied lane solved at the
same rate (0.316 vs 0.312), so the null was not dilution, but every earlier LoRA A/B on default lanes may have been
partly diluted.

Two other checks from this week framed what came next. "Lucky" rounds of 15-16 are chance: across 100 rounds the
spread is slightly below what independent per-task coin flips predict, and a high round is the same ~20 swing tasks
landing together. And E4B's results are bimodal: on 72 live tasks it never solves 29, rarely solves 16, solves 21
some of the time and 6 always, with an expected 11.8 per pass. With three perfectly chosen attempts the same rates
give 18.4. That gap, not any single-attempt lever, is where the remaining E4B solves were.

## 13. Lessons

**What we would do again.** Written rules; pre-registered bars; one change per test; trace-level mechanism analysis
before declaring a result; logging retractions; validating infrastructure on GPU before adopting it.

**What we would do differently.**
- Measure the board's noise in week one, not week four.
- Build the attempt database early and study failures first.
- Size every A/B for the effect it can detect, and test mechanisms before solve rates.
- Check the project's own record before calling an idea new.
- Reproduce scorer conditions (one task at a time) before trusting timing results.
- Compute the pass@k ceiling in week one. It showed where E4B's missing solves were (more attempts, not better
  attempts) and would have pointed us at best-of-k a month earlier.
- Do not rely on prompt rules to change E4B behaviour. Rules aimed at re-reading moved it 8% in late November, as
  they did in October; structural changes (what the tools allow, what the scripts check) moved it.
- Treat a GPU lane as a failure point: watch for attempts with zero tool calls and restart the server.

## 14. Limitations

Practice tasks come from four repositories and the scored tasks are private, so transfer is the open risk. Most
within-task analyses rest on 15-17 swing tasks. Board numbers are single noisy draws. The best-of-3 result in section
15 was measured on the same 39 practice tasks used throughout the project, and some of its fixes came from reading
traces on those tasks. Several log entries were later corrected; the corrections are kept next to the originals.

## 15. Best-of-3 for E4B: our largest local gain, which the board did not confirm (11-28 to 12-03)

**Why we tried it.** Section 12 left two facts. E4B solves many tasks only some of the time, and three perfectly
chosen attempts would raise its expected solves from 11.8 to 18.4 on the live tasks. An offline resample of 3,900
recorded attempts predicted +1.7 tasks per 39-task round for three attempts with a simple selector: take the
test-accepted diff that most attempts agree on. A sequential vote had been tried in October (+0.5 per round at +57%
time), which the 12-hour limit does not allow. The new point was the scorer itself: it runs one task at a time on
four L4 GPUs, so the GPUs are mostly idle and three attempts can run *in parallel* for roughly the wall time of the
slowest one.

**The design.** A sequential agent runs three fixer branches in parallel, then a selector:
- Each fixer keeps the native read and search tools on the untouched repository, but its edit tool is replaced by a
  skill script that writes into a private git worktree (`_c1` to `_c3`), so branches cannot overwrite each other.
- After every edit the script runs the existing tests on that copy. A rejected edit is undone, as the baseline's
  retry loop does; an accepted one is kept.
- When two branches have produced the same accepted fix, the third is told to stop.
- The selector applies the largest group of identical accepted diffs, preferring ones where tests actually ran.

**Getting E4B to use it took seven smoke tests.** The obstacles were all about the model's tool habits, not the idea:

| Smoke | What failed | Fix |
|---|---|---|
| 1-2 | E4B never adds a `_c1/` prefix to file paths, even after "file not found" errors | stop asking; route edits through a script |
| 3 | with only skill scripts, 292 calls to tools that no longer existed | keep native read tools, replace only editing |
| 4 | a setup agent told the fixers the task was already done | remove the setup agent; the first edit creates the copies |
| 5-6 | edit arguments arrived JSON-escaped twice, so `\n` was written literally | decode, and refuse edits that break parsing |
| 7 | an "ACCEPTED" message made fixers stop after one of two needed edits; rejects left broken edits in place | reword; undo on reject |

At one task at a time, the working version took 1.03-1.13x the baseline's time (two 8-task smokes, small samples).

**The result.** We pre-registered the bar (+1.0 task per round) and ran the arm against the unchanged v1.1 pack on
Kaggle 4x L4 (one server per GPU) and on Colab. One Kaggle server stopped responding after 83 minutes and its 41
zero-call timeouts are excluded; we added a guard that restarts a dead lane.

| | Rounds | Baseline | Best-of-3 | Paired, baseline only / best-of-3 only | z |
|---|---|---|---|---|---|
| Kaggle (valid lanes) | 6 | 70 | 91 | 15 / 36 | +2.94 |
| Colab | 3 | 38 | 38 | 11 / 11 | 0.00 |
| **Pooled** | **9** | **108** | **129** | **26 / 47** | **+2.45** |

By round the Kaggle runs were +2, +2, +6, +1, +5 and +5; Colab +2, -2 and 0. The arm never hit the 15-minute cap,
and its mean task time was shorter than the baseline's (286 s vs 302 s). Across all 17 valid passes of the
best-of-3 family the mean is 14.1 of 39 (sd 1.8), against about 12.2 for the baseline family, and three passes
reached 17. In 208 earlier E4B passes on these tasks the best was 16.

**Where the gain comes from** matches the reason for building it. Grouping tasks by the baseline's historical solve
rate (H3P run, four rounds per arm):

| Tasks (baseline solve rate) | Task-runs | Best-of-3 solved | Baseline would expect |
|---|---|---|---|
| rare (< 0.15) | 80 | 7-8 | 2.8 |
| coin-flip (0.15-0.6) | 40 | 16-21 | 14.8 |
| usual (>= 0.6) | 36 | 29 | 31.5 |

Most of the gain is on tasks one attempt almost never solves; three tries find a fix the single attempt misses. It
loses a little on easy tasks. The selector's confidence is informative: when all accepted branches agree the pick
solves 86-91% of the time, against 18-36% when it has to break a tie.

**What did not help.** 10-16% of attempts crashed (about 20% on the hardest tasks): one branch overflowed the 32K
context, and ADK's parallel agent then cancelled all three branches before the selector ran, leaving an empty patch.
Three fixes were tested against the arm, each pre-registered:
- **Fresh context per retry** (each branch a loop, as in the baseline): its first tasks took about twice as long
  (735 and 769 s against 332 and 358 s on the same task). Stopped after six tasks.
- **Write each accepted fix to the workspace immediately (H3P):** empty-patch crashes fell from 11 to 6 per 156
  tasks and solves were 57 vs 53, inside the noise. No crashed attempt solved (0 of 47), with or without a kept
  patch. Adopted, since it met its pre-registered rule and costs nothing.
- **Prompt rules against re-reading files and missing arguments (H3P2):** re-reads fell 8% and argument errors 22%,
  against a pre-registered 25%, and the crash rate did not fall. Solves leaned up (51 vs 44 of 176 on hard tasks,
  z +0.98). Not adopted.

**A scorer-like test environment.** The competition's local environment could grade only 74 of the 129 public
tasks: test-dependency wheels were missing or misconfigured, and `install_test_dependencies` returns early for the
subprocess sandbox, so tasks whose tests need extra packages always fail. This affected everyone using the provided
setup, and the community did not work it out until late in the competition. We knew early that only 74 tasks were
gradable and chose to work on those rather than rebuild the environments, judging that a working set of 74 would
rank our arms the same way. When a public notebook by zbigniewkirchner rebuilt the scorer's per-repository Python
environments (127 tasks pass with their gold patch), we ported it and ran one attempt per arm on all 129 tasks
(pre-registered):

| | Baseline (v1.1) | Best-of-3 (H3P) |
|---|---|---|
| Solved, of 129 | 19 (14.7%) | 28 (21.7%) |
| Solved by one arm only | 2 | 11 (sign test z +2.50) |
| Mean task time / tasks at the 15-min cap | 366 s / 5 | 328 s / 0 |

![E4B best-of-3 results](14_best_of_3.png)

The gain holds on the full public set (x1.47), and the decision to stay on 74 tasks held up: the ratio between the
arms was the same on the tasks we could always grade (16 vs 11) as on the ones we could not (12 vs 8). The extra
tasks added solves to both arms without changing which one wins.

**Repeat runs on the solvable tasks.** We then ran H3P alone on the 49 tasks that pass with the gold patch in this
environment and that E4B had solved at least once, at six tasks per GPU. Fourteen complete rounds averaged
**23.2 of 49** (sd 1.48, range 20-26), with no task at the time cap and a 10.6% crash rate, no worse than at four tasks
per GPU. On the 35 of these tasks with old-environment single-attempt rates, H3P solved 1.18x as often overall and
1.3x as often on rare tasks. The 2.7x rare-task gain measured on the 39-task cohort did not replicate in this
environment and task selection.

**On the board, it did not deliver.** Five best-of-3 submissions produced four scores and one timeout:

| | Scored draws | Public mean | Private mean | Timeouts |
|---|---|---|---|---|
| E4B best-of-3 (H3, H3P; two scored after the deadline) | 4 | 0.048 | 0.025 | 1 of 5 |
| E4B repair decisions v1 (single attempt) | 7 | 0.054 | 0.037 | 0 |

Best-of-3 scored a little below the single-attempt pack on both boards, and one H3P draw hit the 12-hour limit,
although no local run ever reached even the 15-minute task cap. The local gain was measured on public repositories
where E4B solves many tasks some of the time; on the hidden tasks E4B solves almost nothing, so three attempts at a
task it cannot solve add time and no solves. The rest of this paragraph is the prediction we made before these
draws, kept for the record.

The best-of-3 arm (submitted 11-30) scored **0.06 (4 tasks)** and the H3P version (12-01) scored
**0.05 (3 tasks)**; the repair-decisions pack averaged 3.4 tasks over seven draws, with a range of 2 to 5. A model of
the board fitted to our 13 single-attempt draws first predicted +0.8 to +0.9 board tasks for best-of-3, but it used
the 2.7x rare-task gain; with the 1.3x seen in the repeat runs the expected gain is nearer +0.3 to +0.5 of a task. That
is far below the 2-4-task spread of single draws, so a few board scores cannot confirm or refute it. We kept the
first best-of-3 arm as our small-model final, on its measured gain and because H3P did not score higher.

**What was real, and what was not.** Locally, it is the largest paired gain we measured for E4B (+2.1 tasks per
round; the fresh-retry pack's +1.7 in section 6 is next). It was pre-registered, run on two platforms, and matches the
size and the mechanism the offline resample predicted (+1.7 predicted, concentrated on rare tasks). It works the same
way as the fresh-retry gain, more attempts checked by tests, but with independent parallel attempts instead of
sequential retries, which is why it costs little time. It adds solves without making any single attempt better,
consistent with everything sections 9 and 12 found about E4B. It also held on all 129 public tasks in a scorer-like
environment (28 vs 19), outside the 39 tasks it was developed on.

What it does not show: the fresh-retry pack also passed locally (t = 3.2) and then scored 0.01 and 0.06 on the
board, and that is the main reason for caution. Best-of-3 was developed on the same 39 tasks it was measured on; one
of the two platforms (Colab, three rounds) showed no gain; small-model gains have transferred to the hidden
repositories at a ratio of 0.2-0.33. The board then went against it: four draws below the single-attempt pack and
one timeout. It is a real result on public repositories and a failed one on the hidden tasks. The lesson matches
section 6: a gain built on tasks a model solves some of the time needs hidden tasks of that kind, and E4B's hidden
tasks are mostly ones it never solves.

**Would it carry to the 31B?** Probably not much. With three perfect attempts the 31B's expected solves on the live
tasks rise only from 26.7 to 32.0 (+20%, against +56% for E4B), and the 31B is already close to the 12-hour limit,
which three parallel branches would push further. We did not test it.

## 16. The private board (12-03)

**Our best draws, in tasks** (private is also 58 tasks; `Outputs/_best_draws.py`):

| Pack | Draws | Public mean (of 58) | Private mean (of 58) | Best draw, public / private |
|---|---|---|---|---|
| 31B ca5, identical bytes | 6 | 10.2 | 8.0 | 12 / 8 (the selected final) |
| 31B ca5 + 10-min cap + 60 s commands | 7 | 9.7 | 7.9 | 11 / 9 |
| 31B Sibling-Conform A3 hard | 5 | 9.8 | 7.6 | **11 / 11** (version 2, not selected) |
| E4B v1.1 LoRA | 1 | 4 | **5** | 4 / 5 (not selected) |
| E4B repair decisions v1 | 7 | 3.4 | 2.4 | 5 / 2 |
| E4B best-of-3 | 4 | 3.0 | 1.8 | 4 / 2 (H3, the selected final) |
| E4B v1.1 no-LoRA | 1 | 1 | 1 | 1 / 1 |

Both best draws are consistent with luck. The A3 hard draw's 11 private tasks is +1.9 sd above our other 30 31B
draws (mean 7.0), and with 31 draws the chance that at least one reaches 11 by luck is about 0.9. The E4B LoRA draw's
5 is +2.8 sd above the other 16 E4B draws (mean 2.3), but the chance that the best of 17 reaches 5 is about 0.8. Its
gap to the identical no-LoRA pack (9 vs 2 of 116 tasks, one-sided p = 0.03) is the one pair that hints at more, but a
20-round local A/B of the same two packs found no effect (240 vs 238 solves of 780), so we read it as noise too.

Within a pack, a draw's public and private scores moved together (r = +0.51 over the 18 draws of the three 31B packs,
after removing pack means), so some luck is shared across the whole 12-hour run and a high public draw predicts about
half a task more on private. Picking the best public draw was a reasonable rule; it did not pay this time (12 public,
8 private, exactly the pack mean).

**Our finals.** The 31B ca5 draw that scored 0.20 on public scored **0.13 on private** (rank 3,497 of 7,238; teams
on 0.13 share ranks 3,000-4,460). The E4B best-of-3 final scored 0.06 public and 0.03 private. Public rank was 416.

**Private scores fall by about a fifth, consistently.** Means over repeated draws of the same pack:

| Pack | Draws | Private mean | Public mean | Private / public |
|---|---|---|---|---|
| 31B ca5, identical bytes | 6 | 0.133 | 0.170 | 0.78 |
| 31B ca5 + 10-min cap + 60 s command timeout | 7 | 0.130 | 0.161 | 0.81 |
| 31B Sibling-Conform A3 hard | 5 | 0.124 | 0.164 | 0.76 |
| E4B repair decisions v1 | 7 | 0.037 | 0.054 | 0.68 |
| E4B best-of-3 (H3, H3P) | 2 | 0.030 | 0.055 | 0.55 |

The 31B packs keep 76-81% of their public score and E4B keeps less, so the private tasks are harder than the public
ones. Within a pack, a draw's public score predicted its private score only weakly (see below): the identical-bytes ca5
pack ranged 0.10-0.17 on private, and its best public draw (0.20) landed at 0.13, its mean. Best-of-3 averaged 0.025 private over four draws, below repair decisions' 0.037 (section 15).
Our first submission (Sibling-Conform v1) was one of the few that rose: 0.10 public, 0.12 private.

![Every board submission, public and private](01_board_timeline.png)
![Private vs public, every draw](12_private_vs_public.png)

**Our best result was a draw we did not select.** Sibling-Conform A3 hard, version 2, scored **0.18 on both boards**,
the highest private score of our 50-odd submissions. On private, 0.18 shares ranks 44-305. Even the last of those is inside the top 5% (rank 362 of 7,238), the
silver-medal band under Kaggle's usual rules for 1,000+ teams, so selecting it would have meant silver. It was
submitted on 10-20, early, and Kaggle breaks ties in favour of the earlier submission, so it would probably have
ranked near the top of that band.
The same pack's other four draws scored 0.13, 0.13, 0.10 and 0.08 on private (mean 0.11), so version 2 was its
luckiest draw. Nothing visible beforehand separated it: version 3 had the same public 0.18 and fell to 0.13, and the
ca5 draw we selected looked better on public at 0.20. It does show that a 31B agent with no exploit can reach 0.18 on
the harder private tasks.

**The field.** The full leaderboards (7,238 teams, `Outputs/_leaderboard/`, analysis `Outputs/_lb_final.py`) show the
same pattern at scale. Teams on public 0.22 averaged 0.154 on private, teams on 0.20 0.148, and teams on 0.18 0.147:
above about 0.18, a public score carried almost no information about private. (These are each team's best selected
draw, so the field's means are higher than a single draw's would be.) The private board is compressed: one team
on 0.34, three on 0.22, 39 on 0.20, 262 on 0.18 and 979 on 0.17, so one task (0.017) moves a team hundreds of places.

![Private leaderboard distribution](13_private_leaderboard.png)

The first-place team (0.34 private, 0.25 public) wrote that it did not build a better agent. Before an 11-18 harness
fix its patches made pytest report tests as passed without running them; afterwards its patches installed hooks that
activate only inside the target tests, return objects whose equality always holds, and read expected values out of
the running test's frame. Whether that counts as resolving the issue is for the hosts to decide. The next three
private scores were 0.22, about 13 tasks of 58, against our pack mean of about 7.7.

## Appendix: key numbers

| Item | Value |
|---|---|
| Public board | 58 tasks, truncated; 6,610 teams; ours 0.20, rank 389 |
| ca5 identical-bytes board draws | 0.20, 0.18, 0.17, 0.17, 0.17, 0.13 |
| ca5 on the 85 live tasks (three runs) | 32, 32, 29 |
| E4B repair-decisions v1, seven board draws | 0.05, 0.06, 0.08, 0.05, 0.05, 0.03, 0.06 (mean 3.4 / 58) |
| E4B best-of-3 board draws (public / private) | H3 0.06 / 0.03; H3P 0.05 / 0.03, timeout, 0.03 / 0.01, 0.05 / 0.03 (last two after the deadline) |
| Private board, our finals | 31B ca5 0.13 (rank 3,497 of 7,238); E4B H3 0.03 |
| Best private draw (not selected) | Sibling-Conform A3 hard v2, 0.18 private / 0.18 public (ranks 44-305) |
| Private / public, 31B packs | x0.76-0.81 (18 draws); E4B x0.55-0.68 |
| Public tasks gradable, our old env vs scorer-like | 74 vs 127 of 129 |
| Scorer-like sandbox, 129 tasks, 1 attempt per arm | baseline 19, best-of-3 28, z +2.50 |
| Best-of-3, 49 solvable tasks, 14 rounds | mean 23.2 (sd 1.48), crashes 10.6%, 0 at cap |
| Expected best-of-3 board gain (revised) | +0.3 to +0.5 tasks |
| Database | 28,287 unique attempts |
| E4B best-of-3 vs baseline, 39 tasks | 9 rounds, 129 vs 108, discordant 47 vs 26, z +2.45, +2.1 / round |
| Best single E4B round | 17 / 39 (three best-of-3 passes); 16 before, in 208 passes |
| E4B pass@1 vs pass@3 (perfect pick), 72 live tasks | 11.8 vs 18.4 |
| Best-of-3 time vs baseline, one task at a time | x1.03-1.13 (two 8-task smokes) |
| Practice-round noise | sd 1.47 tasks; ~9 rounds per arm to detect +1.0 |
| First-edit-on-gold, winners vs losers within task | 52 vs 0 strata, p = 4e-16 |
| 31B: reaches a gold file / solves | 74% / 37% |
| E4B swing failures: right file, wrong fix | 55% |
| Slots per L4 lane, 12 vs 8 | 1.295x throughput, solves within -2.0 points |
| Public 0.22 configs vs ca5 on our rig | none better; ca5 32 vs 29-32 |

Reproduction: `python kb/attemptdb/build.py; python kb/attemptdb/verify.py`, then the analysis scripts named in the
experiment log entries of 2026-11-21 to 2026-11-23 (`Outputs/_bt_*.py`, `_disc_*.py`, `_swing_dossier.py`,
`_arm_mechanisms.py`, `_direction_register.py`, `_degradation*.py`, `_lb022_interim.py`, `_ca5lora_summary.py`).
Best-of-3 (section 15): builders `colab_fasteval/_build_arms_hyb.py`, `_build_arm_h3l.py`, branch scripts in
`colab_fasteval/bok_src/` (offline tests `run_all_tests.sh`, `test_provcheck.sh`), Kaggle A/B builder
`kaggle_pkg/_build_hyb3_kaggle_ab.py`, analyses `Outputs/_passk_ceiling.py`, `_select3_sim.py`, `_kaggle_log_pairs.py`,
`_final_split.py`, `_best_e4b.py`, `_best_v11.py`, `_h3p_deep.py`, `_h3p_branch_stats.py`, `_h3p_levers.py`.
Scorer-like sandbox: generator `colab_fasteval/_make_scorerlike.py`, Kaggle builders `kaggle_pkg/_build_scorerlike129.py`
and `_build_h3p_solvable.py`, analyses `Outputs/_scorerlike129_read.py`, `_r20_read.py`, `_board_model.py`.
