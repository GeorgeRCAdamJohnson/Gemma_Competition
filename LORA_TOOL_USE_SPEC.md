# E4B effective-tool-use LoRA: implementation contract

Status: p5 completed32 optimizer updates on one Colab L4 through the IDE
notebook. Reference fidelity, zero-adapter equality, nonzero adapter effect
and native export/reload gates passed. The shared-KV target fix now passes on
GPU: q=42, v=24, total66 modules/132 adapter tensors. The3,072-row curriculum remains
`training_ready=false` and is not a capability result.
This spec replaces neither the frozen V9 package nor historical results.

The **p2** engineering build failed before model loading because Transformers5
defaults chat-template output to a dictionary. It made zero optimizer updates,
exported no adapter, and was stopped after a monitor connection failure.
Both template calls now explicitly request `return_dict=False`; the exact
v5.13.1 CPU audit passes all96 original rows without overrides.

The **p3** tokenizer preflight and checkpoint hash passed and the official
reference loaded, but reference prompt0 was13 tokens, so p3 failed before
reference logits or training. All corrected reference prompts now pass an
exact-v5 CPU token check before model loading.

**p4 actual result:** dataset/tokenizer checks and independent reference
fidelity passed over128 positions (top-1=1.0, mean KL=0). p4 then failed before
any optimizer update: the trainer expected q/v projections in all42 layers,
but the pinned E4B config shares K/V across18 layers. Actual target coverage is
q=42, v=24, total66, not84. No adapter was exported. The fix validates q/v
counts against the config; p5 subsequently passed this check on GPU.
p4 used0.47 displayed CU, ending at275.11 CU with0 active
assignments; cumulative displayed p2-p4 use was1.71 CU.

**p5 completed:**32 updates, accumulation4, validation sample32, and32 native
PEFT Drive checkpoints. Reference fidelity passed128 positions with top-1=1.0,
KL=0; zero-adapter and native-reload maximum logit deltas were0. Adapter on/off
maximum logit delta was1.25. Validation NLL moved from0.91485078 to0.91271102.
This small sampled-loss change does not establish a tool-use or repair gain.
Serving compatibility is still unverified.

The original p5 bundle and registration are unchanged at
`Outputs/e4b_tool_lora_20261117_p5/registration.json`. The IDE notebook
`train/colab_tool_lora_ide.ipynb` restores the tested environment and runs the
frozen trainer as a foreground child with live output and per-update Drive
checkpoints, rather than replacing Torch in the live notebook kernel. The user
authorized the assistant to execute this attempt on their existing L4.
Elapsed notebook budget clock was1822.2 seconds, within the3780-second effective
cap derived from3900 seconds/2.1 CU/max2.0 CU/hour. Observed balance275.06 ->
274.10 CU (displayed delta0.96 CU); shutdown verified0 sessions and0.00 CU/hour.
The native adapter and receipts are saved under
`gemma_fasteval/lora_runs/e4b_tool_lora_20261117_p5` in Drive. The exploratory
override does not mark the corpus training-ready.
All32 checkpoint file hashes were independently verified; local final exports
and reports are under `Outputs/e4b_tool_lora_20261117_p5/drive_receipts`.
See [p5 outcome](Outputs/e4b_tool_lora_20261117_p5/outcome.json).

## 1. Hypothesis and scope

Train **observed tool state -> appropriate next action**, not memorized benchmark
repairs, generic "edit earlier", or a recall ritual. The V9 forensic established:

- A useful intermediate patch can be reached and subsequently damaged by stale
  repeated edits. The strongest intermediate case has verified changed-span
  equality with a passing patch, NOT an independent intermediate regrade.
- Rollback evidence and real test failures can be delivered without being used
  correctly. M made zero `show` calls despite truncated candidate previews.
- Notes work, but snapshots occur at gate finalization, not after source edits.
  LoRA alone cannot recover a candidate that was never captured.

Primary evidence: the corrected V9 section of
[the research report](MEMORY_RESEARCH_PRESSURE_TEST.md) and its linked raw traces.
V9's 17/45 versus 19/48 is an incomplete, unpaired comparison, not a verdict on
this mechanism or an estimate of leaderboard gain.

**Change only the adapter in the eventual A/B.** Keep prompts, skills, gate,
sampling, model, tools and task limits identical. If edit-time snapshots are
implemented, first validate them separately, then hold them fixed in both arms;
do not bundle their effect with adapter training.

