# E4B evidence-to-edit LoRA: Kaggle notebook spec

**Status:** [runnable Kaggle seed-pilot notebook](train/kaggle_evidence_to_edit_pilot.ipynb) built with a frozen engineering registration. The [full-corpus training template](train/kaggle_evidence_to_edit.ipynb) remains gated on a larger verified independent corpus, full serving parity, and a separately registered pilot. Neither notebook changes the [p5 tool-use spec](LORA_TOOL_USE_SPEC.md) or live [repeat39 A/B](https://www.kaggle.com/code/comfyops/e4b-tool-lora-p5-repeat39/log?scriptVersionId=370902253).

**Current source correction:** The user approved broader public training
sources with independent evaluation. Mandatory
[reservation amendment v4](Outputs/independent-discovery-reservation-20261121-v1/effective-reservation-amendment-v4.json)
restores packaging, Humanize and Babel as provisional, unverified training
groups; benchmark membership alone is not an organizer-wide training ban.
Competition data-use restrictions, licensing, independent holdout separation
and all family gates still apply. The
[latest completed end-to-end CPU assessment](Outputs/repair-training-format-public-sources-v13/cpu-loss-assessment.json)
verified 41 provisional repair IDs and 37,390 target tokens, including the
previously quarantined packaging and Humanize cases. Semantic-family review,
including the potentially related packaging #1349 and #1360 cases, remains
open. The editable [PC launcher](train/run_cpu_dataset_replay.ps1) now targets
45 in v17, which has not been verified end to end.
Fully admitted train/validation/decision counts remain 0/0/0.
The isolated twelve-group exposure review remains bounded (nine negatives,
three unknowns); no group became eligible or sealed. Earlier statements below
describing v3 quarantine as current are historical. See the
[readiness plan](LORA_TRAINING_READINESS_PLAN.md) for remaining gates.

## Proposed priority: combined repair LoRA (historical development notes)

Earlier PC launchers prepared quarantined packaging #794 and humanize #206
development candidates. Their repeated baseline, native-core positive and
partial-negative issue checks and unchanged regressions pass. Humanize's
positive keeps the upstream behavioral change but excludes an unrelated
docstring edit; its generated source observation consequently differs from
the earlier version. Neither observation establishes an authentic serving
trajectory.

The pinned Transformers 5.13.1 diagnostic now measures the complete sequences
at 1,011 and 958 tokens with the two-tool development surface, and 3,826 and
3,777 with a static full-tool prompt proxy, respectively. These are not
production-serving requests and do not establish the 4,096-token serving
gate. The diagnostic recomputes and compares its result on resume. This
newer runtime supersedes the earlier lack-of-5.13.1 availability below, but
does not validate the older candidates or imply serving parity.

The launcher now requires the running Docker engine and a pinned local image.
The packaging #794 and humanize #206 batches run their new replay checks in
offline, non-root, read-only containers with dropped capabilities; input
workspace and oracle snapshots and the installed image dependencies are
checked. Once preparation has finished staging, an interrupted replay can
resume without publishing an incomplete candidate. An interruption before
staging finishes still requires a new output directory. Earlier launcher
stages still run on the host without enforced isolation. Containers do not
guarantee protection from kernel vulnerabilities or prove results against
deliberately hostile tests.

Humanize #169 and #173 are separate provisional subsecond-precision and
negative-duration families. Their repeated issue and unchanged-regression
matrices pass in the container, with recorded synthetic package-metadata
bootstraps. Their upstream source edits measure 1,648 and 2,100 tokens on the
two-tool development surface, and 4,467 and 4,915 on the static full-tool
proxy. Both proxy lengths exceed 4,096; do not truncate evidence or treat
either row as eligible. Actual serving parity, source independence and all
other corpus gates remain unresolved.

A second #169 development row preserves the entire recorded observation and
all pre-target messages while replacing only the unique observed behavioral
anchor. Native edit replay produces the upstream positive with its unrelated
docstring edit restored to the baseline. All six repeated offline container
checks pass. The emitted row measures 4,063 tokens on the static full-tool
proxy, only 33 below the cap; the proxy omits required serving context, so
this does not establish actual eligibility. It is an alternative in the
same family, not an additional family, and remains quarantined. The PC
launcher revalidates its replay and token receipts.

With the pinned harness prompt builder hypothetically supplied directly to
the fixer, #169 measures 4,283 tokens with testing enabled and 4,331 with
testing disabled; #173 measures 5,135 and 5,183. Packaging #794 measures
4,044 and 4,092, while humanize #206 measures 3,997 and 4,045. These
sensitivity checks omit budget, workspace tree, policy-required calls and
runtime transport. They are not captured serving requests or production
token bounds. All rows remain quarantined. The launcher recomputes these
diagnostics without dropping evidence.

The full-corpus audit and trainer now both encode with thinking enabled; the
pilot default is unchanged. The trainer source changed, so existing frozen
notebook source hashes must not be silently reused. The PC launcher chains
these checks but does not build a qualified corpus or start training. Its
local replay executes source without enforced filesystem or network
isolation. All dataset, independence, masking, serving and holdout gates
remain in force.

The PC replay launcher also prepares a quarantined Babel #1121 options
candidate. Its post-hoc first-match and empty-options assertions, unchanged
extraction tests, and unchanged mapping regression pass their repeated
baseline/positive/negative matrix. The separately replayed original upstream
issue test fails on the baseline but passes both the positive and the
incomplete negative, so it does not detect the empty-options defect. The
post-hoc assertion detects that negative but is not an independent oracle.
The source archive required hash-pinned Babel 2.18.0 generated locale data.
This remains development evidence, not an eligible training family; lineage,
overlap, independent oracle sufficiency, serving, masking, token and holdout
gates remain open.

The next candidate direction is one fresh E4B LoRA trained on a balanced
mixture of executable, independent real-repository repairs. The intended
behaviors are multi-file definition/caller coordination, near-miss and
edge-case completion, existing-contract preservation, recovery from actual
test or tool feedback, and deciding whether one file or several are needed.
This is a proposal, not a frozen registration or evidence that these skills
combine additively. It does not merge adapters.

The existing V1 single-edit dataset, trainer, and decision gate below are
unchanged. A multi-step mixture requires a separately specified and tested
protocol before it can train:

- **Policy conflict:** the frozen `G_startup` fixer prompt tells the agent
  to stop and reply `DONE:` immediately after a successful edit, even though
  another section says to bank multi-item fixes as they are located. A
  supervised next edit after successful edit feedback therefore conflicts
  with this policy. A user-approved
  [separate development variant](colab_fasteval/arms_gate_fix/G_multistep_development/sub_agents/prompts/fixer.md)
  permits necessary subsequent edits; the frozen baseline and competition
  harness are untouched. Isolate any policy-change effect from the LoRA
  effect before treating multi-step rows as eligible. Existing development
  histories still omit some required policy steps (including the anchor grep
  and status checks), so the variant does not make them serving-parity rows.
- Earlier `apply-as-you-go` prompting was already audited and rejected
  ([experiment log](GEMMA_EXPERIMENT_LOG.md#L9400)); it produced regressions
  on a historical case. Removing this specific stop-after-edit contradiction
  is not evidence that the revised policy or an adapter improves resolves.
  Compare policy-only against the unchanged policy and separately isolate
  adapter effects, with single-file controls.
- Split whole independent source groups before inspecting held-out answers.
  Keep the existing licensing, exclusions, overlap screening, family floors,
  sealed-holdout, full-surface, tokenizer and 4,096-token safeguards; do not
  count multiple steps or reworded variants as separate families.
- Replay each native tool call against the actual preceding workspace state,
  recording real observations and intermediate state hashes. A failed edit or
  test observation used for recovery must be genuine and available to the
  fixer at that point. Keep hidden oracle tests, gold diffs, answers and
  oracle outcomes out of model-facing prefixes; genuine tool responses from
  preceding actions may appear as they would during a real trajectory.
- Test complete trajectories against issue and independent regression checks,
  including plausible incomplete or contract-breaking alternatives. A partial
  intermediate edit is not itself required to solve the whole task. Establish
  source-only scope, stable behavior, schema, masking and no-truncation
  invariants for every supervised turn.
- Evaluate end-to-end verified resolves on untouched multi-file candidates
  and single-file regression controls, with paired base, existing-adapter and
  new-adapter runs. Gold patches touching multiple files do not establish that
  multiple files are required; document evidence and the limits of any
  single-file ablations rather than treating gold file count as proof.
- Freeze mixture proportions, cohort selection, comparisons, sample size,
  success thresholds, hardware, quota and total device-hour budget before
  any GPU launch. Communicate the decisions and estimated cost to the user;
  obtain any required approval before training. The one-edit pilot's costs,
  thresholds and results do not authorize or predict this new experiment.

The [multi-site metadata screen](Outputs/public-repair-hunk-screen-20261121-v1/report.json)
found 18 multi-hunk or multi-file leads among the existing 35 quarantined PRs;
this is not 18 qualifying families. The first
[Click two-hunk replay](Outputs/click-2935-multisite-development-20261121-v1/replay/assessment.json)
passes the selected issue and regression checks after both edits, but its
first edit alone also passes them. The existing
[chained regression](Outputs/click-2935-multisite-development-20261121-v1/chained-regression/assessment.json)
does not distinguish those states either. Two
[post-hoc chained-completion checks](Outputs/click-2935-multisite-development-20261121-v1/chain-contract/assessment.json)
fail on baseline and first-edit-only states and pass after both edits, twice
per state. These checks were authored after inspecting a differential, not
blinded or independently held out; they show that this specific partial edit
fails, not that no alternative one-edit fix could succeed.

The [development replay](Outputs/click-2935-multisite-development-20261121-v1/development-rows-v3/assessment.json)
has two linked decisions from one Click family. The first edit response and
second read are taken from the actual intermediate source state, with
source/test manifests, schema-validated calls, and
[structural continuity checks](train/multistep_replay_validation.py).
A [pinned tokenizer check](Outputs/click-2935-multisite-development-20261121-v1/development-rows-v3/token-assessment.json)
measured 511 and 992 full tokens for the two-tool development prefixes; their
final-turn prefixes are exact. These figures do not establish full startup
surface or serving equivalence. The local transport, exploratory instruction,
Windows paths, budget decorator, full workspace integrity, source
independence, overlap, corpus floors and holdout remain unverified. Do not
train on these rows. Earlier versions are superseded: `development-rows`
mislabels a partial source/test hash as a workspace hash, and v2 uses a
single-edit instruction that conflicts with the multi-step direction.

The [attrs two-file replay](Outputs/attrs-1328-multifile-development-20261121-v1/replay-py312/assessment.json)
uses its actual merge parent and Python 3.12. Baseline and both exact
single-file ablations fail upstream issue tests; the combined fix passes
those tests and ten selected unchanged regressions twice. The ablation
failures raise exceptions, not the named behavioral assertions required by
the current dataset gate; they do not prove all valid fixes need two files.
The [three linked development decisions](Outputs/attrs-1328-multifile-development-20261121-v1/development-rows-v1/assessment.json)
are one family, not three. Their local two-tool lengths are 806, 1,763
and 2,428 tokens.

A separate [local full-tree replay audit](Outputs/multistep-workspace-audit-20261121-v1/assessment.json)
reproduced both trajectories and their recorded reads and edits. Across all
five edits, only the targeted file changed, and each final tree matched its
saved development workspace. The individual manifests include file content,
modes, root configuration and empty directories; the original row receipts
remain partial source/test manifests. These snapshots are not atomic or a
security boundary and do not establish ACL, hard-link, alternate-stream,
sandbox or Linux parity.

A [static full-instruction/eight-tool proxy](Outputs/attrs-1328-multifile-development-20261121-v1/development-rows-v1/static-surface-token-diagnostic.json)
puts the Click rows at 2,963 and 3,444 tokens and attrs rows at 3,270,
4,227 and 4,892. It substitutes the problem into the frozen instruction
and uses reconstructed tool schemas, but does not reproduce the dynamic
harness user message or ADK request; it is not the actual serving-token
gate. The two over-cap proxy results are warnings, not permission to drop
tools, silently truncate evidence, or raise the 4,096-token cap.
The [development-variant proxy](Outputs/attrs-1328-multifile-development-20261121-v1/development-rows-v1/static-multistep-variant-token-diagnostic.json)
is likewise not a serving request; it yields 2,998/3,479 for Click and
3,305/4,262/4,927 for attrs. Only the fixer prompt differs from the frozen
baseline in that variant.

An [offline ADK declaration probe](Outputs/adk-schema-inspection-20261121-v1/declaration-assessment.json)
using pinned SWE-gemma and ADK wheels, an ADK-compatible LiteLLM and the local
harness schema patch found that all eight converted tool schemas differ from
the earlier static reconstruction. Seven tool descriptions are longer; for
example, `read_file` is 686 versus 58 characters. With those converted schemas,
the same [offline token proxy](Outputs/adk-schema-inspection-20261121-v1/adk-schema-token-proxy.json)
gives Click 3,630/4,111 and attrs 3,937/4,894/5,559 full tokens. Three of the
five rows now exceed 4,096, including the second Click row; all five estimates
increase by 632 tokens. These are still not actual serving requests: dynamic
user messages, runtime dependencies, and complete policy histories remain
unverified. Do not silently use the legacy static schemas as serving-equivalent
or prune tools or evidence to meet the cap.

The [Babel development replay](Outputs/babel-1126-multisite-development-20261121-v1/replay-r7/replay-results/assessment.json)
has two upstream issue checks that fail on the baseline and both partial fixes,
and pass after the complete fix; unchanged regressions pass. A separate
[Python 3.12 recheck](Outputs/babel-1126-multisite-development-20261121-v1/python312-audit-v1/assessment.json)
reproduces those results twice and preserves import provenance. It remains one
unqualified family, not a held-out evaluation or serving-parity demonstration.

The [packaging contract replay](Outputs/packaging-830-contract-development-20261122-v1/replay-v1/assessment.json)
checks two distinct error branches. Both exact partial fixes fail named
post-hoc behavioral assertions; the complete fix and unchanged regressions
pass twice. The upstream tests alone do not catch one of the partial fixes.
The [two linked development rows](Outputs/packaging-830-contract-development-20261122-v1/development-rows-v2/assessment.json)
are one family, with ADK-converted tool schemas and complete local tree
manifests. Their offline full-token proxies are 3,682 and 4,251. A
[single contiguous edit alternative](Outputs/packaging-830-contract-development-20261122-v1/single-edit-development-v1/assessment.json)
reproduces the same tested final tree and measures 3,798 tokens in the
[offline proxy](Outputs/packaging-830-contract-development-20261122-v1/single-edit-development-v1/adk-schema-token-proxy.json).
It is the same family, not a new one. None of these rows are training-ready:
the oracle is post-hoc, policy-required actions and dynamic harness context
are absent, and lineage, overlap and sealed-holdout gates remain open.
As a sensitivity check, a [hypothetical direct fixer prompt](Outputs/adk-schema-inspection-20261121-v1/harness-prompt-token-proxy.json)
built with the pinned harness prompt function puts the single-edit row at
4,016 tokens with testing enabled, or 4,064 with testing disabled. These
scenarios omit workspace layout, budget and policy-required calls; the actual
agent handoff is not captured, so neither count is a production bound or gate.

An [offline ADK read-history comparison](Outputs/adk-schema-inspection-20261121-v1/offline-read-history-token-comparison-v3.json)
captures the compiled fixer with a dummy model and a synthetic matched call ID.
The read arguments are semantically equal to the fixture and the response
content is byte-identical. Directly templating ADK's JSON-string arguments
instead of the fixture's object changes this prefix by four tokens; decoding
the string to an object produces exactly the fixture's token IDs. The
[earlier vLLM audit](GEMMA_EXPERIMENT_LOG.md#L11631) reports that its
`_postprocess_messages` decoded arguments before rendering, so the raw ADK
difference is not by itself evidence of a served mismatch. Reverify this in
the actual pinned serving build; it was not exercised by this probe. A separate
dummy call with no ID failed this local template because the reply had no
resolvable name; this is not evidence that real serving omits IDs.

The compiled variant enables thinking with a 4,096 thinking budget, but the
existing trainer and token proxies do not explicitly pass `enable_thinking`
to the chat template. For the captured single-edit example, enabling it adds
two tokens and changes the prefix; with JSON-object normalization the local
full sequence is 4,032 tokens, including 162 supervised tokens. This is still
an incomplete offline scenario, not a production gate. Future combined-repair
training must attest the actual served template options, normalized message
history, prior reasoning, token IDs and masking; do not silently modify the
registered baseline trainer or its existing frozen corpus.

## 1. Hypothesis and evidence

The later within-task analysis in the [experiment log](GEMMA_EXPERIMENT_LOG.md)
does not support the original inference that winners generally need more
edited files or larger patches on the swing tasks. Multi-site examples remain
one requested skill, not a proven dominant mechanism or a reason to neglect
single-file repairs. The same analysis associates first-edit location with
outcome, while the [swing dossier](Outputs/SWING_DOSSIER.md) identifies
right-file contract/regression misses and wrong-file attractors. These are
correlational, gold-file labels can be imperfect, and benchmark tasks and
their traces remain excluded from training and holdout. Use independent
examples to test localization, contract preservation and single-file
controls alongside multi-site coordination; do not infer mixture weights or
causal gains from these observations.

Given an issue and the current source, a fixer trained to emit native edits that satisfy the issue's behavioral contract should produce more test-passing repairs than either the unmodified E4B or p5. "Behavioral contract" means what must change, where it belongs, and which nearby behavior must stay unchanged.

- The frozen p5 curriculum supervised **zero `edit_file` or `write_file` targets in 2,048 training rows**. This experiment teaches the repair decision, not just what to do before or after an edit.
- In the 416-attempt startup-gate audit, 90 of 115 clean failures on task/arm groups that also passed retained a patch in a reference file; 59 of 115 came within 15 old-file lines of a reference hunk. Across the entire audit, 139 of 193 clean failures had a gate-accepted patch that was submitted. Proximity does not prove correct logic, and gate acceptance does not prove a resolve.
- Raw same-arm comparisons show the training target: `rich_3882` passed or failed based on one markup argument on the same line; `fastapi_9425` passed when it handled string `"None"` and failed when it checked literal `None`. These are motivating observations, **not training or holdout examples**.

Do not retrain the old localization or exact-anchor/stop-after-submit curriculum. Do not mix in p5 data, verifier supervision, a new prompt, larger context, or checkpoint-and-restore. Candidate preservation addresses a different failure and should be tested separately. The supplied repeat39 log confirms four L4s and both routing gates; `fastapi_14492` is an early p5 resolve paired with a base overflow, not a clean-grade comparison or an aggregate result. Do not select curriculum or thresholds from that partial run.

## 2. Dataset: execute the edit before it becomes a label

**V1 scope:** bounded, non-security Python bug fixes on original or license-compatible independent code. Start with one native edit per decision. Include issues where the right line is already visible as well as issues where the repair must be made at a different symbol or boundary than the symptom. Include omitted input cases, default/override semantics, state ownership or mutation, and caller-versus-definition distinctions. Do not use competition tasks (including the 129/39), their traces or patches, or near-duplicates. Public benchmark membership alone does not exclude an entire training repository; applicable competition restrictions, licensing, and independent evaluation-source separation still apply. Exclude credentials, private code, personal data, and security-sensitive tasks.

| Split | Minimum | Purpose |
|---|---:|---|
| Train | 80 distinct bug families | Supervise executable repairs. Train only on verified positives. |
| Validation | 20 distinct bug families | Check the data path and watch executable behavior and loss; no hyperparameter sweep. |
| Sealed decision holdout | 60 distinct bug families from at least 8 independent source groups | One prespecified primary decision per family; at least 30 with the relevant symbol visible and a verified same-location wrong edit. |

A family is one underlying issue or authored repair mechanism, not a renamed variant or paraphrase. Assign whole upstream repos, fork families, or authored source lineages to source groups, then split by group before generating rows. Keep related templates and near-duplicates together even if they came from different repositories. Record exact and normalized code/diff/text overlap checks and manually adjudicate borderline matches. Freeze exactly 60 primary holdout IDs, preserving the slice/group floors, before seeing any model outputs. Record family, source-group, and per-slice counts before GPU use; if the floors are not met, stop rather than inflate the count with variants.

For each retained decision, on fresh copies of the **same starting workspace**:

1. Establish that the issue test fails for the expected behavioral reason and that independent regressions pass. Collection failures, missing dependencies, flaky outcomes, and tool-error substitutes for a behavioral failure do not qualify. Re-run baseline, positive and negative checks to confirm stability.
2. Record an authentic `G_startup` fixer prefix ending immediately before the edit, with actual tool schemas, call IDs and responses. Evidence available at that point can include source reads, searches, and a real historical observation from that workspace. Do not include an oracle test, post-edit result, reference diff, answer hint, or synthetic tool output presented as observed.
3. Execute the proposed positive through native `edit_file`. Require a unique current anchor, source-only scoped changes, and passing issue and regression tests in a fresh test process. Reject no-ops, test modifications, and fixes that disable tests or suppress the reported behavior. Equivalent repairs can pass without matching the reference text.
4. Execute at least one plausible, schema-valid hard negative on the identical pre-edit state. Prioritize **right line, wrong contract**; also include wrong boundary and incomplete edge-case coverage. The negative must apply cleanly and fail a named issue or regression assertion, not merely fail parsing or anchoring. Attach the failure evidence to its receipt. Keep negatives out of v1 SFT targets and prompts; use them to validate the oracle and define diagnostic slices, not as multiple-choice cues.

**Input/receipt contract:** the prompt record has `id`, `family_id`, `source_group`, `split`, `slice_tags`, `workspace_sha256`, `messages`, `tools`, and provenance (`revision`, `license`, observation hashes). The train/validation label is a single next assistant turn with a native `edit_file` call. Oracle receipts hold baseline/positive/negative diffs, source hashes and test entrypoints, exit codes, and logs **outside** the model-facing record. The trainer must not mount sealed labels, oracle files, or the end-to-end cohort. Use isolated temporary workspaces, audited offline fixtures, bounded subprocesses, and no credentials. Keep a rejection ledger.

## 3. Training contract

- Start from **fresh** rank-8/alpha-4 q/v LoRA on the exact E4B QAT base used by repeat39, not from p5. Mount `google/gemma-4/Other/gemma-4-e4b-it-qat-w4a16-ct/2`; verify the registered packed checkpoint SHA256 `19d89d2a4b3e401a3eae75ec08ab112810421a036c91d8c8226b686be7fe0c5d`. Pin the tokenizer/template, pinned evaluator wheels, trainer, environment and native schemas. Reuse the [packed trainer](train/packed_memory_lora.py) and its text-only BF16 reconstruction/export path, but verify it on Kaggle. Require 42 q and 24 v modules (18 shared-KV layers); no accidental additional trainables.
- Use the exact `G_startup` fixer instructions/tool surface. Check parity with served requests on fixed probes. Verify that native rendering of the prompt is an exact token prefix of the labelled sequence. Apply loss only to the last assistant tool-call turn, including native closing tokens. Mask system/user/prior assistant/tool content, padding and all oracle fields. No sequence packing. Report token and rejection stats, including any skew by slice. Initial full training-sequence cap: **4,096 tokens**. Reject overlength rows; do not strip tools or truncate evidence to fit. Smoke-test at the upper length before approving the recipe.
- Starting recipe to lock before training: BF16 text stack with gradient checkpointing, LoRA dropout 0, batch 1, gradient accumulation 4, seed 42, AdamW (`lr=1e-5`, `weight_decay=0.01`, betas `0.9/0.999`, epsilon `1e-8`), gradient clip 1, no warmup or schedule. Normalize by supervised tokens across the accumulation window. **64 optimizer updates** for the first candidate; draw 256 rows in a seeded family-balanced order, recording exposure/repeats. Do not count repeats as additional families. The final step-64 export is the only promoted candidate from this run. No automatic sweep, extension, resume or warm-start from the engineering pilot.
- Block substantive training until the packed/reference fidelity and zero-initialized adapter gates in the [p5 spec](LORA_TOOL_USE_SPEC.md#4-blocking-engineering-gates-before-substantive-trainingevaluation) pass again. Separate disposable pilot: at most three updates; require finite loss, finite nonzero LoRA gradients, actual parameter changes and adapter-on/off logit effect. Export/reload must agree within the pinned tolerance, and vLLM must see correctly routed native calls through the real serving parser. Revalidate reload and routing on the final export. NLL, rank coverage, and successful loading are engineering checks, not repair results.

## 4. Decision gates

### A. Held-out repair choice, before any full-run spend

Serve **base, p5, and evidence-to-edit** with the same base build, fixer prefix, native parser, 32,768-token window, and fixed decode settings (temperature 0, up to 5,000 output tokens). Give each arm one generation per sealed decision. Apply the first response only if it is exactly one valid native `edit_file` call; no retries, answer choices, hinting, or rescoring a later patch. Run the hidden issue and regression tests from the same starting snapshot. Disallow test edits or unexpected source scope. A pass requires the edit to apply and both test suites to pass.

- Primary comparison: new adapter vs base, paired on the **60** decisions. Advance only with **at least 6 net additional passing repairs**, a one-sided paired source-group sign-flip p-value **<= 0.05**, and a positive net delta on the prespecified same-location slice. Compute the test by flipping all paired differences in each source group together; use exact enumeration through 16 groups, otherwise 10,000 seeded draws with a plus-one correction. Report wins, losses, ties, rates and source-group deltas. Compare to p5 on the same pairs as a secondary check; if the new adapter ties or trails p5, hold promotion. This compares two frozen adapters; it does not isolate a training-data effect from differences in their recipes.
- Classify wrong location, wrong behavior after an applied edit, malformed/non-edit output, and evaluator/routing failures separately. Malformed or non-edit output is a model non-pass under this one-turn protocol; an unstarted or invalid evaluator row is not a clean failure. Missing pairs or routing/fixture failures make the promotion decision incomplete. Report both the same-location slice and the boundary-choice slice. Do not replace dropped examples after opening the holdout or reuse it for tuning.

### B. 32K end-to-end confirmation, only after A passes and a new preregistration

Use an untouched, non-security cohort independent of training, validation and gate A. Proposed first run: **24 tasks x 4 paired rounds** (96 pairs); freeze task IDs, independently identified easy controls, round order, costs and stop criteria before launch. Give both arms the original issue, not the decision prefix. Hold `G_startup`, base verifier, sampling, concurrency, tools, task limits, and 32,768-token window fixed; change only the fixer adapter. Use a contemporaneous base. A decision test against p5 or an earlier repeat39 result is not a live end-to-end comparison against p5; preregister that comparison separately if needed for deployment.

Count **verified resolves**: completed evaluator, `resolved=true`, test exit 0 with saved log, correct routing, and no row/result/trace error. Proposed go/no-go: all 96 pairs attempted and completed without global interruption or routing violations, **at least 4 net extra verified resolves**, one-sided task-cluster sign-flip p-value **<= 0.05** with the same exact/seeded procedure, and no net loss on the preregistered easy controls. Report per-task and per-round retention, clean-grade discordance, and separately report collection errors, overflows, timeouts, tool calls, elapsed time, and quota usage. Do not interpret a null as equivalence, or a positive local result as a leaderboard forecast. Keep repeat39 as a separate p5 diagnostic, not a training source or substitute control.

## 5. Kaggle notebook build and run boundaries

Build a **new private, internet-off notebook**, not a new version of repeat39. Use one small top-level mode (`preflight`, `pilot`, `train`, or `decision_eval`) and a frozen manifest; default to `preflight`. Reuse tested trainer/serving helpers rather than embedding a second implementation. The training and decision-eval modes run as separate notebook jobs with separate input mounts, so the oracle cannot reach the trainer. Only stage non-sensitive, approved, license-compatible inputs on Kaggle.

| Notebook section | Blocking check or output |
|---|---|
| 1. Preflight | Verify private versioned mounts and hashes for allowed data, model, tools, wheelhouse, trainer and notebook. Validate schemas, samples, split isolation, masks and native lengths on CPU. Fail before model load if any input is missing or unpinned; no Hugging Face fallback. |
| 2. Runtime receipt | Log actual GPU count/type/VRAM, package versions, start quota and cap. Check budget with duration `.total_seconds()`, not the SDK duration string. Smoke-test peak VRAM and seconds per update at the upper length, then forecast the full job from measured timings including startup, checks and export. |
| 3. Selected job | Pilot and training are explicit and capped. Pin the allocated devices; don't infer allocation or billing from `CUDA_VISIBLE_DEVICES`. For decision eval, run the router/parser probes, save each paired outcome incrementally, and stop on deadline or incompatible input. |
| 4. Collection | Write immutable run outputs: `registration.json`, `runtime.json`, `data_audit.json`, `fidelity.json`, `training_metrics.jsonl`, `outcome.json`, and hashed PEFT export for training; `decision_results.jsonl`, `decision_summary.json`, and scrubbed test receipts for eval. Include partial/failure status on early exit. Verify collected hashes and stop helper processes. No competition submission artifact. |

Target **one L4** for pilot/training. Planning ceilings, not reservations or observed costs: **30 minutes / 0.5 device-hours for the pilot**, **2 hours / 2 device-hours for training**, including setup and export. If the Kaggle launch option allocates four L4s even when only one is used, do not launch under the one-L4 cap: account for all four and get a new approved cap. Estimate decision/end-to-end budgets separately from measured serving and test timings. Before any GPU launch, record fresh quota, concurrent reservations, actual requested accelerator, wall/device-hour caps and any pay-to-scale exposure. If the pilot does not fit memory or budget, stop and revise the preregistration; do not silently shrink evidence or switch model paths.

**Build order:** CPU fixtures and replay receipts -> masked dataset audit -> local notebook build and input-hash validation -> preregister disposable Kaggle pilot -> approve a separately frozen training launch -> collect and grade the sealed decision holdout -> decide on the end-to-end run. Preserve existing notebook versions and artifacts. No Colab/Drive consent, automatic relaunch, or leaderboard submission is part of this spec.

### Local notebook and registration

If running the template prints `BLOCKED: no frozen registration`, it did not
run a preflight or allocate training work. There is no registration to supply
until the corpus and receipts exist. The five original seed fixture families
can be replayed locally with the cached edit-core wheel:

```powershell
python -m train.evidence_to_edit_replay --wheels <cached-wheel-directory>
```

The replay executes the actual edit core and checks that the baseline and
plausible wrong edit fail a named issue assertion while the intended edit
passes the issue and regression checks. These are seed fixtures, not a
training corpus or full serving-surface replay. They cannot unlock the notebook.

### PC prepared-replay batch

From the repository root, run `.\train\run_cpu_dataset_replay.ps1` in
PowerShell. Its settings specify the Python 3.12 environment, manifest, run
tag and worker count. It runs the prepared baseline, positive and negative
workspaces twice per family, in parallel, checking pinned inputs, named
assertion failures, regressions, import origins, unchanged copied workspaces
and matching repeated outcomes. Results and attempts are retained under
`Outputs\cpu-replay-<run-tag>`. Running the same command again automatically
resumes: it validates existing receipts and retries incomplete tasks. If inputs
or runner code change, choose a new run tag; a leftover `run.lock` after an
interruption requires investigating the original process before removing it.

The supplied batches cover five prepared *provisional development* families.
It also prepares or verifies a separate Babel #1428 development candidate
using an isolated Python environment and pinned local inputs. This candidate
uses the native edit core and reader, and has two upstream issue assertions,
an incomplete-edit negative, and a pre-existing catalog round-trip regression
tested twice. The original issue contains a proposed fix, so the development
prefix uses a problem-only description. The Git archive omitted generated
locale data; the replay uses recorded files from the verified Babel 2.18.0
wheel and does not establish exact source-build data parity.
The launcher also prepares or verifies humanize #479 with a pinned parent,
native-core positive and incomplete negative. An authored post-hoc assertion
converts the upstream overflow into a named failure, and unchanged time
regressions pass twice. A clearly marked generated-version bootstrap is
necessary because the source archive omits the package's build-generated
version module; this does not establish release-build parity.

The launcher does not discover new issues, independently adjudicate labels,
prove lineage or source-group independence, replay the full native harness,
establish serving parity, or satisfy the corpus and sealed holdout gates.
Passing it does **not** make a dataset training-ready. Tests
execute local code; offline settings are not enforced network isolation or a
security sandbox. The script does not use a GPU or start training.

An additional original near-miss development batch can be replayed with
`python -m train.build_repair_near_miss_data --wheelhouse <cached-wheel-directory> --out <new-output-directory>`.
It verifies baseline, positive and negative edits twice with pinned read/edit
implementations, including wrong-boundary negatives. Its single authoring
lineage, provisional split, unverified tokenizer/surface parity and lack of
an independent holdout mean it is **not training-ready**. Benchmark traces
informed the failure categories, but their source and tests are not labels.

The real-source development follow-up is recorded in
`Outputs\real-source-provenance-native-20261121-v1` and its context-only
successor `Outputs\real-source-native-context-20261121-v1`. In-process pytest
import receipts cover baseline and upstream snapshots of attrs, pluggy and
Click. Attrs and Click additionally have two-repetition baseline, positive
and negative native-core replays with unchanged tests; the successor adds
source context without repeating those tests. Full upstream license notices
and hashed source/test manifests accompany the receipts. Click's single edit
spans 178 lines; **neither example has a verified 4,096-token length**.
`Outputs\real-source-archive-integrity-20261121-v1.json` also verifies each
extracted snapshot against every archive file and the staged test replacement.
Pluggy is provenance-only because the inspected upstream fix touches two
source files. These are development examples, not sealed or independently
validated data. The local read-copy transport and isolated edit core do not
establish full harness or serving parity. Benchmark overlap remains unchecked.
The reproducible CPU helpers are `train\real_source_development_gate.py` and
`train\real_source_context_from_replay.py`; both refuse existing output paths
and require the frozen, hash-verified wheel files. Archive integrity can be
checked separately with `train\verify_real_source_archives.py`.

The bounded packaging #1531 and dateutil #1583 follow-up is in
`Outputs\real-source-extension-20261121-v1`; its context-only successor is
`Outputs\real-source-extension-context-20261121-v1`. From verified parent
archives and the existing fixed-test oracle, both native-core positives pass
their issue and regressions twice, and both native-core negatives fail the
named issue twice while regressions pass. Packaging's upstream issue fails
with `InvalidRequirement`, not an assertion; a separate authored behavioral
assertion additionally fails on its baseline and negative and passes on its
positive, twice each. The 22 new test-process logs include in-process import
receipts; earlier upstream gates were not rerun. License and author notices
are preserved. `train\real_source_extension.py` and
`train\real_source_extension_context.py` reproduce these steps using a new
output path.

The four pinned E4B tokenizer assets were found locally and hash verified.
`Outputs\real-source-token-feasibility-20261121-v1` records that the available
Transformers 4.57.6 could not load their metadata unchanged. The explicitly
qualified legacy-metadata diagnostic in
`Outputs\real-source-token-feasibility-20261121-v2` matched all 32 earlier
reference prefix/total **lengths**, not token IDs, and measured full sequences
of attrs 674, Click 5,683, packaging 729 and dateutil 1,355 tokens. The
registered Transformers 5.13.1 runtime was not locally found; therefore the
4,096-token gate remains **unverified**, particularly for Click, and these
numbers do not establish full tokenizer or serving parity.
`train\real_source_token_feasibility.py` records the offline diagnostic and
refuses an existing output path.

Use the **seed-pilot notebook** for the runnable engineering check. It embeds its
registration, fixture definitions, replay results and the two supplemental wheels
missing from the public Kaggle wheelhouse. Attach the exact model and public
wheelhouse, set a private internet-off **one L4** session, then Run All. It uses
a two-tool fixture surface, trains three steps, saves each step's native
checkpoint, and writes mapped adapter hashes and numerical gate outcomes. Its
output cannot unlock the full-corpus training template.

For Colab use [the separate user-run Colab pilot](train/colab_evidence_to_edit_pilot.ipynb).
It takes the same cached E4B model, edit wheel and p5 environment from Drive,
requires one L4 with a displayed rate at most 2 CU/h, and is capped at
3,780 seconds from its launch cell (2.1 CU at the registered ceiling).
The user handles consent in the notebook and disconnects after collection.
It saves checkpoints and receipts to its own Drive output without touching
p5 or the Kaggle notebook.

The checked-in-style notebook is the inactive `preflight` template. Generate a
new file for a frozen job with [the builder](train/build_evidence_to_edit_notebook.py);
the builder does not touch Kaggle. Use `--print-source-hashes` to populate
`source_files`, then build with `--mode`, `--registration` (local JSON),
`--mounted-registration` (absolute Kaggle input path), and `--out` (new path).
Record the resulting notebook hash in the launch preregistration. Set Kaggle
privacy, Internet-off, accelerator, and platform timeout separately.

The registration pins `mode`, `run_tag`, `max_seconds`, `source_files`,
`corpus`, `corpus_files`, `base_files`, `wheelhouse`, `requirements`,
`requirements_sha256`, and `packages`. Mount exactly the data rows,
`surface.json` (`system_message` and `tools`), and `data_attestation.json`
in the corpus directory. Record SHA256s for the rows and surface inside the
attestation and checks for provenance, replay, leakage, and serving parity;
the notebook verifies the frozen attestation but does not rerun the replay
or infer independence from filenames. Use a hash-locked Linux wheelhouse
including Torch and transitive dependencies.

GPU jobs additionally require `allocated_device_count`,
`unreserved_gpu_hours`, and `launch_approved` in the frozen registration.
The pilot tests a full accumulation window at the corpus's longest training
row (at least 90% of the sequence cap). Its numerical result is not a
serving check. `train` also needs the pinned pilot outcome and separate
vLLM parser/effect/routing receipt (`pilot_receipt`, `pilot_serving_receipt`,
and their `_sha256` fields); both must bind the same pilot adapter and the
training pins must match. The final adapter is marked as needing a serving
probe. Sealed decision evaluation is a separate job, not part of this
training notebook. Trainer metrics and fidelity receipts are kept under the
job's `training` directory; the run-level outcome records the adapter hashes.

### Development retention amendment: complete native histories

The user has permitted longer sequences. The PC preparation launcher now
retains complete curated CPU development histories up to **18,000 tokens**,
without padding shorter rows. This is not an amendment to the frozen 4,096
training registration, not an 18K GPU launch approval, and not proof of
upper-length memory feasibility. Choose the eventual training cap from the
qualified corpus, validate its upper-length workload, and freeze a new
registration before training.

The corrected native captures include the frozen fixer policy and eight
tool schemas, actual harness user prompt/workspace tree, budget decorators,
native reads, anchor checks and status responses. Native positives reproduce
the repeated-test positive workspaces. Their saved normalized full lengths
are 4,618 (packaging #794), 4,476 (humanize #206), 4,705 (humanize #169 preserved
alternative), and 6,251 (humanize #173). The raw ADK argument representations
measure 4,633, 4,482, 4,711 and 6,257 respectively. Alternate edits and new
observations are the same families, not new admission counts.

A preceding #173 multiline-grep observation was silently clipped from 21,089
characters to the native 5,000-character limit. That capture cannot establish
complete evidence retention. The worker now checks actual pre-clipping stream
lengths, rejects clipping and records stream hashes outside the model-facing
history. Focused single-pattern anchor calls are new observations, not
rewritten historical messages. Original evidence and receipts remain intact.

The PC launcher also screens these exact families against pinned local
benchmark/code/text comparisons and revision notice receipts, rather than
inheriting older candidate clearances. Zero bounded matches do not establish
broader source genealogy or benchmark independence. No source group is marked
eligible or sealed by this screen.

These are curated CPU ADK captures, not sampled model trajectories or actual
pinned vLLM requests. JSON argument decoding/tool-response-name normalization
is explicit; live parser parity, real-model fidelity, source/oracle qualification
and the 80/20/60 corpus/split floors remain open. The old static
`surface["system_message"]` equality rule also needs an explicitly registered
task-specific design before these frozen-policy histories can be admitted.
See [the readiness plan](LORA_TRAINING_READINESS_PLAN.md).

### CPU task-specific surface and sliced-loss development contract

`train/audit_repair_training_format.py` prepares the versioned
`task-specific-frozen-fixer-surface-v1` projection with the pinned tokenizer,
then executes the existing trainer's nested loss on CPU in a separate Torch
runtime. Only the loss function's CUDA device literal is changed. Summed loss
and direct hidden-state gradients match full next-token cross entropy with
ignored prefix labels; the actual accumulation helpers pass token-normalized
windows and the final partial window. This is sliced-loss validation, not a
collator test.

The six historical development captures passed with 1,585 target tokens.
After whole-lineage quarantine, the earlier two packaging captures passed with
510 targets in `Outputs/repair-training-format-development-20261123-v4`.
The preceding thirteen packaging/dateutil repairs passed with 2,516 targets in
`Outputs/repair-training-format-development-20261123-v5`, including the final
partial accumulation window. Completed resume preserves 63 protected receipt
hashes; all complete histories exceed 4,096 and fit the 18K CPU ceiling
without padding. The historical sixteen-repair result is in
`Outputs/repair-training-format-development-20261124-v1`, with 11,436 targets
in windows of 801, 845, 4,594 and 5,196. Packaging #1199/#1360/#1492 add
complete histories of 5,812 / 11,291 / 11,616 tokens and targets of
390 / 4,054 / 4,476; both captured budgets pass. The first expanded chain
resumed thirteen repairs and freshly produced three in 889.9 seconds,
preserving all 63 historical protected hashes. These are CPU measurements,
not admitted-family counts or fresh-corpus qualification throughput. Full
completed resume took 386.3 seconds and preserved all 78 protected result
hashes in the new verification receipt.
The synthetic states and mapped 17-symbol vocabulary certify indexing and
normalization only. No Gemma weights, attention behavior, GPU feasibility,
live parser fidelity or independent-source admission is certified.
Existing static-system wrappers, registrations and attached notebooks are
unchanged; explicitly register and implement the new surface before training.
More precisely, the frozen `kaggle_evidence_to_edit.py` data wrapper requires
`surface["system_message"]` and CAP 4096. The underlying unchanged
`packed_memory_lora.train` accepts prevalidated `(rows, audit, ordered_ids)`
through `args.edit_prepared`, which is already used by the existing wrappers.
A new registered task-specific wrapper can reuse that engine; a copied or
silently modified training loop is not required.

The metadata bootstrap now recognizes genuine imported module aliases
through AST inspection. Historical preparation validates hash-pinned archived
producer source, identical non-builder pins and unchanged original receipts,
and writes a separate current validation receipt. It never rewrites an old
generation signature. Current source reservations are checked before any
historical resume, so archived producers cannot override quarantine.
Historical capture and tokenizer audits likewise require hash-pinned original
producer archives and unchanged remaining evidence. Legacy length audits are
recomputed, additionally checked against the captured completion budget and
given separate validation receipts; their original reports are not rewritten.

Long source spans now use complete contiguous native reads of at most 150
lines, with no trailing empty read beyond EOF. A focused grep avoids echoing
the entire long anchor; all source evidence remains in the read responses.
The native clipping checks remain unchanged. The auditor rejects either a
full-sequence overflow or a target exceeding the actual request's
`max_completion_tokens`, and the CLI fails explicitly after saving rejection
evidence. The 18K retention setting does not amend the frozen 5,000 completion
budget. Packaging #712 fits 18K but needs 6,147 target tokens and is deferred.
#1327's native edit diff is explicitly truncated and is also deferred; neither
was in that historical sixteen-repair corpus. Forty-seven focused tests and two
CPU-format tests pass; Pylance signature/syntax checks timed out.

Pure insertions now acquire a unique native replacement anchor from unchanged
adjacent source context; they do not emit an empty `old_string`. Existing
non-insertion spans and native observation/clipping limits are unchanged.
Revision notices, fixed test helpers and author attribution remain outside
the model-facing examples where applicable. These development changes do
not admit source groups, seal decisions or change the registered trainer.

The current post-quarantine
[three-repair CPU result](Outputs/repair-training-format-development-20261124-v4/cpu-loss-assessment.json)
contains dateutil #1583 (4,865 full / 134 target tokens) and Suor/funcy#177
(4,879 full / 115 target tokens), plus ianare/exif-py#215 (4,911 full / 62
target tokens). Both captured budgets, full native histories,
target-only loss and the final token-normalized accumulation window pass.
The [single PC launcher](train/run_cpu_dataset_replay.ps1) revalidated this
cohort in 297.720 seconds; this is not fresh-family admission throughput.

Batch recipes may explicitly select `source_root=[]` for root packages;
omitting it preserves the `src` default. Genuine upstream test dependencies
can use `runtime_dependencies` with a repository-relative `path`, complete
directory `sha256` and individually pinned `input_files`. The runtime is
outside the model-facing source tree and mounted read-only for issue and
regression checks. Unpinned files, changed snapshots and edited-package
shadowing fail. Funcy's actual `whatever==0.7` BSD-3-Clause wheel is hash-locked
and retains its license; no test import was removed, no replacement helper
was fabricated, and the frozen image/shared dependency inventory is unchanged.
Historical container resume verifies the archived original runner and all
other original pins, then writes a separate validation receipt. Current
source authorization still runs before historical receipt reuse.
