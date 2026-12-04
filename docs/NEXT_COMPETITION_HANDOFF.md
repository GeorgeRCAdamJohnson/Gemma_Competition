# Handoff for the next competition

Start here when a new competition begins. It turns the Gemma post-mortem (`docs/LESSONS_LEARNED.md`) into an order of
work, the infrastructure to have before the first experiment, the rules to carry over, and an inventory of code we can
reuse. Gemma-specific facts are marked as such; everything else is meant to be general.

Status: first draft, 2026-12-03. Update it at the end of every competition.

## 1. The first week, in order

Each step has an exit check. Do not start tuning the agent until steps 1-6 pass.

| Day | Step | Exit check | Why (Gemma evidence) |
|---|---|---|---|
| 0 | **Create the experiment log first**, before any other work: `EXPERIMENT_LOG.md` at the repo root, from the template in section 3a. Every later step writes to it. | The file exists, is committed, and has its first entry (what the repo holds today). | The Gemma log is the only reason this post-mortem could be written; a project without one cannot tell what it already tried. |
| 0 | **Capture the rules**: overview, evaluation, competition-specific rules, timeline, prizes, submission limits, hardware, runtime limit. Save as files in `comp_official/`. | Rules folder has the competition-specific section, not only the foundational rules. | Small-model prize rules were captured late (10-28); one rules page was missing at the end. |
| 0 | **Snapshot the official harness and README** with hashes; diff against any copy you work from. | Hash recorded in the log. | A 10-day-old README misled a whole arm (L8595). |
| 1 | **Pull the forum and public notebooks as data** (`kaggle_pkg/_pull_discussions.py`, `_refdump.py`). Diff the top public configs against yours. | Config table of the top 5 public kernels in `Outputs/`. | Copying the public budget recipe was our biggest single gain (L6598); the forum answered weeks of local questions (L18587). |
| 1 | **Build the scorer-parity sandbox**: per-task environments, workspace path, caps, declared model id, sequential execution. Run the gold patch and the empty patch on every practice task. | Gold passes on every task the organisers say is solvable; empty patch passes on none. | 74 of 129 gradable in the provided env (L26734); gold/empty should have been the first two runs (L15337). |
| 2 | **Measure the noise**: two identical full passes locally, then 5-10 more; one byte-identical resubmission to the board. | sd per pass recorded; board draw spread known. | sd 1.5 tasks found in week 5 (L17702); same-bytes board draws ranged 0.13-0.20 (L18241). |
| 2 | **Work out every denominator** from the public leaderboard score histogram (`Outputs/_lb_final.py` pattern). | Public task count known; private stated as unknown until verified. | Public 58 found on day 26 (L12936); private assumed 71, was 58 (L26857). |
| 3 | **Make the record searchable**: intel DB over the log and run outputs, prior-work search, steering rules (section 4). | `build.py` and `q.py --prior` run against the log. | DB arrived on day 52 (L22307); 30% of corrections were retrieval failures (L15549). |
| 3 | **Submit the baseline** (organiser example or best public config) and **time a full run** under scorer conditions. | Board score of the baseline; full-run time with margin under the limit. | 7 of 55 submissions lost, 3 to runtime limits no local run predicted. |
| 4-7 | **Mechanical defects first**: tool-call parsing, serialization, missing tools, timeouts, environment errors. Use a trace census (tool error rates, first-edit position, failure classes). | Census table in `Outputs/`; top defects fixed or logged. | All three changes that moved our board were mechanical (L6598, L7331, L11965). |

## 2. Infrastructure to have before the first experiment

Ported means we have working code to start from; the effort column is a guess for adapting it to a new competition.