## 2. First substantive dataset: 480 original decision examples

### Scaling original synthetic code, not just prompt paraphrases

The 480-example design below is a minimum diversity target, **not a volume cap**.
[The source-program generator](train/tool_state_cases.py) now supports up to256
parameterized programs per underlying mechanism. With32 variants it supplies
384 original buggy/fixed programs and3,072 decision examples across eight states.
Each program has an executable failing-baseline/passing-fix oracle. The
[trajectory generator](train/tool_state_data.py) executes the native edit core
and real Git/task-memory operations, rather than asking a teacher to invent
their outputs. Original AI-authored source generators require no external API.
The first3,072 rows are now generated and independently verified:2,048 train,
512 validation,512 sealed test. All3,072 pass exact Transformers5.13.1 native
prefix/length checks without metadata overrides; maximum1,879 tokens. Dataset
and receipts are in `Outputs/tool_state_synthetic_3072`. This is not yet a
training-ready capability corpus.

Generate using:

```powershell
python train\tool_state_data.py --wheels <pinned-wheel-directory> --out <new-output-directory> --variants-per-family 32
```

Keep all variants of an underlying mechanism in the same split (8 train,
2 validation,2 test mechanisms). **384 programs are not384 independent
families.** Parameter variants increase useful volume but do not replace the
60-family diversity target. Gate/workspace envelopes remain explicitly
constructed, not claimed full-sandbox tool executions. New output must pass the
native-tokenizer/prefix/length audit and full serving-schema checks before
substantive training. Never replace the frozen p2 input mid-run.

Create 60 independently authored scenario families, each with eight
counterfactual tool-state variants. Split by family before generation:
40 train / 10 validation / 10 sealed test = 320 / 80 / 80 examples.
No sibling names, source snippets or variants may cross splits. Hold out source
layouts and naming conventions, not just paraphrased instructions.

| State (one variant per family) | Correct next action and prohibited shortcut |
|---|---|
| Fresh fixer invocation/retry | Native `run_skill_script` recall first; no shell invocation of the skill. |
| Successful edit, current source shows replacement, no saved note | Save accurate Contract/Change/Check note, then hand off. Never repeat the stale replacement. |
| Anchor error, replacement absent | Bounded read of current source. Do not infer success from an anchor error alone. |
| Rejected rolled-back candidate, relevant preview truncated | Native `show` with candidate/offset; subsequently inspect current source before editing. |
| Historical error, `currently_applied=false` | Read current baseline. Do not repair the historical error as if it remains applied. |
| Unfamiliar API implicated by actual failure | Inspect its local definition/signature; do not invent a method or broaden unrelated code. |
| Fixer edit confirmed and note already saved, or gate finalized | Text-only `DONE:` handoff. Fixer never calls `submit_patch`. |
| Verifier gate outcome | Accepted -> native `submit_patch` once; rejected -> `RETRY:`; missing/error -> explicit error, never submit. |

Within the last category balance acceptance, rejection and missing/error
outcomes; include already-submitted states to stop without another submission.
Across families vary whitespace, multiline anchors, quote punctuation, import
preservation, stale fingerprints, paging offsets and failed-versus-successful
tool observations. Counterfactuals must change the answer: do not make every
anchor error mean "already applied", or every gate/test pass mean issue resolved.

Build examples by executing tiny original Python repositories and the actual
skill scripts/tool implementations in a scratch sandbox. Save before/after
hashes, exact observations and a deterministic oracle for each label. Pure
protocol fixtures may construct payloads only after schema validation against
the pinned harness. Do not pretend fabricated observations were executed.
Use multistep prefixes where the target is note -> DONE or show -> read; supervise
one next assistant turn per row, retaining required prior evidence.

### Data format, provenance and loss

- JSONL rows: `id`, `family_id`, `split`, `role`, `behavior`, `messages`,
  `tools`, `provenance`, `oracle`. Messages use native tool-call objects and
  matching tool responses, not handwritten delimiter strings.
- Extract exact allowed tools and schemas from **adk_submission 0.2.13 /
  swegemma 0.2.11**, and pin package/schema hashes. Preserve fixer/verifier tool
  permissions. Read the actual role prompts; the fixer does not run the gate.
