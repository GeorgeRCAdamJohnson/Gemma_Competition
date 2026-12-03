# Proposal: Physical-Engineering's Last Exam

**Status:** Research proposal; no PLE harness, development run, or submission is claimed.
**Prepared:** November 29, 2026.

## Recommendation

After the Gemma competition closes, build an open-source, evidence-driven agent
harness for [Google's Physical-Engineering's Last Exam (PLE)](https://www.kaggle.com/competitions/physical-engineerings-last-exam).
The aim is to qualify for the final and produce a competitive score at a
defensible inference cost. This is a proposed direction, not evidence that our
existing Gemma agent can solve engineering tasks.

PLE is a strong fit for our experience with agent tools, context management,
failure analysis, repeated evaluations, and reproducible packaging. Unlike the
Gemma competition, this one permits a custom harness. It also introduces
substantial new challenges: engineering calculations, drawings, spreadsheets,
CAD, unfamiliar project files, and a judged writeup.

## Competition and qualification

- **Final submission:** January 5, 2027, 23:59 UTC. The Kaggle account is
  already marked as entered; a submitted Writeup has not been verified.
- **Prize pool:** $400,000, with $250,000, $100,000, and $50,000 for the
  first three eligible places.
- **Benchmark:** 85 tasks: 29 public development tasks and 56 hidden test
  tasks. Each task is scored from 0 to 1 using automated checks, an LLM judge,
  or both.
- **Stage 1:** a Kaggle Writeup, eligibility checks and possible prescreening;
  up to 100 entries advance. The Writeup is limited to 2,000 words and must
  cover the five rubric criteria, with an architecture diagram, a
  score-versus-cost plot, and a dev-set failure breakdown. Cross-model
  generalizability is worth 15 points; test at least two models on the dev set.
- **Stage 2:** live hidden-task evaluation. The top three eligible systems on
  the performance-cost Pareto frontier are ranked by mean test score. The
  minimum mean test score for frontier and prize eligibility is 0.138.
- **Submission:** a public GitHub commit containing the harness, valid
  `submission.yaml`, appropriate license, and exported development
  `artifacts/`, linked from a submitted Kaggle Writeup with the commit SHA.

The [competition overview](https://www.kaggle.com/competitions/physical-engineerings-last-exam/overview)
is the authority for submission requirements; recheck it before committing or
submitting. The [benchmark site](https://ple-bench.com/) publishes model/harness
baseline results, but those are not competition entries and do not establish
our likely rank.

## Proposed agent

Start from an official, inspectable sample rather than building the transport
from scratch. Compare the compact
[`minimal`](https://github.com/google-research/ple/tree/main/sample_submissions/minimal)
and [`plan-verify`](https://github.com/google-research/ple/tree/main/sample_submissions/plan-verify)
starters; consider
[`custom-openai`](https://github.com/google-research/ple/tree/main/sample_submissions/custom-openai)
if its MCP, streaming, and context-handling support reduces implementation
work. Establish the unmodified starter's performance before adding features.

### Hypothesis: grounded deliverable verification

The proposed improvement is a **general evidence-to-deliverable workflow**:

1. **Inventory:** identify required deliverables, available project files,
   units, applicable stated constraints, and relevant local tools.
2. **Evidence ledger:** record source locations, assumptions, calculations,
   unresolved questions, and the checks that could distinguish alternatives.
   Keep this compact enough to survive long tasks and context compaction.
3. **Produce:** create the requested outputs in the specified locations,
   using appropriate available tools. Save intermediate work before time runs
   out.
4. **Verify:** run bounded, issue-specific checks where possible: units and
   numerical consistency, file existence and format, constraints explicitly
   supported by the input, and consistency between deliverables and summary.
   Surface missing evidence or failed checks; do not silently claim success.
5. **Finish:** prioritize a usable deliverable and an honest summary before
   the deadline, rather than spending the entire budget on exploration.

Treat each addition as an experimental arm, not an assumed improvement.
Especially test whether verification catches real errors without rejecting
good work or consuming excessive tokens. Some design tasks require both
constraint satisfaction and optimization; a merely compliant design is not
necessarily a high-scoring one.

**Safety boundary:** Benchmark outputs are experimental and must not be used
for real-world engineering decisions without qualified professional review.
Do not fabricate code citations, safety compliance, measurements, or evidence.

## Evaluation design

1. **Preflight:** verify Docker/WSL resources, dataset access, kit compatibility,
   model access, and the approved spending cap. Run the official smoke and MCP
   checks before a full evaluation.
2. **Baseline:** freeze a starter version and evaluate the full 29-task dev set
   when resources allow. Record task-level scores, missing results, model,
   judge, elapsed time, token usage, dollar cost where measurable, task and
   kit versions, and artifact provenance. A missing result is not a measured
   successful zero-cost run.
3. **Controlled ablations:** compare one change at a time against the frozen
   baseline on the same tasks and model. Start with a small, preselected,
   diverse subset spanning disciplines and output types; repeat where
   affordable. Record improvements, regressions, uncertainty, timeouts, and
   cost per task. Do not select solely on a single favorable run.
4. **Generalization:** before tuning, reserve a subset of dev tasks for a final
   check, with its task-level results withheld from design decisions where
   practical. The dev set is small and public, not a substitute for the hidden
   set. After selecting the candidate, run the complete dev set and compare
   at least two models, documenting the judge and model differences.
5. **Selection:** favor a reproducible candidate that improves the paired
   score-cost trade-off, avoids material regressions, and passes protocol and
   artifact checks. Pre-register the decision rule and budget before running
   the comparison; do not manufacture a significance claim from a small
   sample.

No hard-coded task answers, task-ID-specific behavior, reference-file access,
or grader inspection at runtime. Never log or retain hidden task contents.
The [official fair-play rules](https://github.com/google-research/ple/blob/main/docs/rules.md)
and current Kaggle rules govern if any proposed technique conflicts.

## Compute, cost, and model decisions

- The final harness must use one of the competition's sponsored models.
  Official evaluation supplies its model key; this does **not** make local
  experiments automatically free.
- Development may use local models or personal APIs according to the Kaggle
  overview. The official GitHub rules and samples currently also say that
  submitted artifacts must be generated with the exact submitted model.
  **These sources conflict:** use the exact final model for final artifacts
  where feasible, and obtain organizer clarification before relying on the
  Kaggle page's different-model allowance.
- Local development requires Docker, `uv`, a gated Hugging Face dataset, and
  model and judge access. The official evaluation guide recommends at least
  **6 CPUs and 16.25 GB Docker memory** for the largest task plus serving
  stack; some world images are large. Windows users should work inside the
  WSL 2 Linux filesystem. See the [evaluation guide](https://github.com/google-research/ple/blob/main/eval/README.md).
- A task may run up to **six hours**; a complete sequential pass could take
  up to 174 task-hours before setup and grading, though actual runs may be
  shorter. Capacity and budget must be measured, not assumed.
- Set explicit user-approved caps for cloud/API spend, local runtime, and
  parallelism before launching anything. Pilot cheaply first; estimate
  full-run costs from observed usage. Compare official-model costs and judge
  costs separately, and identify any unavailable pricing.

### Development compute estimate

This is a **planning scenario**, not a minimum or a guarantee of
qualification or winning. We have not run PLE or measured our own costs.
It covers development, not the organizer-funded hidden evaluation.

| Work | Assumed task attempts |
|---|---:|
| Complete baseline on model A | 29 |
| Complete cross-model comparison on model B | 29 |
| Two candidates, each paired against a baseline on 8 tasks | 32 |
| Two complete final-candidate passes on the selected model | 58 |
| Diagnostic reruns and execution failures | 16 |
| **Total** | **164** |

This example has four complete passes, including two with the final candidate.
It provides a reasonable initial research budget, not proof that the
experiments are sufficient. It excludes any additional full passes, separate
judge-only regrading, and retries beyond the 16 reserved attempts.

The [PLE paper](https://arxiv.org/abs/2610.30537v1) reports its strongest
paper configuration, Opus 5.5 with Claude Code, at **63 minutes, 27 million
tokens, and $17.18 in list-price inference per task**, averaged over the
benchmark. That paper harness is not necessarily our competition harness;
the public dev mix, model, caching, provider pricing, retry behavior, and
task difficulty may differ. The paper's other Opus harnesses span roughly
$12.53-$35.15 per task, illustrating the sensitivity to harness design.

Using the single $17.18/63-minute paper average as a simple proxy:

- **164 attempts:** about **172 task-hours**, **4.43 billion token
  occurrences**, and **$2,818 model inference**. Token occurrences include
  repeated and potentially cached context, not 4.43 billion unique tokens.
- **One 29-task pass:** about **30 task-hours** and **$498 model inference**.
- **Model-inference reserve:** roughly **$3,200-$3,600**, including a
  15%-25% dollar contingency on the $2,818 proxy. This contingency is separate
  from the 16 attempts already counted above; it covers cost overruns, not an
  authorization to spend.
- At the paper's $12.53-$35.15 per-task examples, the same 164 attempts
  would instead cost approximately **$2,055-$5,765** in model inference,
  before contingency. These are examples, not reliable lower or upper bounds.

The dollar figures above **exclude** infrastructure, storage, network charges,
local model hosting, paid judge calls, and separate regrading. Judge cost
depends on the task mix, output length, provider, and retries; a credible
all-in estimate needs a measured pilot. A local judge can reduce cash API
spend, but may consume GPU resources and may not match the official judge.
Provider discounts or sponsored credits should not be assumed.

For local Docker capacity, the official full-dev sizing is approximately
**6 CPUs and 16.25 GB of memory per concurrent task slot**, before allowance
for the host and a locally served model or judge. At the paper-average runtime,
172 task-hours equate to roughly **1,033 reserved vCPU-hours** at six CPUs per
slot; this is allocated capacity, not measured CPU utilization. Two slots
could ideally complete the task workload in about **86 wall-clock hours**,
but image builds, grading, retries, scheduling, and uneven task durations add
time. A per-task GPU is not required when using remote model and judge APIs.

The six-hour task limit implies up to **984 task-hours** for 164 attempts
before setup and separate grading, not an expected runtime. Validate the
budget with a capped, diverse pilot: record actual task duration, token/cache
usage, model and judge spend, resource use, and failure rate; then revise the
estimate before approving the full program.

## Proposed schedule

| Phase | Target | Deliverable / decision gate |
|---|---|---|
| Finish Gemma | Through Dec 2 | Preserve final submission focus; no competing compute unless approved. |
| PLE preflight | Dec 3-5 | Rules/source-version review, starter selection, resource and access checks, smoke test, approved budget. |
| Baseline and failure taxonomy | Dec 6-12 | Reproducible baseline; identify failure modes across disciplines and deliverable types. |
| Controlled experiments | Dec 13-22 | Small paired ablations; retain only changes with evidence and manageable cost. |
| Final evaluation | Dec 23-30 | Full dev artifacts, cross-model comparison, held-out dev review, final model selection and packaging checks. |
| Writeup and submission | Dec 31-Jan 5 | Three figures, transparent failures and ablations, final commit, kit checks, submitted Kaggle Writeup. Allow time for corrections. |

These are planning targets, not claims that capacity or funding is available.
If the baseline cannot complete reliably or costs exceed the approved cap,
pause and rescope instead of launching a large run.

## Submission checklist

- [ ] Recheck current competition rules, deadlines, model list, and artifact-model
      policy; resolve the documentation conflict.
- [ ] Generate full development `artifacts/` with the final harness; do not
      hand-edit exported artifacts or manifests.
- [ ] Run `kit check` and `kit artifacts`; verify reproducibility, licensing,
      the public commit SHA, and no credentials in the repository.
- [ ] Prepare the required figures and documented two-model comparison.
- [ ] Submit the Kaggle Writeup; confirm it is submitted, not a draft.

**Decision requested:** approve PLE as the next project and set the permitted
development spend and compute limits before any paid or long-running work.

## Primary sources

- [Competition overview and evaluation](https://www.kaggle.com/competitions/physical-engineerings-last-exam/overview)
- [Competition guide and runtime contract](https://ple-bench.com/competition/guide)
- [Official repository and starter harnesses](https://github.com/google-research/ple)
- [Development evaluation and resources](https://github.com/google-research/ple/blob/main/eval/README.md)
- [Artifact requirements](https://github.com/google-research/ple/blob/main/docs/artifacts.md)
- [Benchmark rules and scoring](https://github.com/google-research/ple/blob/main/docs/rules.md)