| Component | What it must do | Start from | Effort |
|---|---|---|---|
| Rules and source snapshot | Store rules, harness source, README with hashes; flag changes | new; `comp_official/` layout | small |
| Forum and kernel puller | Dump discussions and top public notebooks to JSON; extract configs | `kaggle_pkg/_pull_discussions.py`, `_refdump.py`, `_pull_slow.py` | small |
| Leaderboard scraper and denominator solver | Public and private boards to CSV; infer task counts from distinct scores | `Outputs/_lb_final.py`, `Outputs/_leaderboard.py`; private via kagglesdk `ApiGetLeaderboardRequest(override_public=False)` after close | small |
| Scorer-parity sandbox | Per-task venvs, gold/empty validation, `/tmp` workspaces, caps, model id, one task per process | `colab_fasteval/scorerlike_eval.py`, `_make_scorerlike.py`; `kb/kblib/replay.py` (per-task pins); `local_eval/parity_rig/` | medium |
| Experiment launcher | Frozen, hash-checked package; one push; version-pinned collect; never retry a push blindly | `kaggle_pkg/run_experiment.py` (16 tests) | small |
| Paired A/B driver | Interleave arms per GPU, live progress, dead-lane guard, watchdog exit, telemetry saved beside results | `colab_fasteval/gpu_ab_run.py`, `_ab_live.py`, `_live_status.py` | medium |
| Run isolation | Per-run git worktree, process lock, provenance on every result row (model id, prompt hash, caps, line endings) | `local_eval/gate_run.py --isolate`, `local_eval/sweep.py` | small |
| Results table | Per arm x task with Wilson CIs after every collect | `kaggle_pkg/results_table.py` | small |
| Intel DB and prior-work search | Every attempt, step and tool call; crawl of logs and docs; FTS search | `kb/attemptdb/` (`build.py`, `append.py`, `verify.py`, `q.py`), `kb/kblib/logdb.py` | medium (schema is Gemma-shaped) |
| Power calculator | Rounds needed per arm for a target effect, from measured sd | rule in `.kiro/steering/gpu-usage.md` (rule 1); write a small script | small |
| Packager and zip verifier | Build the submission, print a manifest (model, caps, hashes), refuse disallowed files, leak audit | `kaggle_pkg/_verify_submit_zip.py`; the ca5v2 packager pattern (L14167) | small |
| Submission scheduler and ledger | Submit at the daily reset, check for duplicates, record slots, pending state and quota (Kaggle 4xL4 bills 4x wall time) | `kaggle_pkg/_submit_at_reset.py`, `_submit_when_clear.py`, `_push_when_slot.py`, `_submit_debug.py` | small |
| Runtime model | Estimate full-run time under scorer conditions before any submission | `Outputs/_time_cap_cost.py`, `_longest_tasks_129.py` (Gemma-shaped) | small |
| Board model | Expected score and spread from local per-task rates and past draws | `Outputs/_board_model.py`, `_best_draws.py` | small |
| Write-up pipeline | Markdown master, Kaggle-paste converter, figure builder | `Write-up/_to_kaggle.py`, `Outputs/_viz_all.py` | small |
| Storage | Bulk run outputs off the laptop (NAS), repo kept lean | `.gitignore` patterns from this repo | small |

## 3a. The experiment log

One append-only Markdown file at the repo root, `EXPERIMENT_LOG.md`. It is the source of truth; the handoff and the
README point to it. Rules:

- **Write an entry before every push, launch or submission, and when every result arrives.** No change goes into git
  without a log entry describing it.
- Entries are dated headings, newest at the bottom: `## YYYY-MM-DD -- <TYPE>: <one-line summary>`, where TYPE is one of
  SETUP, PRE-REGISTERED, LAUNCHED, RESULT, SUBMISSION, BOARD, DECISION, CORRECTION, NOTE.
- Never edit an old entry's claim. Add a CORRECTION entry and mark the old one `[RETRACTED, see <date>]`.
- Keep two blocks at the top, updated in place: **Standing truth** (current best, finals, verified facts) and
  **Graveyard** (killed ideas, each with the entry that killed it).
- Record ids and hashes: kernel slug and version, submission ref, package or arm hash, task list hash.

Starter file:

```markdown
# <Competition> -- Experiment Log

## Standing truth (update in place)
- Metric: ...
- Limits: submissions per day ..., runtime ..., hardware ..., internet ...
- Current best: none yet
- Finals selected: none yet

## Graveyard (killed ideas; update in place)
| Idea | Killed by (entry date) | Why |
|---|---|---|

---

## YYYY-MM-DD -- SETUP: log created
- Repo state: ...
- Rules captured: ...
- Next: ...
```

## 3b. Working protocol

**Every experiment** (copy into the log before launch):