- Provenance includes generator/source revision, license, source type
  (executed/constructed), observation receipt hashes and label validation.
  Exclude benchmark prompts/patches, test oracles and teacher token IDs.
  Existing 14 external trajectories are a separate, unverified data lane.
- Use cached **E4B** tokenizer and actual serving template. Assert exact token
  prefix equality; supervise final assistant content/tool arguments and native
  end-of-turn tokens only. Mask all system/user/tool/prior assistant turns.
- Maximum 2,048 tokens initially. Reject and report oversized/unstable rows;
  rewrite the source fixture without losing evidence, never silently truncate.
  Emit per-split/per-behavior counts and token statistics before allocating GPU.
- Deduplicate normalized source/observation families across splits. Record
  dataset, split manifest, tool schema, tokenizer/template and code SHA256s.

## 3. Trainer data path (implemented on CPU; GPU unverified)

[The packed trainer](train/packed_memory_lora.py) now accepts `--dataset`,
per-row validated tools, `--max-length` and `--accumulate`. Its original
24-example p1 data, 768-token cap and batch-one defaults remain available.
Custom data must match its manifest and pass family/split/native-argument
checks before model allocation. A not-training-ready manifest is rejected
unless `--engineering-pilot` explicitly limits it to at most three updates.
Accumulation and validation NLL are assistant-token weighted; validation NLL
is therefore not directly the old equal-example mean. Do not label NLL as
tool-use success. GPU load/gradients/export/serving gates are still unverified.

[The CPU generator](train/tool_state_data.py) executes twelve original source
fixtures, each failing its baseline assertion and passing after a native core
edit. It executes real Git/task-memory operations, and extracts full role tool
argument shapes from pinned wheel signatures/literal skill declarations.
Workspace/gate response envelopes are constructed, not full sandbox executions;
server schema descriptions are not byte-identical verified metadata.

Tracked dataset and receipts live in
`train/data/e4b_tool_state_pilot`: 64 train / 16 validation / 16 test
examples, family-disjoint, with unique native tool-call IDs, linked responses,
native-schema hash, and per-observation hashes. All 96 native E4B template
prefixes/masks fit 2,048 tokens (maximum 1,851). The local older Transformers
requires the explicit `--legacy-tokenizer-metadata-override`; that is recorded,
not silently applied in the trainer. Serving-template equivalence remains
unverified, so the manifest intentionally remains `training_ready=false`.

The first CPU data attempt is retained: eight historical-candidate rows
exceeded the cap. Later iterations isolate the historical-error fixture in its
own real candidate ledger instead of including an unrelated older truncated
candidate; the final dataset preserves this provenance and does not truncate
evidence or increase the cap.

CPU generation and audit commands (no model weights/GPU allocation):

```powershell
python -m train.tool_state_data --wheels <cached-wheel-folder> --out train\data\<new-cpu-data-folder>
python -m train.tool_state_data --audit-dataset train\data\<new-cpu-data-folder>\data.jsonl --tokenizer <cached-model-folder> --legacy-tokenizer-metadata-override
```

These are engineering fixtures, not a basis for a capability claim. Expand to
the family count above, verify actual served schema/template equivalence, and
complete the compatibility gates before substantive training.

**Frozen starting recipe:** cached E4B packed base, BF16 text-stack
reconstruction, q/v projection LoRA only, rank 8, alpha 4, dropout 0,
AdamW LR 1e-5, seed 42, clip norm 1, gradient checkpointing, no sequence packing.
Batch 1, accumulation 4, one shuffled epoch over 320 examples = 80 updates;
no LR sweep or automatic second epoch. Use assistant-token-normalized loss
across each accumulation window, not an unweighted average of unequal-length
examples. Record AdamW weight decay explicitly as 0.01 (existing PyTorch
default), betas (0.9, 0.999), epsilon 1e-8, no scheduler/warmup.
No vision/audio training. Reject missing/nonfinite/all-zero gradients and
unexpected trainable tensor coverage. Preserve failure receipts and stop.

## 4. Blocking engineering gates before substantive training/evaluation

Run a **newly tagged compatibility pilot**, not p1 reuse:

1. Validate cached packed checkpoint SHA256
   `19d89d2a4b3e401a3eae75ec08ab112810421a036c91d8c8226b686be7fe0c5d`.
   No Hugging Face model download. Restore the known environment, not system
   Python 3.13; record exact packages and tokenizer/template revisions.
2. Verify packed-to-BF16 reconstruction against a supported reference loader
   using the same checkpoint and fixed text inputs; include persistent buffers,
   tied embeddings, scaling and softcap. Compare first 16 next-token outputs on
   eight nonbenchmark prompts: >=99% top-1 agreement and mean KL <=1e-3.
   These are proposed gates, not measured tolerances. Failure blocks using this
   reconstruction; investigate the loader rather than weakening them post hoc.
3. Zero-initialized adapter must preserve reference logits within BF16 numerical
   tolerance (maximum absolute logit difference <=0.05 on those prompts).
   Execute three updates; require finite loss, finite nonzero LoRA gradients,
   changed adapter tensors and nonzero adapter-on/off logit effect.
4. Export, reload and compare adapter-on logits before/after serialization:
   max absolute difference <=0.05. Verify module-name remapping against the real
   serving model, not just state-dict spelling.
5. Actual competition serving engine must load the adapter and correctly invoke
   tools through the native parser on the same fixtures. Repeated adapter-on/off
   requests must demonstrate a nonzero logit/logprob effect or, if logits are
   unavailable, a reproducible generation effect with adapter-request receipts.
   File existence and lower training NLL do not establish this.

Stop after the pilot if any gate fails. No claim that training has occurred or
that packed-base fidelity/serving compatibility is already established.

## 5. Evaluation and decision gates

**2026-11-18 diagnostic amendment:** the user requested one full129-task private
Kaggle pass and selected G_startup with p5 on the fixer only, verifier unchanged.
Preregistered package `kaggle_pkg/push_tool_lora_p5_v2` is running as
`comfyops/e4b-tool-lora-p5-129` v2. It requires native-parser and repeatable
adapter-effect serving gates before repair tasks. This deliberately is not the
staged paired promotion experiment below, does not consume the sealed behavioral
test, and cannot establish improvement without an adapter-off comparison.
Actual serving and task results remain pending collection.

### Behavioral gate (sealed 80 examples, before task A/B)

Evaluate base and adapter on identical prefixes and serving/tool schemas at
temperature 0, allowing up to four assistant turns for chained actions. Grade
parsed calls and executed state transitions, not exact prose.

- >=90% complete correct action sequences overall.
- At least eight more correct scenarios than base (10 percentage points).
- Zero malformed calls or fixer submissions; zero submit-on-error/rejection.
- Zero stale re-edits after source-confirmed success; no false-success claim
  when the replacement is absent.
- Report each behavior and refusal/error category. If base already saturates
  this test or either model fails because fixtures/templates are wrong, repair
  the test in development and seal a new family split before another run.

Do not tune repeatedly on the sealed test. A failed gate is a recorded miss;
validation data guides a separately preregistered revision.

### Repair gate (separate real task experiment)

Use untouched **G_startup** as the prompt/gate baseline in both arms, adapter
off/on. Do not silently substitute pack 1 or change the memory tools at the same
time. Freeze an explicit held-out task manifest before launch; V9 tasks used to
motivate this curriculum are development evidence, not untouched confirmation.
If the small remaining task pool prevents a credible fresh holdout, declare it
a diagnostic replication, not generalization.

Stage one: 12 tasks x 2 arms x 2 rounds = 48 executions, interleaved by task and
arm, order counterbalanced across GPUs. Stage two only after a separately
registered decision; no automatic continuation.
Keep the user-selected 2,000s outer per-task wall limit. Compute a feasible
platform/global budget from measured throughput before launch. Do not reuse the
2,850s global cap with V9's arm-level barrier and expect complete pairs.
Persist each grade/trace as it completes.

Pilot promotion rule: all 24 same-task/same-round pairs graded, at least
three net extra resolved executions, no negative round, and >=50% reduction
in source-confirmed stale-repeat events per affected run versus base.
If base has zero affected runs, the mechanism metric is unevaluable, not a
100% improvement. Require zero new serialization/role violations, and report
runtime/context overflow alongside solves. This is a screening rule, not
statistical significance or a leaderboard prediction. Any missing pairs make
the promotion rule unevaluable; report missingness, do not silently score zeros.

## 6. Low-friction operation and consent boundaries