```
Question:            one sentence
Change:              exactly one variable; everything else hash-pinned
Tasks / rounds:      list or file + hash; rounds per arm
Detectable effect:   from measured sd (state it in tasks)
Pass rule:           numeric, decided now
Stop rules:          failure, early stop, platform deadline, quota ceiling
Cost:                device-hours (Kaggle 4xL4 = 4x wall) or CU, and the quota left after
Mechanism metric:    what should move in nearly every attempt if the idea works
Kill date:           for any multi-day line
```

**Before calling anything new**: search the record (`q.py --prior`, two or three phrasings) and cite what you find.

**Before stating a mechanism**: read all traces of the arm and its control; check the sample was not selected on the
outcome.

**Every submission**:
- full-run time estimated under scorer conditions, with margin;
- zip verified against its registration; manifest printed;
- one per day, logged with ref, hashes and intent; never a CPU-only or untested build;
- results logged when they arrive, public and private once available.

**Selection**: freeze the best pack early; spend slots on repeat draws; choose finals by pack mean, then the best
public draw within the pack (within-pack public/private r = +0.51, L26860). Do not select a pack on a local gain alone
for a weak model.

## 4. Steering rules to carry over

Create these in the new workspace's `.kiro/steering/` on day 3, with numbers replaced by the new competition's
measurements:

0. **Log every change**: append an `EXPERIMENT_LOG.md` entry before every commit, push, launch or submission, and when
   each result arrives (section 3a). Day 0, before anything else.
1. **Prior-work check** (`prior-work-check.md` from this repo): search the DB before calling an idea new; cite results.
2. **Measure first**: no arm before the noise floor and denominators are measured; size A/Bs from the measured sd.
3. **Parity first**: no local number is trusted until the rig reproduces a known board result; every result row
   carries its provenance.
4. **Trace first**: mechanisms are stated only after reading the traces of both arms.
5. **Board is the judge for weak models**: a local gain buys a board draw, nothing more.
6. **Runtime margin**: no submission without a full-run time estimate under scorer conditions.
7. **Quota and slots**: keep a ledger; count multi-GPU billing correctly; never retry a push or submit without checking
   the remote state first.
8. **Kill dates**: every multi-day line has a date and a cheap test that can end it.
9. **Graveyard**: keep a list of killed ideas at the top of the log (Poker brief section 9 style); a proposal must say
   whether it is already tested, a rebrand, or new.
10. **Reproduce the best public work first**: before any original idea, reproduce the top public notebook or config
    and measure it on your own rig.

## 4a. Lessons from all four competitions, as checks

Four competitions taught the same few lessons, and the ones carried only as prose were re-learned
(`docs/LESSONS_LEARNED.md` section 11). Each is a check here:

| Lesson | Seen in | Check |
|---|---|---|
| Local scores can mislead or run opposite to the board | Biohub, Poker, Gemma | Build a dev-to-hidden correction (Poker's eval-honest harness, or a board/local ratio from the first 3 draws) and score every idea on it. |
| Complexity raises local scores and lowers the board | Poker, Gemma | Any change that adds steps, rules, models or branches needs a board draw before it is stacked with another. |
| The metric and scorer hide the cheapest wins | Biohub, Attack, Gemma | Day 0: write out the metric's penalties, the scorer's limits and every denominator. |
| Public work is the fastest start | Poker, Gemma | Day 1: reproduce the top public notebook. |
| Runs are noisy and time walls are hard | Attack, Gemma | Measure the run-to-run spread and the full-run time; keep a margin; resubmit a frozen build for draws. |
| Lessons get lost between sessions | all four | Searchable log, graveyard and prior-work search from day 3. |
| Research repos sprawl | Poker, Gemma | Canonical code vs experiments vs archive from day 1; one dependency file; repo-relative paths. |
| Platform rules differ per competition (accelerator, submissions per day, runtime) | Biohub (P100 forbidden, 5/day), Attack, Gemma (1/day, 12 h) | Day-0 rules capture records hardware, daily limit, pending limit and runtime. |

Earlier handoffs to read at the start: `C:\Users\biges\kAGGLE\working\HANDOFF.md` (Attack),
`C:\Users\biges\kAGGLE\Biohub-Cell-tracking\HANDOFF.md` (Biohub),
`C:\Users\biges\OneDrive\Documents\Poker\specs\poker-collusion-detection\AI_HANDOFF_BRIEF.md` (Poker, including its
prompt templates for getting a second model to review without re-proposing killed ideas).

## 5. Repo and machine hygiene

- Keep the repo root to code folders, the log, the handoff and the README. Put scratch in `scratch/` (ignored) and old
  bundles in `archive/`.
- Bulk outputs (run downloads, traces, archives) go to the NAS; keep only analysis scripts and summaries in git. The
  Gemma `Outputs/` folder reached 11 GB with 1,085 items.
- Ignore from day 1: chat transcripts, crash dumps, run-input tars, packed bundles, model weights, competition data.
- Run `git gc` after interrupted operations; the Gemma `.git` had 2.6 GB of leftover temp objects.
- Record every background process id and stop it in the same task; never run two jobs on one working tree.
- Machine sleep and Windows suspend break long runs; disable sleep or schedule with wall-clock polling.

## 6. Reusable code inventory (all in this repo, tracked in git)

**Kaggle operations**: `kaggle_pkg/run_experiment.py`, `results_table.py`, `_collect_pushed.py`, `_pull_slow.py`,
`_pull_discussions.py`, `_push_when_slot.py`, `_submit_at_reset.py`, `_submit_when_clear.py`, `_submit_debug.py`,
`_verify_submit_zip.py`, `_refresh_submissions.py`, `fs_order_probe.py`, `tool_lora_runner.py` (adapter guard,
tolerance serving gate).

**Evaluation and serving**: `colab_fasteval/gpu_ab_run.py`, `scorerlike_eval.py`, `_make_scorerlike.py`,
`_skill_yaml_check.py`, `_live_status.py`, `colab_mcp.py`; `local_eval/gate_run.py`, `sweep.py`, `rescore_pinned.py`,
`parity_rig/replay_verify2.py`, `serve_vllm_e4b.sh`, `serve_12b_vllm.sh` (fully commented hard-to-serve recipe);
`kb/kblib/replay.py`.

**Record and analysis**: `kb/attemptdb/` (`build.py`, `append.py`, `verify.py`, `q.py`), `kb/kblib/logdb.py`;
`Outputs/_lb_final.py`, `_best_draws.py`, `_board_model.py`, `_fetch_submissions.py`, `_select3_sim.py`,
`_passk_ceiling.py`, `_vllm_scan.py`, `_arm_mechanisms.py`, `_direction_register.py`, `_viz_all.py`.

**Write-up**: `Write-up/WRITEUP.md` (structure and tone to reuse), `Write-up/_to_kaggle.py`.

**Runbooks**: `docs/KAGGLE_BEST_PRACTICES.md`, `docs/COLAB_BEST_PRACTICES.md`, `docs/LORA_BEST_PRACTICES.md`.

**Agent designs** (reuse with care; none improved the board): best-of-k hybrid in `colab_fasteval/bok_src/` with its
test suites; gate v1.1 check script.

## 7. Platform facts worth remembering (verify again; platforms change)

- Kaggle: 1 submission per day, one pending at a time, no cancel in the CLI, 2 concurrent batch GPU sessions, weekly
  GPU quota, multi-GPU sessions bill per device. A daily-limit rejection shows as a bare "400 Bad Request".
- Kaggle mounts datasets at `/kaggle/input/<name>`; the layout changed once mid-competition. Anything written to
  `/kaggle/working` becomes output; put scratch under `/tmp`.
- `kaggle kernels output` returns one zip for big outputs; download once and extract selectively.
- Late submissions are scored on both boards after the close; they are a free test on the hidden set.
- Colab: Drive mount needs consent per VM; secrets are not readable outside the web UI; VMs are reclaimed when idle;
  a driver that does not exit keeps billing.
- vLLM (Gemma-era versions): CUDA graphs could skip LoRA adapters on some requests; overflow errors report a fixed
  lower bound, not the prompt size; two servers booting on one GPU each profile as sole owner and can OOM.

## 8. Open questions carried over from Gemma

If a similar agent competition comes up, these are unresolved and worth one cheap test each:

- Was the E4B v1.1 LoRA vs no-LoRA board gap (9 vs 2 of 116 tasks) real, or noise? The local A/B said noise (L26063).
- How often does a parallel best-of-k agent hit the runtime limit on hidden tasks?
- Does the A3-style serialization example transfer to other models and tool parsers?
- How much does selecting the best public draw within a frozen pack gain on average (estimated +0.5 to +1 task)?