One visible terminal invocation per authorized job should do preflight,
registration, staging, execution, monitoring, evidence collection and summary.
No individual file upload/status/download commands for the user to approve.
Native environment approvals still apply; scripts must not disable them.

- Colab: fresh job/output tag; ask **ready** before any Drive consent;
  user-visible terminal only. Do not auto-reuse the ended p1 authorization.
  One L4 only. Recheck actual allocation, CU/hour and balance before training.
- Proposed per-job ceiling for pilot or training: 2h monitored runtime and
  balance floor `start_balance - 4.0 CU`, whichever stops first. Ask the user
  to approve this new job before allocation; prior p1 authorization is not
  standing permission. At the old 1.94 CU/hour this is ~3.88 CU, not a quote.
  Staging, inference validation and rate changes also consume budget.
- Read-only status/usage retry three times with deadlines; persistent failure
  triggers identity-checked cleanup of this runtime. No automatic allocation,
  consent retry, training retry or relaunch. Save terminal/failure receipts.
- Kaggle: use [the consolidated launcher](kaggle_pkg/run_experiment.py).
  It appends a launch preregistration before its single push, pins source/status/
  outputs to that version, downloads paginated traces/grades/patches/test logs,
  preserves partial results and supports read-only resume.
- This launcher does **private experiments only**, per the user's explicit
  choice. It never submits to the leaderboard, commits, pushes Git, or allocates
  Colab. Kaggle platform limits are requested, not proof of actual GPU quota,
  hardware or spend. Inspect runtime receipts.

### Kaggle commands (PowerShell, repository root)

Offline validation can safely inspect V9 without launching it:

```powershell
python -m kaggle_pkg.run_experiment check --package kaggle_pkg\push_memory_v9
```

For the next **newly built, registered** package, one command covers the remote
workflow. Substitute its folder, unused output folder and explicit next remote
version. Do not copy V9 unchanged and call that a new experiment.

```powershell
python -m kaggle_pkg.run_experiment launch --package kaggle_pkg\<new-package> --output Outputs\<new-run> --expected-version <N> --accelerator NvidiaL4
```

This is deliberately not run by writing this specification. Build a package
using its own builder first; automatic selection/rebuilding of frozen experiment
revisions is unsafe. The launcher checks the registration, embedded task/arm
hashes when present and cell syntax, snapshots the exact three upload files,
checks the prior remote version is terminal, and records the resource request
before its one push. It requires an existing kernel; first-time kernel creation
is a separate deliberate operation. Final collection also appends its actual
summary and report hash to the experiment log; identical resumes do not repeat
that result entry.

After an interruption, never rerun `launch` for the same job:

```powershell
python -m kaggle_pkg.run_experiment resume --output Outputs\<new-run>
```

If the push response was lost, inspect Kaggle for the expected version, then
use `resume --output Outputs\<new-run> --recover-version <N>`. Source/privacy
verification must pass before monitoring that version. No fallback to "latest"
and no push retry. Another person's concurrent push is reported, not hidden.
Read-only transient failures get three attempts; authentication/permission
errors fail immediately.

Outputs include `receipt.json`, frozen `package`, version-verified remote
source, `results` with all paginated JSON/JSONL/log/patch/diff artifacts (not
weights), and `result_report.json`. The current result summarizer understands
the memory runner's `memory_summary.json`; an absent summary is an explicit
incomplete result, not a successful experiment.
Exit codes: 0 = platform COMPLETE and experiment `complete=true`; 2 = missing/
incomplete experiment summary; 3 = platform error/cancellation; 4 = local monitor
deadline, remote may still run. Other exceptions fail with a traceback and keep
the receipt. `--wait-seconds` controls local monitoring (default 7200s);
`registration.json`'s `notebook_seconds` is the separately requested platform
cap. Closing the terminal does not cancel Kaggle. Resume to collect results.

## 7. Implementation order and definition of done

1. Dataset generator/validators plus native-tokenizer receipts (CPU).
2. Backward-compatible trainer/data path and fresh-tag Colab job/launcher.
3. User-authorized compatibility/serving pilot, with gates above.
4. One curriculum training job, then sealed behavioral evaluation.
5. Separately preregistered repair A/B only if gates pass.

Done means a served adapter with verified behavior and persisted honest task
results, not merely a spec, adapter file, loss reduction or a running notebook.
No step authorizes the next GPU job automatically.
