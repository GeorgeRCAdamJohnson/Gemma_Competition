# Repair-LoRA training readiness plan

## Goal and stopping condition

Deliver a frozen, audited repair-training package, not another replay-only
milestone. Keep the existing 80 training / 20 validation / 60 sealed decision
family floors and source-group isolation. The user has permitted increasing
sequence length: retain complete CPU development examples up to 18,000
tokens, without padding. This is not an 18K GPU training approval. Select
and validate the training cap from actual corpus lengths, upper-length
memory/timing checks and a separately frozen registration. Existing 4,096
training jobs remain unchanged. Repeated rows and alternate edits never
increase family counts.

CPU preparation is authorized. GPU probes, pilot and training require their
own communicated hardware, quota, cost and approval. Do not modify existing
registered notebooks or the competition harness.

The user confirmed roughly 140 Colab compute units and nearly a full Kaggle
GPU allowance, and approved one bounded Colab L4 feasibility probe while
retaining the strict 80/20/60 dataset path. The earlier E4B repair pilot
already completed three updates on an L4; the remaining question is the new
dataset's longer sequences, not basic L4 training availability.

The inspect-first [synthetic length probe v2](train/colab_repair_length_probe_v2.ipynb)
uses the longest individually audited development geometry so far: 12,015
total tokens, including 4,668 supervised tokens. It uses no dataset rows, optimizer updates or
submission. It is limited to one L4, 3,780 seconds and an estimated 2.1
compute units at the maximum permitted rate, excluding Colab allocation and
idle billing. A successful result would establish only that synthetic
forward/backward shape, not corpus qualification or serving parity. The
notebook's inspect mode and numerical loss tests passed locally. The approved
L4 run failed with CUDA out-of-memory in the frozen loss's logits soft-capping
expression, before backward propagation. It requested 4.56 GiB with 1.51 GiB
free; the receipt estimates 0.368 CU for 662 seconds at the entered rate,
excluding separately billed allocation and idle time. No optimizer update
occurred. This geometry is not feasible with the tested configuration; a
different memory strategy would require separate validation and GPU approval.
The preserved run is `MyDrive/gemma_fasteval/lora_runs/e4b-repair-length-probe-v2`.

The separately versioned [v3 probe](train/colab_repair_length_probe_v3.ipynb)
passed synthetic forward/backward on an NVIDIA L4 at the same 12,015-total /
4,668-target geometry using `checkpointed-target-chunks-v1` with 512-token
chunks. Forward/backward took 28.09 seconds and peak PyTorch CUDA allocation
was 20.09 GiB. It performed zero optimizer updates. The Drive
`probe_result.json` SHA256 is
`7c01849aa82ba0518afd2697bae164bbbe8d250985e95381730103893cdadb3f`;
`outcome.json` records 620.16 seconds and approximately 0.3445 CU at the
entered 2 CU/hour rate, excluding allocation and idle charges. Runtime
disconnection has not been verified. This result is evidence only for that
synthetic shape and loss implementation; it does not validate optimizer
steps, full training, all other lengths, serving, or dataset qualification.
The frozen trainer and existing registrations remain unchanged.

The inspect-first [v4 optimizer probe](train/colab_repair_length_probe_v4.ipynb)
is built from the current pinned sources and its focused CPU tests pass,
including an AdamW update comparison. It has not been run on an L4; even a
successful single synthetic update would not validate a normal accumulation
window, the complete corpus, or serving.

The [v20 geometry comparison](Outputs/repair-training-format-public-sources-v20/l4-v3-geometry-comparison-v1.json)
shows that none of the 48 provisional rows exceed the v3 total or target
count, while two have longer prefixes (7,414 and 7,391 versus 7,347).
These comparisons do not prove any real row or optimizer step fits.

The separately built [v5 synthetic probe](train/colab_repair_length_probe_v5.ipynb)
targets the current selected maximum of 12,025 full / 7,357 prefix / 4,668
target tokens and performs one disposable optimizer update if separately
approved and run. It does not use candidate rows, and its default inspect mode
does not launch GPU work. Its focused CPU tests pass.
Another selected record has a longer 7,430-token prefix. A v5 pass alone would
not validate that shape, a four-example accumulation window, training or serving.
The user separately approved one user-run v5 probe under the displayed
[budget and geometry](Outputs/colab-exact-length-probe-20261125-v5/approval.json).
The [user-pasted result](Outputs/colab-exact-length-probe-20261125-v5/user-output-assessment.json)
reports that the synthetic single-update probe passed at the specified
geometry, with 21,574,748,160 peak allocated CUDA bytes and a 28.53-second
forward/backward/update. Drive receipts and runtime disconnection have not
been independently verified. This does not authorize dataset training or
validate the full accumulation window, other geometries or serving.

The [v10 aggregate](Outputs/repair-training-format-public-sources-v10/cpu-loss-assessment.json)
passed for 33 provisional IDs and 28,798 supervised tokens. Packaging #1306 and
Suor/funcy#182, Suor/funcy#191, Suor/funcy#200, Suor/funcy#203 and Suor/funcy#209 have
separately passed preparation, native capture and token-budget audits; the
39-ID v11 aggregate passed end to end with 36,814 supervised tokens. None
is admitted. The missing
`tomli_w` test dependency was pinned in a private read-only directory, and
the original interrupted and failed replay receipts remain preserved. None
has been admitted.

An [incremental CPU-format assessment](Outputs/repair-training-format-public-sources-v11-incremental-v1/cpu-loss-assessment.json)
also passed for 38 provisional IDs and 36,550 supervised tokens. It reused
individually replayed and captured histories and is not an end-to-end v11
launcher verification; the thirty-ninth candidate is not in this assessment.
The completed [v11 CPU assessment](Outputs/repair-training-format-public-sources-v11/cpu-loss-assessment.json)
and [source screen](Outputs/repair-prepared-source-screen-public-sources-v11/assessment.json)
still report no training readiness and zero qualified families.

python-babel/babel#1414 also passed preparation, native capture and token
audits. Its upstream oracle checks generated text, so a separate
[bounded JavaScript behavior check](Outputs/repair-babel-1414-js-behavior-v1/assessment.json)
also executes the generated rule on negative and fractional inputs. The
baseline and deliberately incomplete negative fail that check while the
positive passes. It remains provisional. The
[41-ID v13 aggregate](Outputs/repair-training-format-public-sources-v13/cpu-loss-assessment.json)
passed end to end with 37,390 supervised tokens; its
[source screen](Outputs/repair-prepared-source-screen-public-sources-v13/assessment.json)
reports zero qualified families. The editable launcher now targets 45 IDs in
v17, not yet verified end to end.

dateutil/dateutil#1655 also passed six preparation and six capture-stage
replay tasks. Its [native token audit](Outputs/repair-dateutil-1655-public-sources-history-v1/token-audit-18000-v1/assessment.json)
reports 5,351 total / 239 target tokens, within the CPU retention and
completion limits but above the existing 4,096-token training cap. Its source
and family remain provisional.

Suor/funcy#207 passed six preparation and six capture-stage replay tasks.
Its [native token audit](Outputs/repair-funcy-207-public-sources-history-v1/token-audit-18000-v1/assessment.json)
reports 4,884 total / 142 target tokens, within the CPU limits but above the
existing 4,096-token training cap. Its source and family remain provisional.

Suor/funcy#186 passed six preparation and six capture-stage replay tasks.
Its [native token audit](Outputs/repair-funcy-186-public-sources-history-v1/token-audit-18000-v1/assessment.json)
reports 4,687 total / 51 target tokens, within the CPU limits but above the
existing 4,096-token training cap. Its source and family remain provisional.

python-babel/babel#1409 passed six preparation and six capture-stage replay
tasks. Its [native token audit](Outputs/repair-babel-1409-public-sources-history-v1/token-audit-18000-v1/assessment.json)
reports 5,338 total / 124 target tokens, within the CPU limits but above the
existing 4,096-token training cap. Its source and family remain provisional.

python-humanize/humanize#354 passed six preparation and six capture-stage
replay tasks. Its [native token audit](Outputs/repair-humanize-354-public-sources-history-v1/token-audit-18000-v1/assessment.json)
reports 4,955 total / 214 target tokens, within the CPU limits but above the
existing 4,096-token training cap. Its source and family remain provisional.

The pinned dateutil revisions declare BSD-3-Clause in their project metadata.
Their LICENSE also describes later dual-licensed contributions, and their
project metadata requires both LICENSE and AUTHORS.md as license files. Final
attribution must retain both; this inspection does not clear either family.

The [revision-pinned evaluation metadata check](Outputs/evaluation-source-revision-check-20261124-v1/assessment.json)
returns zero exact-name hits for all twelve prospective validation and
decision repositories in one public benchmark revision, without fetching
answer rows. This resolves the missing revision pin only: aliases, prior
exposure, licensing, lineage and semantic overlap remain open, and no
evaluation group is eligible or sealed.

[Repository metadata](Outputs/evaluation-repository-revision-metadata-20261124-v1/assessment.json)
also pins default-branch revisions for those twelve groups: all twelve report
nonfork status. [Root license-notice hashes](Outputs/evaluation-revision-license-notices-20261124-v1/assessment.json)
were verified against Git blob IDs for eleven groups; a
[supplementary check](Outputs/evaluation-revision-license-notices-20261124-v2/assessment.json)
verified the twelfth group's differently named `MIT-LICENSE`. Default-branch
license metadata is not candidate-revision clearance, and nonfork status
does not establish lineage independence.

A [known-alias split check](Outputs/training-evaluation-alias-separation-20261124-v1/assessment.json)
found no exact alias collisions between the five represented training groups
and twelve prospective evaluation groups, or across prospective evaluation
splits. Unknown aliases, vendoring and semantic overlap remain unverified.
The [v20 update](Outputs/repair-training-format-public-sources-v20/alias-separation-v2.json)
checks all 48 provisional IDs and seven represented training groups against
four validation and eight decision groups, with no known exact-alias
collisions. Its [auditor](train/audit_evaluation_source_reservation.py)
also rejects incompatible or excluded reservations and a changed v4
reservation hash. This remains metadata-only; no evaluation answers were
read and no group is thereby eligible or sealed.

The [Funcy #177 candidate review](Outputs/funcy-177-train-source-semantic-oracle-v1/assessment.json)
compares it with all seven other v20 Funcy candidates and records its
preparation and native-capture replay evidence. A
[revision-pinned metadata check](Outputs/training-source-benchmark-revision-20261124-v2/assessment.json)
found zero exact-name test rows for Funcy, Cerberus and EXIF in the checked
benchmark revision without retrieving answers. These are bounded source and
semantic checks, not broader genealogy clearance or family admission.

A [pinned evaluation-tree metadata check](Outputs/evaluation-tree-lineage-metadata-20261124-v1/assessment.json)
found no exact normalized path-component matches for the compared group
names in the twelve complete default-branch trees. It fetched no file
contents or holdout answers. This limited check misses other names, filename
stems and vendoring and does not establish independent lineage.

A [merged-PR count receipt](Outputs/evaluation-merged-pr-counts-20261124-v1/assessment.json)
shows at least 22 merged PRs in each prospective evaluation repository. These
are live metadata counts, not qualified repairs, and provide no evidence
about oracle quality, independent families or the same-location requirement.

A [Git-blob comparison](Outputs/training-evaluation-git-blob-separation-20261124-v1/assessment.json)
found no exact matches between Python files of at least 1,024 bytes from
40 provisional training IDs and the twelve pinned evaluation trees, or across
those evaluation repositories. It fetched tree metadata only. Smaller or
edited copies, other languages, lineage and candidate revisions remain open.

The separately versioned [task-specific corpus audit](train/audit_task_specific_corpus.py)
checks train/validation schemas, rendered task prompts, split separation,
distinct family-ID floors, and full-sequence and completion-token limits.
It always reports `training_ready: false`; distinct IDs are not proof of
independent families. It does not prepare sealed decisions, verify source
eligibility, establish serving parity, or launch training.

Initial same-surface family review found that packaging #1349 and #1360 both
repair the `None` versus explicitly empty iterable distinction in different
callers; treat them as one mechanism until final adjudication. Humanize #41
and #87 affect the same formatter but address negative-sign handling and unit
rollover, respectively. Humanize #206 and #240 affect the same byte formatter
but address large-integer precision and fractional-byte display, respectively.
Humanize #169 and #173 concern fractional seconds and negative-delta
magnitudes. Packaging #1246 and #1310 both touch marker normalization, but
the former addresses nested singular-extra expressions and the latter
set-valued membership literals. These are provisional mechanism distinctions,
not admissions; review across all pairs remains incomplete. Packaging #1257
and #1392 both touch range-bound internals but concern post-release ordering
and unbounded-endpoint normalization, respectively; #1295 and #1306 concern
union policy retention versus subset/subtraction behavior. Packaging #1245
and #1360 have overlapping tag-generator edit context, but their changes
respectively address duplicate stable-ABI tags and explicit empty platform
lists. This distinction is also provisional.

## Execution stages

| Stage | Work | Required output / exit condition |
|---|---|---|
| 1. Qualify the format | Capture curated development trajectories with the frozen fixer policy, all eight tools, actual budget and workspace layout, native observations, status and anchor checks. Validate the pinned request construction, tokenizer prefix and target-only masks. | At least one complete feasible trajectory; explicitly separate CPU request evidence from live serving/parser verification. Overlength cases are rejected, not truncated. If the design is structurally infeasible, request a design decision before scaling. |
| 2. Produce batches | Expand the source-screened candidate pool and reuse the four-worker offline replay matrix. Verify baseline failures, native positive fixes, plausible negatives and unchanged regressions. | Candidate-level accepted/rejected dispositions with evidence; measure fully qualified yield and elapsed time before estimating completion. Continue until 80 distinct train families exist. |
| 3. Qualify splits | Adjudicate revision licenses, source lineage and code/text/diff overlap. Split entire independent groups before exposing answers. Keep holdout preparation outside the trainer and training curation. | 20 qualified validation families and 60 prospectively sealed decision families from at least eight independent groups, including the specified 30 same-location cases. No unresolved lineage is treated as cleared. |
| 4. Freeze deliverables | Package train/validation separately from hidden evaluation labels and oracle receipts. Audit counts, hashes, schemas, masking and exact token lengths. Build the registered launcher from the frozen inputs. | Immutable data archives, attribution, rejection ledger, receipts, audit, registration and runnable launcher. All blocking gates pass. |
| 5. Pilot, then train | Obtain GPU approval, verify packed/reference fidelity and real serving/parser parity, run the capped disposable pilot, then seek separately frozen training approval. | Pilot evidence followed by an approved training run and hash-verified export. No automatic sweep or claim of better repair performance without held-out evaluation. |

Stages 2 and 3 can run independently after source groups are reserved. Stage 4
requires both; stage 5 requires stage 4 and approval. A format probe is not
permission to inspect held-out answers.

## Progress reporting

Report distinct fully qualified train/validation/holdout counts, rejected
families by reason, unresolved gates, and measured qualification throughput.
Passing infrastructure tests and static proxy lengths are supporting
evidence, not accepted-family counts.

Starting state: existing examples are provisional, the source reservation
ledger reports zero eligible and zero sealed groups, and no GPU job is
running. No reliable completion date exists until end-to-end yield is
measured.

Current stage state: **stage 1's CPU-format exit condition is met** by the
complete retained histories and the checks below. Corpus production and split
qualification remain in progress. Frozen packaging/new-wrapper registration
and separately approved real-model/serving/GPU work are not complete; the
CPU-format milestone does not close those gates.

## Public training-source policy

The user approved using permissible public training sources broadly while
keeping validation and sealed decision sources independent. The mandatory
[effective v4 ledger](Outputs/independent-discovery-reservation-20261121-v1/effective-reservation-amendment-v4.json)
therefore restores packaging, Humanize and Babel as **provisional, unverified
training-development groups**. Public benchmark membership by itself is not a
competition-wide training prohibition. This does not authorize use of
competition test answers, establish licensing clearance, clear a source group,
or waive family, semantic-deduplication or holdout gates. The validation and
decision reservations, including their quarantines, are unchanged.

The dateutil candidate's revision notice states that the BSD license applies
to all code and describes Apache 2.0 coverage for later or relicensed
contributions. Retain the complete notice and relevant contributor attribution
in any eventual package; a license label alone is insufficient.

The [single PC launcher](train/run_cpu_dataset_replay.ps1) reuses the saved
packaging and replacement batches and runs the restored Humanize cases.
The [current CPU assessment](Outputs/repair-training-format-public-sources-v10/cpu-loss-assessment.json)
and [source screen](Outputs/repair-prepared-source-screen-public-sources-v10/assessment.json)
verified **33 distinct provisional repair IDs** and **28,798 supervised
tokens**. Revision notice hashes match and the bounded local patch/text
comparison found no hits. The known Humanize alias occurs in the prior index;
public benchmark membership alone is not a blanket prohibition. Semantic-family
and source adjudication remain open: notably, packaging #1349 and #1360 both
involve explicitly empty inputs. Packaging #1246 and #1310 both change marker
normalization, and Humanize #320 and #354 both change fractional formatting;
their different mechanisms require review rather than automatic separation.
No source group or family was admitted.

Humanize #320's revised partial-fix negative passed both sets of six replays
and the complete-history CPU audit (4,858 total / 159 target tokens); its
relationship to #354 remains open. The editable launcher now targets 46
provisional IDs in v18, but the v18 aggregate has not yet been run.
Packaging #1519 also passed both sets of six replays and its complete-history
CPU audit (5,005 total / 77 target tokens). Launcher v19 now targets 47
provisional IDs and completed end to end: the
[CPU assessment](Outputs/repair-training-format-public-sources-v19/cpu-loss-assessment.json)
reports 38,157 target tokens and the
[source screen](Outputs/repair-prepared-source-screen-public-sources-v19/assessment.json)
reports zero qualified families. The 47 IDs span six training-development
groups, 25 of them from packaging; neither the family count nor balanced
source coverage is established.

The producer additionally supports upstream test files directly inside the
source package's `tests` directory without mounting fixed tests in model
workspaces. Deeper package-test layouts remain rejected by this producer.
Cerberus #490 passed individual
replay, capture and CPU token checks (4,853 total / 57 target tokens); its
source remains provisional. Launcher v20 targets 48 IDs across seven groups,
and completed end to end: the
[CPU assessment](Outputs/repair-training-format-public-sources-v20/cpu-loss-assessment.json)
reports 38,214 supervised tokens and the
[source screen](Outputs/repair-prepared-source-screen-public-sources-v20/assessment.json)
still reports zero fully qualified families.

The three new packaging candidates #1206, #1349 and #1295 each passed six
preparation and six native-capture replay tasks, as well as complete history
and captured completion-budget checks. Their normalized full / target token
counts are 7,781 / 1,451; 5,112 / 91; and 6,108 / 530, respectively.
For #1295, the first negative control broke two unchanged regression tests;
the narrower v2 negative passes those regressions and still fails the named
issue assertion. The original failed evidence is retained. A subsequent
bounded Funcy/EXIF search sampled 53 PRs and returned zero new leads after
excluding previously inspected PRs. The following sections preserve earlier
rationale and results as historical evidence, superseded wherever they
describe v3 as the current policy.

## Historical source qualification correction

The broader repository census found a blocking relationship that the earlier
exact-name screen missed: `jmoiron/humanize` explicitly moved development to
`python-humanize/humanize`. The old name occurs in the prior benchmark-derived
index and has ten public SWE-rebench test records. Babel has fifteen public
SWE-rebench test records. No benchmark answers were opened or retained.

Reservation amendment v2 quarantined both whole source lineages. The user
subsequently chose conservative packaging quarantine and replacement after
the vendor finding below. The mandatory
[effective v3 ledger](Outputs/independent-discovery-reservation-20261121-v1/effective-reservation-amendment-v3.json)
then governed preparation, replay, acquisition, hunk screening and source
screening. Missing current policy fails; an older ledger or archived producer
cannot reauthorize a quarantined source. All earlier receipts remain unchanged.

At that point there were **three provisional CPU repair IDs across three source groups,
zero fully qualified families**: dateutil #1583, Suor/funcy#177 and ianare/exif-py#215.
The then-current PC launcher ran only these three
in restricted containers, followed by complete-history, source and two-runtime
CPU loss audits. Four Humanize and fifteen packaging histories are historical
format/debugging evidence only, not current corpus members.

Before packaging quarantine, sixteen provisional IDs supplied 11,436 target
tokens. Those historical results remain below; they are not current totals.
Of the old 59 ranked IDs, 34 belong to the newly excluded lineages, eighteen
belong to other previously excluded/development-only groups, and seven belong
to packaging/dateutil. A preceding bounded search of those two then-remaining
train-development groups sampled 200 PRs and retained **89 additional
unverified leads** (13 multi-file); it rejected 100 and quarantined eleven
others. Packaging leads are now quarantined with the whole group.
None is automatically admitted. Exact-name zero hits for packaging
and dateutil are not source-genealogy or all-benchmark clearance.

Bounded multi-read capture now resolves the earlier 150-line observation
blocker. Historical packaging #712 also failed for a
different measured reason: its complete history fits 18K, but its 6,147-token
target exceeds the frozen request's 5,000-token completion budget. The CPU
auditor now enforces both limits. Do not truncate the target or increase the
frozen output budget; a future multi-edit/state-history design needs its own
qualification.

## Historical first measured result

Packaging #794 and humanize #206 now have complete curated CPU ADK histories:
real native reads, anchor grep and status responses, the pinned budget
decorators, the frozen policy and eight-tool schemas, and the actual native
workspace-tree command. Their native edits reproduce the positive workspaces
that pass the repeated container test matrix.

They measure 4,618 and 4,474 tokens after explicit JSON argument normalization;
raw ADK argument strings measure 4,633 and 4,480. The former 4,096 cap rejects
both. Initial prompts plus targets alone measure 3,970 and 3,899; preserving
the preceding native evidence causes the overflow.

These are curated development captures, not sampled model runs or actual
vLLM serving requests. Increasing the CPU retention cap preserves their
evidence but does not establish source clearance, full loss masking, live
parser parity, GPU memory feasibility or fully qualified family counts.

The experiment log records inference contexts at 32K/64K/131K. Its earlier
repair pilot used examples no longer than 526 tokens and peaked at
15,480,815,616 CUDA bytes on an L4. Those results do not certify 18K training.

## Historical four-family CPU result

The corrected PC pipeline completed all four curated captures and their
repeated native-positive/baseline/negative test matrices. A subsequent
end-to-end run verified completed-capture and tokenizer-audit resume, plus
the strengthened pinned-notice source screen. All 18 focused tests pass:

| Distinct family | Normalized full tokens | Raw ADK argument tokens | Target tokens |
|---|---:|---:|---:|
| packaging #794 | 4,618 | 4,633 | 72 |
| humanize #206 | 4,476 | 4,482 | 74 |
| humanize #169, preserved alternative | 4,705 | 4,711 | 124 |
| humanize #173 | 6,251 | 6,257 | 824 |

These are the saved measurements, not universal bounds: native status
responses contain elapsed-time values. All fit the 18,000 CPU ceiling without
padding; none fits 4,096 with its complete recorded evidence.

A real retention defect was found and reproduced: a multiline grep pattern
returned 21,089 characters and the native tool silently cut it to 5,000
without a truncation flag. That earlier #173 capture is not complete
observation evidence. The worker now rejects either stream above the native
limit and records raw lengths and hashes outside the model-facing history.
New focused single-pattern grep calls retain their entire responses; when
individual lines repeat, every returned match is retained. The full edit
anchor remains unique. Earlier rows and receipts remain unchanged.

Candidate-specific bounded local overlap checks find no matches for the four
families. Revision notices are compared to hash-pinned preparation receipts,
not merely to another replay arm. This is supporting evidence, not broader
source-genealogy or independent-source clearance.

## Corpus acquisition begun

A bounded 2020-2023 search of the four reserved train-development repositories
sampled 83 PRs and retained 24 additional unverified leads. Combined with the
prior two searches, there are 59 distinct ranked IDs, not 59 admitted families.
The existing four-worker hunk screen completed all 24 without retrieval
failures; 15 have multiple source hunks. Hunk count does not prove behavioral
coordination: typo, formatting and tooling-only leads still require rejection.
No validation or reserved holdout answers were opened.

The selected humanize #159 PR reports a formatting `ValueError`; its inspected
test changes do not establish the required baseline assertion replay. It was
not prepared or replayed. Humanize #26 subsequently passed the metadata-alias
guard, six restricted replay tasks and complete native capture; source
qualification then excluded its entire lineage as described above.

## CPU training-format qualification

The actual trainer uses sliced next-token loss, not a collator. The new
`task-specific-frozen-fixer-surface-v1` development contract validates the
frozen task-specific system instruction, native ADK identity suffix and eight
tool schemas without changing the registered trainer or notebooks.

The unchanged trainer loss function was executed on CPU with only its tensor
device literal changed. Its summed loss and direct hidden-state gradients
match a full causal loss with ignored prefix labels. The actual training-window
and backward helpers also pass token-normalized accumulation, including the
last partial window. Synthetic independent hidden states and a 17-symbol
mapped vocabulary bound CPU memory: this verifies indexing/normalization,
not Gemma numerical fidelity, attention gradients, GPU memory or serving.

Before the source exclusion, the six-family pipeline passed with 1,585 target
tokens in windows of 1,075 and 510; all 25 original batch receipt hashes stayed
unchanged. The full chain took 397.5 seconds, not a corpus-production ETA.
Packaging #711 measures 5,433 normalized / 5,439 raw tokens, 438 target tokens;
historical humanize #26 measures 4,528 / 4,534, 53 targets.

After applying source exclusions, the earlier two-family launcher passed the
same checks with 510 targets. Its fresh #794 capture measures 4,620 normalized
tokens (native status timing explains the difference from the saved 4,618);
#711 reuses its complete capture. Both exceed 4,096 and fit 18,000 without
padding. The new measurements are in
`Outputs/repair-training-format-development-20261123-v4`.

## Historical thirteen-repair CPU result

The preceding [single PC launcher](train/run_cpu_dataset_replay.ps1) included the
completed #1160/#1230 batch, an eight-repair packaging batch and dateutil
#1583, as well as packaging #794/#711. Every then-current repair passed repeated
baseline/positive/negative restricted replay, native-positive replay,
complete native history capture and the pinned 18K tokenizer audit.

| Provisional repair ID | Normalized full tokens | Target tokens |
|---|---:|---:|
| packaging #794 | 4,620 | 72 |
| packaging #711 | 5,433 | 438 |
| packaging #1160 | 4,936 | 170 |
| packaging #1230 | 4,975 | 119 |
| packaging #1316 | 5,146 | 239 |
| packaging #1232 | 4,891 | 215 |
| packaging #1246 | 5,085 | 237 |
| packaging #1247 | 5,067 | 274 |
| packaging #1264 | 4,678 | 55 |
| packaging #1213 | 4,707 | 107 |
| packaging #1310 | 4,895 | 246 |
| packaging #1412 | 5,003 | 210 |
| dateutil #1583 | 4,865 | 134 |

These are saved measurements, not universal bounds. All complete histories
exceed 4,096 and fit 18,000 without padding. That CPU loss audit passed
with **2,516 target tokens**, including accumulation windows of 530, 781,
1,133 and 72 targets. The pinned-notice and bounded local overlap checks
report zero hits for all thirteen; source clearance remains open.

The launcher run took 529.0 seconds with twelve completed repairs resumed and
dateutil newly prepared/captured. A subsequent fully completed resume took
452.1 seconds and preserved **63 protected receipt hashes**, including all
25 original historical receipts. These timings are not fresh-corpus
production throughput or a completion ETA. The
[verification receipt](Outputs/repair-training-format-development-20261123-v5/pc-chain-verification-v1.json)
binds the aggregate CPU and source results.

Two production blockers were resolved rather than bypassed. The overly broad
#1232 parsing-regression selection timed out; its replacement selects the
unchanged hash/equality, string and empty-specifier regressions without
changing the issue oracle or time limit. Pure insertions previously produced
an empty native replacement anchor. They now retain enough unchanged source
context for a unique observable replacement; start/middle/end/repeated-context
and empty-source tests cover this behavior. The native read/clipping limits
remain unchanged. Failed recipes and staging outputs are preserved, not
counted. Thirty focused replay/source/capture tests and two CPU-format tests
pass; Pylance syntax inspection timed out.

Dateutil retains its original source archive and license; the fixed test,
package helpers and updated upstream author notices stay in the oracle area,
outside the model-facing history. No dependency environment, image,
registered notebook or competition harness was changed.

## Historical sixteen-repair CPU result

The earlier version of the [single PC launcher](train/run_cpu_dataset_replay.ps1) added packaging
#1199, #1360 and #1492 using the
[three-repair recipe](train/data/repair-packaging-coordinated-batch-development-v3.json).
All sixteen provisional IDs pass repeated baseline/positive/negative replay,
native-positive replay, complete histories, both token budgets, source-notice
and bounded overlap checks, and the task-specific CPU surface/loss audit.
That preparation and native replay evidence covered **192 tasks**; repeated
tasks and parameters do not increase family counts.

| Additional provisional ID | Normalized full tokens | Raw ADK tokens | Target tokens |
|---|---:|---:|---:|
| packaging #1199 | 5,812 | 5,820 | 390 |
| packaging #1360 | 11,291 | 11,301 | 4,054 |
| packaging #1492 | 11,616 | 11,626 | 4,476 |

The [historical CPU assessment](Outputs/repair-training-format-development-20261124-v1/cpu-loss-assessment.json)
passes with **11,436 target tokens**, in accumulation windows of 801, 845,
4,594 and 5,196 targets. Normalized full lengths range from 4,620 to 11,616.
Every retained target fits its captured 5,000-token completion budget and
every full sequence fits 18,000 without padding. Native status timing can
change fresh-capture counts slightly.

Preparation and native capture split long source observations into contiguous
reads of at most 150 lines, stopping at EOF. The complete old edit anchor is
retained across those responses. For multi-read histories the anchor grep
checks a focused line rather than echoing the whole long span; every returned
match and stream is still retained and checked for clipping. #1360 preserves
the complete three-generator fix. #1492 also retains the upstream-added
source license notice; a notice hunk is not another behavioral repair.

The first expanded launcher took **889.9 seconds**, with thirteen completed
repairs resumed and three freshly produced. All **63 previously protected
hashes** remained unchanged. A fully completed resume then took **386.3
seconds** and preserved all **78 protected result hashes**, as recorded in
the [chain verification](Outputs/repair-training-format-development-20261124-v1/pc-chain-verification-v2.json).
These timings are not fresh-sixteen-family throughput or an admission ETA.
Forty-seven focused producer/replay/history tests and two CPU-format tests
pass. Both Pylance checks timed out; runtime tests and AST/PowerShell parsing
provided the available verification.

The [deferred-attempt receipt](Outputs/repair-packaging-coordinated-batch-development-20261124-v1/deferred-candidates-v1.json)
preserves two exclusions and the original failed recipe. #712's first recipe
selected equality tests that passed on baseline; the corrected recipe uses
the actual upstream membership assertions and passes all thirty preparation
tasks. Its saved complete per-case capture measures 14,269 total / 6,147
target tokens, so it is rejected against the unchanged 5,000 output limit.
#1327 passes behavioral replay but its native positive edit response has
`is_truncated=true`; no completed native capture is published. Neither case
is included among the sixteen. No clipping guard, harness limit or frozen
registration was relaxed.

Source qualification remains open. The upstream #1199 description explicitly
identifies CPython/distutils ancestry in the affected tag code. The initial
zero-row metadata query found no exact `python/cpython` records without a
revision pin; the pinned follow-up below corroborates only that bounded
count. Neither establishes broader genealogy clearance. The source screen
reports no bounded overlap hits for the sixteen, not eligible groups.
Fully admitted train/validation/decision family counts remain **0/0/0**.

## Validation and decision-source correction

A zero-row metadata-only benchmark census found additional excluded source
groups: `sdispater/tomlkit` (21 records), `hynek/structlog` (25),
`agronholm/anyio` (40), `aio-libs/multidict` (3) and `mahmoud/boltons` (8).
No benchmark rows, issue text, patches, tests or answers were requested or
retained. All five groups were already blocked by the train-development
gate. The original reservations remain unchanged and ineligible; their
earlier eight-decision-group count must not be used as qualification evidence.
Only four of those original decision reservations remain potential leads.

The [replacement prospective reservation](Outputs/replacement-source-prospective-reservation-20261123-v1/reservation.json)
reserves six new metadata-only groups before this acquisition opens their
issues or fixes: isodate and pyproject-hooks for validation; tzlocal,
progress, decorator and ordered-set for decisions. Together with the
remaining original reservations, this provides four potential validation
groups and eight potential decision groups, **zero eligible or sealed
groups**. Complete prior-exposure, alias/source genealogy, revision licenses
and broader benchmark checks remain mandatory. Exact-name zero results do
not establish independence. Tooling must enforce the replacement reservation
and exclusions before any held-out preparation; this separate prospective
reservation does not rewrite current train-replay signatures.

## Completed bounded source-exposure review

The [isolated source-group assessment](Outputs/prospective-evaluation-source-exposure-20261124-v1/assessment.json)
reviewed all twelve potential evaluation groups. Nine had no matching
exposure within the available history; three remain unknown because of
ambiguous short-token matches. No positive answer exposures or new
exclusions were established. Coverage was limited to seven available local
project sessions over thirty days; the cloud lookup returned no project
sessions. This is not complete prior-exposure clearance.

One metadata-only redirect belongs to an already reserved group, not a new
independent group. No held-out issues, fixes, tests, patches or benchmark
answer rows were opened. Potential counts remain four validation / eight
decision groups, with **zero eligible or sealed groups**. The immutable
reservations and active replay ledger are unchanged.

The [bounded follow-up](Outputs/prospective-evaluation-source-exposure-20261124-v1/followup-v2.json)
reviewed twenty-three context snippets but left thirty-seven matching fields
filtered or unreviewed. Reviewed uses were ordinary or incidental, not
positive exposure findings; all three unknown classifications remain
unknown. A substring-based cloud metadata lookup also returned no project
sessions, and its local supplement failed. Neither result closes history
coverage.

## Revision-pinned benchmark metadata follow-up

The [metadata auditor](train/audit_benchmark_source_metadata.py) now verifies
both the dataset metadata identity/revision and each count response's
`X-Revision`. A missing/mismatched revision, returned answer rows, partial
result or invalid count fails explicitly. Output is write-once; positive
membership is recorded and returns a blocking exit code.

The [new training-source receipt](Outputs/train-source-benchmark-revision-20261124-v1/assessment.json)
records zero exact-name matches for `pypa/packaging`, `dateutil/dateutil` and
the known related source `python/cpython` in `nebius/SWE-rebench`, default/test,
at revision `89cdfbab4ab1bd8f5a658bb212d1b63624f4f881`.
Every request used `length=0` and returned no answer rows. The
[live excluded-source control](Outputs/benchmark-source-metadata-positive-control-20261124-v1/assessment.json)
returned fifteen Babel matches, zero answer rows and exit code 1. Fifteen
focused auditor tests pass; the Pylance syntax request failed with a
transport error, while runtime execution and tests passed.

These are new receipts, not retrospective revision pins for the earlier
canonical/alias screens or the isolated audit. Exact-name counts in one
dataset do not resolve derived/vendored source, other benchmarks, incomplete
history, semantic duplicates or independent-oracle admission. No eligibility
or family-admission flag is promoted by this follow-up.

## Historical packaging source-group boundary decision

A further [metadata-only relationship assessment](Outputs/packaging-vendor-source-metadata-20261124-v1/source-assessment-v1.json)
establishes that the current `pypa/pip` vendor manifest declares
`packaging==26.3`; `pypa/pip` has **46** records at the same pinned benchmark
revision. Packaging itself still has zero exact-name matches. Fifteen of the
sixteen provisional CPU repair IDs come from packaging.

The current vendor declaration and host-repository count do **not** establish
which components or source snapshots those benchmark tasks contain. Do not
equate this finding with proven packaging benchmark membership, or treat the
zero exact-name count as independence. Packaging admission remains blocked.
The user initially selected **quarantine and replacement**. Effective
amendment v3 quarantined the whole packaging source group conservatively,
without claiming proven target-component overlap. The subsequent v4 policy
supersedes that training-source quarantine; the old ledger, replay signatures
and historical CPU results remain unchanged.

## Historical replacement production and CPU result

The [prospective training reservation](Outputs/replacement-training-source-prospective-reservation-20261124-v1/reservation.json)
reserved Suor/funcy, pyeve/cerberus and ianare/exif-py before their candidate
answers were opened. Their pinned repository metadata records public,
nonfork repositories, no observed parents, and BSD-3-Clause/ISC default-branch
licenses. The revision-verified benchmark screen found zero exact-name
matches; that is not source eligibility. Sortedcontainers remains deferred
on license metadata and python-statemachine is excluded by seven benchmark
records.

The bounded replacement acquisition sampled **35 PRs**, retained **six
unverified leads** and rejected twenty-nine. All six hunk screens completed
without retrieval failures; one lead has multiple source hunks.
Suor/funcy#177 and ianare/exif-py#215 subsequently completed CPU preparation
and native capture. Funcy #178/#197 produced genuine nonassertion baseline
failures and are deferred under the unchanged named-assertion gate.
Cerberus #562 initially could not import its package because `pkg_resources` was absent.
A real hash-locked MIT `setuptools==80.9.0` provider in a private read-only
runtime resolved that import; its named test then failed with `TypeError`,
not an assertion. EXIF #227's named test failed with `KeyError` using its
actual new image fixture outside the source workspace. These are preliminary
baseline probes, not complete repair qualification. None of the four is
counted. Cerberus's nested tests and EXIF's oracle-relative working directory
would additionally need production-builder qualification before capture.

Funcy #177 uses the actual merge parent, not the queue's PR-base revision.
Its root-level package is now supported explicitly with `source_root=[]`;
the default `src` layout and bootstrap behavior remain supported. An actual
container probe found its upstream `whatever` import missing. The real
BSD-3-Clause `whatever==0.7` wheel, declared in both upstream revisions, is
hash-locked in a new per-source runtime directory and mounted read-only
outside the source workspace. Every dependency file and the whole directory
are pinned; unpinned additions and edited-package shadowing fail.
No upstream test/import was stripped or rewritten. The frozen image, shared
dependency inventory, native worker, registered trainer and harness are
unchanged.

Both newly added upstream issue assertions discriminate the baseline,
positive and wrong-contract negative; three selected regression bodies and
decorators are byte-identical between revisions and pass on all arms.
Preparation and native capture each pass six repeated replay tasks.

| Current provisional repair | Normalized full tokens | Target tokens |
|---|---:|---:|
| dateutil #1583 | 4,865 | 134 |
| Suor/funcy#177 | 4,879 | 115 |
| ianare/exif-py#215 | 4,911 | 62 |

EXIF #215 also uses its actual merge parent. Its two selected regression
bodies/decorators and the relevant image fixtures are unchanged across
revisions. The no-thumbnail issue assertions discriminate the real baseline
and wrong-contract negative; unchanged corrupted-EXIF regressions pass on
every arm. Preparation and native capture each pass six repeated tasks.
Its actual revision notice is BSD-3-Clause, retained verbatim and checked
between snapshots rather than inferred from default-branch metadata alone.

The [current CPU assessment](Outputs/repair-training-format-development-20261124-v4/cpu-loss-assessment.json)
passes with **311 target tokens**. All three complete histories fit 18K and their
captured 5,000-token completion budgets without truncation. Source notices
and bounded overlap checks pass; no source group is cleared or eligible.
The completed three-repair PC chain took **297.720 seconds**, revalidating the
saved evidence, not measuring fresh-corpus admission throughput. The preceding
two-repair result remains preserved separately: 249 targets in 170.359 seconds.
The preceding dateutil-only v3-policy chain took 201.116 seconds and produced
134 targets; its outputs are preserved separately.

Sixty-five focused metadata/source/preparation/replay tests pass, including
root/src bootstrap layouts, dependency import/integrity and verified
historical-runner resume. The editor Problems check reports no errors in the
three changed Python producers. All 78 protected historical byte hashes
match; an initial case-sensitive comparison of uppercase/lowercase digest
text was corrected in a separate receipt, without restoring or rewriting any
historical file. These are development results, not source admission.

## Next work and remaining blockers

1. CPU task-specific surface and sliced target-loss checks pass. Register the
   new surface explicitly and retain the separate real-model/serving gates.
   The frozen data wrapper expects a static system message and a 4,096 cap.
   The unchanged training engine already accepts `(rows, audit, ordered_ids)`
   through `args.edit_prepared`; a new registered wrapper can validate the
   task-specific data before using that existing engine. Do not copy or
   silently alter the frozen training loop.
2. Continue public-source corpus production with explicit behavioral,
   licensing, holdout separation, deduplication and oracle dispositions. Ranked leads and repeated
   replay tasks do not increase admitted family counts.
   The unchanged format currently requires a named assertion failure. Decide
   whether to separately qualify a versioned gate for named, expected runtime
   exceptions from genuine task behavior, or keep these four leads deferred
   and acquire other assertion-failing cases. Import/collection failures,
   missing dependencies, unexpected errors, source-only edit boundaries and
   all admission/token/holdout requirements must remain blocking.
3. Enforce and qualify the replacement source reservations, finish broader
   lineage/overlap adjudication and prepare group-disjoint validation and
   sealed decisions outside training curation.
4. Freeze the 80/20/60 package and its new length/surface registration.
5. Use the successful v3 synthetic result when designing a separately
   registered training path; still validate optimizer updates, required
   geometries, full training and serving/parser parity before relying on it.
   GPU work and training require their own communicated cost and approval.

Fully qualified train/validation/decision family counts remain **0/0/0**.
No completion ETA or GPU training feasibility is inferred from CPU retention,
ranked leads or historical long-context inference.

The [selected-pair review](Outputs/repair-training-format-public-sources-v20/related-pair-review-v1.json)
records six related development-candidate comparisons; it is not exhaustive
semantic or source clearance. A [supplementary Cerberus #490 check](Outputs/repair-cerberus-490-public-sources-v1/negative-meaningfulness-v1/assessment.json)
has one baseline and one negative result, but the positive and repetitions
remain blocked by the shared-host memory guard. Neither changes admission
counts. The separate v3 L4 synthetic probe passed at the recorded geometry,
with the limitations and remaining gates described above.

### Parallel GCP preparation

The [batch launcher](train/run_parallel_repair_batches.py) can process
independent one-family recipes concurrently without changing the existing
container replay. Use separate new output directories and inspect
`batch-summary.json` and each batch's replay receipts; a passing launcher
does not qualify a family. The two newly prepared recipes,
[humanize #359](train/data/repair-humanize-359-development-v1.json) and
[Babel #1288](train/data/repair-babel-1288-development-v1.json), have passed
native-edit and schema preflight only. Their isolated matrices, source and
semantic independence, and all later admission gates remain outstanding.

The [GCP bundle builder](train/build_gcp_replay_bundle.py) accepts repeated
`--spec` arguments plus the pinned wheels and exported image archive. It
creates a checksum-verified bundle with its own Linux runner. Give different
VMs non-overlapping recipe lists; the runner uses at most two batches of four
workers per VM. Check runner status and the downloaded archive checksums,
including on failure, before deleting a VM.

Two bounded 64-GiB GCP VMs were used to replay five provisional recipes;
all five completed their six-task isolated matrices, with a corrected
class-qualified selector required for Babel #1132. Both VMs and their boot
disks were deleted. A subsequent worker captured all five native histories,
and their pinned-tokenizer audits passed both the 18,000-token development
retention cap and captured completion limits. All five exceed 4,096 full
tokens. Checksummed capture and audit receipts and exact lengths are recorded
in the experiment log.

The five still need source and semantic independence, split qualification,
GPU training validation and serving parity before they can enter a training
package. These CPU results do not change the 0/0/0 qualified counts. The
aggregate has not yet been rebuilt.

Four further provisional recipes passed isolated replay and native capture;
the captures ran on the second worker. At the 18,000-token development cap,
Babel #681,
packaging #1097 and Babel #837 also passed the captured completion-token
budget. Babel #621 was rejected: its 5,159 target tokens exceed the captured
5,000-token completion limit, despite fitting the sequence cap. It also
exceeds the v3 L4 probe's 4,668-target geometry. The exact results and
checksummed receipts are recorded in the experiment log; none is admitted.
The second worker and boot disk were deleted after receipt verification.
The older #681 overlay used CLDR-35.1 release data despite CLDR-36 source
declarations. A [separate v3 recipe](train/data/repair-babel-681-development-v3.json)
now uses Babel 2.8.0 wheel data, with CLDR importer and download scripts
matching both historical revisions. Its native/schema preflight and six-task
isolated replay passed on GCP; [verified receipts](Outputs/gcp-cldr36-receipts-20261124-v1/cldr36-results-v1.tar.gz)
are retained and the worker and disk were deleted. Exact generated-data
fidelity and licensing remain unresolved. The v3 recipe subsequently passed
its own complete native capture and token audit: 6,952 full tokens and 65
supervised tokens, within both development limits. The
[downloaded capture receipts](Outputs/gcp-parent-a-receipts-20261124-v1/)
were independently verified. No shorter policy-compatible #621 edit has yet
been verified.
Continue to keep the image identity, offline container restrictions, pinned
dependencies, reservation checks and per-candidate evidence intact. Exclude
credentials and sealed answers from cloud staging; retrieve receipts before
cleanup, because stopping a VM alone does not stop persistent-disk charges.

### Further parallel CPU results and remaining qualification

The [next five-case receipts](Outputs/gcp-next5-receipts-20261124-v1/verification.json)
verify all original Linux replay snapshots and 258 archived file checksums.
Funcy #204/#190/#117 and dateutil #1053 passed complete capture and both token
budgets. Dateutil #1667 passed replay and capture but is **rejected**:
24,203 full and 12,388 supervised tokens exceed both the 18,000-token CPU cap
and its captured 5,000-token completion cap. Do not truncate or split the
successful edit to evade the frozen policy.

The [four packaging receipts](Outputs/gcp-packaging4-receipts-20261124-v1/verification.json)
verify 208 files and their original Linux replay snapshots. Packaging
#1446/#1218/#1093/#1024 passed all CPU stages. The
[bounded family review](Outputs/training-packaging-overlap-20261124-v1/assessment.json)
finds #1024 related to existing #1246, so these four IDs contribute at most
three additional independent-family candidates, not four admitted families.

Babel #1184 and #1291 passed replay, capture and both token budgets in the
[mixed-outcome batch](Outputs/gcp-parent-b-receipts-20261124-v2/).
That batch's #1275 positives genuinely failed with the wrong CLDR data.
The [new exact-CLDR48.2 receipts](Outputs/gcp-cldr482-receipts-20261124-v1/verification.json)
verify the declared archive's SHA512, unchanged original source members,
and 1,123 independently generated, identical parent/head data files per
revision. Unmodified historical importers ran only in the isolated frozen
image. The corrected #1275 then passed replay, capture and both budgets at
7,911 full / 481 supervised tokens. A matching Babel package version alone
does not establish historical CLDR fidelity; #681 and #1291 retain their
separate data-provenance qualification limitations.

Evaluation acquisition remains blocked. The
[derived-source benchmark screen](Outputs/evaluation-derived-source-benchmark-20261124-v1/assessment.json)
found two Jedi rows, excluding the related Parso/Jedi lineage, and a separate
GPXpy replacement screen was positive. The
[source-clearance evidence](Outputs/evaluation-source-clearance-20261124-v1/assessment-v3.json)
also found one pypa/build row; its authored-source relationship to
pyproject-hooks is unresolved, not automatically a disqualification.
The [local raw-history adjudication](Outputs/evaluation-history-exposure-20261124-v6/source-scope-adjudication-v1.json)
covered eight available sessions with zero unparsed records and identified
two sniffio candidate titles returned before its first reservation.
Sniffio remains quarantined. No title values, patches or private history were
uploaded as part of this audit.

These are provisional CPU results, not a frozen training package. The
80/20/60 floors, selected-candidate isolation and semantic checks, registration,
and separate GPU/optimizer/serving approval remain unchanged. A source-level
acquisition versus candidate-level qualification ordering decision is still
needed; do not manufacture a semantic pass to satisfy a circular prerequisite.
Fully qualified counts remain **0/0/0**.

### Current persistent CPU projection and independently staffed qualification lanes

The [76-ID projection](Outputs/provisional-aggregate-format-20261124-v2/)
is now actually re-encoded and CPU numerically checked, not merely a list of
prospective additions. Its
[independent receipt verification](Outputs/provisional-aggregate-extended-receipts-20261124-v2/verification.json)
checks 558 files, 46,873 supervised tokens and the frozen next-token
loss/gradient/accumulation and native-surface gates. Full lengths range
4,528--12,015; the maximum target is 4,668. The separate pinned CPU runtime
was verified unchanged; no GPU or optimizer update ran.

There are **77 retained provisional history IDs**, not 77 admitted families:
76 are in that complete projection, and
[Cerberus #505](Outputs/gcp-cerberus1-more-receipts-20261124-v1/verification.json)
separately passed replay, capture and both caps at 5,061 full / 77 supervised
tokens. A 77-ID rebuild hit its bounded 360-second timeout:
[partial evidence](Outputs/provisional-aggregate-v3-timeout-receipts-20261124-v1/verification.json)
contains 63 per-batch assessments but no encoding. Do not treat it as a new
complete aggregate, concatenate incompatible surfaces, or hide the timeout.

The [Humanize family review](Outputs/training-humanize-overlap-20261124-v1/assessment.json)
groups #328 with already retained #359; #328 is excluded from the projection
despite passing length/replay. Packaging #1024 remains similarly related to
#1246. Dateutil #113/#450 retain real frozen-runtime failures, three new
Funcy cases retain original-archive link rejection, and the latest corrected
packaging #1379/#1384 plus rejected #1241 have no successful full matrix.
No archive guard, image, test oracle or assertion-only requirement was
relaxed to turn those failures into passes.

[Measured CPU-production throughput](Outputs/cpu-production-throughput-20261124-v1/assessment.json)
over a finite 40.64-minute receipt-clock interval was 20 distinct IDs,
12 complete history passes and 11 retained provisional additions:
16.24 retained IDs/hour, **zero qualified families/hour**. This includes
queue/correction time and is not an ETA or whole-project rate.

The separately staffed
[validation-source](Outputs/validation-source-lane-20261124-v1/assessment.json)
and [sealed-decision-source](Outputs/sealed-decision-source-lane-20261124-v1/assessment.json)
lanes reviewed source metadata only, acquiring no candidates or answers.
After Parso/Jedi exclusion, the decision queue has seven non-excluded
provisional groups, below the required eight. The
[76-row admission review](Outputs/training-admission-batch-20261124-v3/assessment.json)
provides a batch evidence/gap matrix, not 76 admission decisions; its finite
mapping covers 58 named fail-to-pass Linux matrices and leaves 18 unmapped.
Task-description exact-match checks do not replace code/test semantics,
revision-specific licensing or held-out isolation.

Both parent VMs and exact boot disks were explicitly deleted and verified
absent; [cloud/access cleanup receipts](Outputs/gcp-parent-cleanup-20261124-v1/)
also verify removal of the seven temporary SSH access files after cloud
cleanup. No idle parent workers are intentionally left chargeable.

Keep the **80/20/60** floors, at least eight independent decision groups and
30 same-location decision cases. No smaller training pilot replaces them.
Obtain explicit authorization before implementing a new staged acquisition
guard or activating replacement reservations: reserve and perform finite,
documented source-level lineage/license/benchmark/exposure checks first;
then acquire only in an isolated evaluation lane; require unchanged full
candidate license, replay/oracle, dedup/semantic and source-isolation gates
before admission and sealing. Training lanes must never receive held-out
answers. Report CPU throughput separately from actual qualified counts.
Fully qualified counts remain **0/0/0**; GPU/training/optimizer/serving work
still requires separate approval.

### Subsequent approved four-lane source-first stage (2026-11-24)

The [actual user authorization](Outputs/staged-source-acquisition-authorization-20261124-v1/approval.json)
now permits the separately versioned source-first guard, evidence-backed
reservation replacements and four CPU workers for two hours each.
The authorization-pending statements above are historical, not current
authority. No GPU, optimizer, training, serving, admission or sealing
shortcut is authorized.

- [Source guard](train/staged_source_acquisition_v1.py): actual approval,
  revision/legal/reservation/lineage/exposure bindings; exact pinned
  benchmark revision and complete finite alias counts. Legacy guard remains
  unchanged. Local legal bytes are checked; raw remote API provenance is
  not cryptographically authenticated.
- [Isolated adapter](train/isolated_evaluation_replay_v1.py): actual GCE
  identity/role, certificate reissuance, original pinned sources and
  evaluation-only manifests; unchanged frozen per-task replay, protected
  private tracebacks and answer-free public aggregates. Parent-verified
  adapter/source/legacy test selection: **49 passed**.
- Four host bootstraps passed: two TRAIN `e2-highmem-8`, validation and
  decision `e2-highmem-4`, **24 vCPUs / 192 GiB RAM**, no GPUs or service
  accounts/scopes. All have 7,200-second automatic DELETE and auto-delete
  boot disks. Verify exact VM/disk cleanup and retrieve permitted evidence
  before removing access files; do not extend leases without authorization.
- Validation's timed-out/incomplete APT indexes were recovered from signed
  official Ubuntu HTTPS mirrors. This did not change the frozen replay
  image, dependencies, tests or candidate admission requirements.

The [complete 77-ID CPU projection](Outputs/provisional-aggregate-format-20261124-v3/)
now supersedes the earlier *incomplete* 77-ID attempt without overwriting it.
[Independent verification](Outputs/provisional-aggregate-extended-receipts-20261124-v3/verification.json)
checks **608 files / 46,950 targets / 67 batches**, exact identities and the
unchanged original baseline. Full lengths remain 4,528--12,015 and maximum
target 4,668. All frozen CPU numerical gates passed; zero optimizer updates.

[Packaging](Outputs/gcp-packaging5-next-receipts-20261124-v1/verification.json)
and [Funcy](Outputs/gcp-funcy5-next-receipts-20261124-v1/verification.json)
added eight replay/capture/both-cap passes, **85 provisional IDs total**.
The [bounded semantic review](Outputs/training-next8-semantic-20261124-v1/evidence.json)
retains eight causal-defect/oracle leaves and preserves the related
Suor/funcy#180 / Suor/funcy#222 cache-lifecycle edge, not full admission.
pypa/packaging#942 failed actual replay; pypa/packaging#513 exceeded the
completion cap after replay/capture. Neither enters the rebuild. An 85-ID
complete projection with expected 47,747 targets is in progress, not yet
verified at this entry; do not substitute a prospective count for completion.

[Old-76 admission v6](Outputs/training-admission-batch-20261124-v6/assessment.json)
maps all 76 replay matrices, closes all 11 weaker source/archive bindings
and documents actual legal-leaf bytes for ten inventory mismatches.
This closes finite evidence gaps, not every licensing, data-provenance,
oracle, semantic-family or isolation obligation. Parallel non-overlapping
source/test semantic reviews now cover the remaining old corpus.

Source-only certificates exist for isodate, decorator and progress. Narrow
acquisition GO covers only isodate on validation and progress on decision;
other sources still need finite evidence, parent alias/split reconciliation
and explicit activation. Real package layout and unchanged upstream
assertions remain mandatory.

Evaluator custody has a tested Linux CMS-encrypt/Windows-decrypt route with
a user-held non-exportable certificate key and protected ciphertext storage
outside the training repository. Only public probe bytes were decrypted;
no plaintext held-out download is authorized. Persist and hash-verify actual
encrypted private evidence before auto-delete, rather than assuming a tested
route already means evidence has been produced or retained.

Keep the **80/20/60**, eight-decision-group and 30-same-location floors.
**Fully qualified counts remain 0/0/0; training readiness is false.**
This CPU projection does not amend the original 4,096-token registration.
The L4 synthetic chunked-loss forward/backward pass remains separate,
zero-update evidence, not optimizer/full-training/serving authorization.

The subsequent [85-ID v4 projection](Outputs/provisional-aggregate-format-20261124-v4/)
is now **complete and independently verified**, not prospective:
[994 verified files](Outputs/provisional-aggregate-extended-receipts-20261124-v4/verification.json),
47,747 supervised tokens and 75 input batches, with exact prior-77-plus-new8
identity/geometry checks and unchanged original baseline. All CPU gates
passed; zero optimizer updates. Qualified counts remain **0/0/0**.

The [new-cohort receipt-clock measurement](Outputs/cpu-production-throughput-20261124-v2/assessment.json)
is 10 candidate attempts / eight complete passes over 16.109 minutes
(19:13:58--19:30:04.540635 UTC), **29.80 provisional IDs per observed hour**.
This excludes startup/source screening, later admission and aggregate work;
it is not a forecast. Qualified-family throughput remains zero.
Completed TRAIN B and its exact boot disk were deleted and verified absent:
[cleanup receipts](Outputs/gcp-corpus-cleanup-20261124-v3/train-b/).
Keep TRAIN A only while it can serve concrete semantic-review corrections;
do not extend any worker's original lease.

Subsequent [family dispositions](Outputs/training-family-dispositions-20261124-v1/assessment.json)
make the distinction explicit: 85 raw verified IDs yield **at most 81 scoped
mechanisms** after excluding security-sensitive pypa/packaging#1218 and
grouping pypa/packaging#1349 / pypa/packaging#1360,
Suor/funcy#204 / Suor/funcy#207 and python-humanize/humanize#87 /
python-humanize/humanize#346 as three single mechanisms. These are
conservative dispositions, not final admission. Keep raw projections immutable;
select whole records/representatives only through a verified new projection.
Do not invent a baseline/negative behavioral-distinction requirement or call
parent-workspace regression controls changed merely because head tests differ.

The [85-record finite exposure bank](Outputs/train-record-overlap-bank-20261124-v1/assessment.json)
finds zero exact/whitespace-normalized task/edit-fragment field matches in
3,570 pairs; this neither proves semantic independence nor screens complete
source files. Isolated evaluators may consume TRAIN fingerprints one-way;
private held-out fingerprints/answers must not flow back to TRAIN.

Decision progress was stopped before acquisition because its test location
does not meet the unchanged preparer's layout guard. Two replacement
possibilities remain metadata-only; Munch/Bunch count as one lineage.
Native evaluation capture also needs the separate role-bound adapter now
under construction: the frozen TRAIN capture wrapper must not be bypassed
with a misleading TRAIN manifest. **Fully qualified remains 0/0/0.**

The [four concrete packaging corrections](Outputs/gcp-packaging-semantic-followup4-receipts-20261124-v1/verification.json)
now passed actual frozen six-arm matrices, **fresh complete native recaptures**,
both token caps, and independent verification of208 receipt files and original
Linux snapshots. Replace obsolete histories for pypa/packaging#1160,
pypa/packaging#1314, pypa/packaging#1392 and pypa/packaging#1492; do not relabel old
capture signatures. Full/target lengths are5,264/170,12,025/4,668,7,908/1,393 and
11,616/4,476. These are replacements, not additional families. The new maximum
is not the exact geometry of the earlier12,015-token L4 synthetic probe.

[Corrected Funcy/Humanize evidence](Outputs/training-funcy-humanize-semantic-20261124-v2/review.md)
resolves206/287 and accepts28 negatives. Select Humanize87 instead of duplicate346
(whose new negative remains untested), Funcy204 instead of207, and packaging1349
instead of1360; exclude security-sensitive packaging1218. The
[candidate ledger](Outputs/training-candidate-admission-ledger-20261124-v2/ledger.json)
keeps actual remaining facts separate from complete-record selection/admission.
Do not reopen v6 closures from stale fields:
[mixed v8 evidence](Outputs/training-admission-batch-20261124-v8/assessment.json).

Both TRAIN VMs/boot disks are now verified absent:
[TRAIN A](Outputs/gcp-corpus-cleanup-20261124-v3/train-a/) and
[TRAIN B](Outputs/gcp-corpus-cleanup-20261124-v3/train-b/).
Only their five exact access files per worker were removed after verification.
Do not extend evaluator leases beyond21:24:26 UTC or create more capacity.

The [separate evaluation capture implementation](train/isolated_evaluation_capture_v1.py)
passed the parent's63-test command, not live qualification. Reissued
[validation](Outputs/validation-source-activation-20261124-v1/activation.json) and
[decision](Outputs/decision-source-activation-20261124-v1/activation.json)
dispatches permit the recorded isolated source work, not eligibility or sealing.
Real ciphertext custody is preserved; no real held-out plaintext was decrypted.
The [actual public-only host tempfile probe](Outputs/validation-public-environment-probe-20261124-v1/receipt.json)
passed after an unverified blocker was retracted. Actual private case receipts
are still required. **80/20/60, eight groups and30 same-location cases stand;
fully qualified remains0/0/0. No GPU/optimizer/training authorization.**

The [whole-record 81 candidate projection](Outputs/selected-training-mechanisms-projection-20261124-v1/verification.json)
is now built and independently verified: 43,262 supervised tokens,
maximum 12,025 full / 4,668 target tokens, exact complete model/token records from
the immutable 85 source plus four complete fresh replacements. The
[unchanged CPU numerical checker](Outputs/selected-training-mechanisms-projection-20261124-v1/cpu-loss-assessment.json)
passes all four bounded gates for 81 rows. Its local Torch 2.12 development CUDA
build was used only for explicit single-threaded CPU math with visible CUDA
devices disabled; it does not extend the earlier L4 geometry evidence.
Selector provenance is explicit and no frozen capture completion was forged.

[Current admission integration](Outputs/training-candidate-admission-ledger-20261124-v4/integration.json)
does not promote eligibility. Four specific facts remain: Babel 1291 and 837
generated-data/build-use lineage; Babel 681 sibling-source scope and exact 2.7.0
data/wheel lineage. Finite source rights/attribution, cross-corpus genealogy and
exposure, splits and final qualification still need their own evidence.

Decision evaluation now has **one private replay/native-capture/token-audit
pass**, not one admitted or sealed family. Validation has zero replay attempts.
Munch/Bunch remain one lineage; bidict is acquired/source-stage only. Protected
validation/decision ciphertext hashes were independently checked without
decryption. A separate public-byte 0--255 CMS test verified binary recovery;
do not use a text-returning decrypt path for binary archives.
All four exact worker/disk deletions are now
[verified](Outputs/gcp-corpus-cleanup-20261124-v3/batch-retirement.json);
the last completed at 21:23:41 UTC, within its original deadline, and all four
roles' five scoped access files have been removed. Do not extend/recreate workers
under the exhausted four-worker/two-hour approval. **Dataset remains not ready;
qualified 0/0/0 and all original floors stand.**

### Renewed batch disposition and current blockers

The [renewed four-worker approval](Outputs/gcp-corpus-renewal-20261124-v4/approval.json)
was used only for CPU work. Actual fresh validation execution was verified
before scaling the other workers. Renewed validation produced four replay
matrix passes, four native records and four passing length assessments, but
**all four final runtime-integrity checks failed**: zero new complete verified
native histories. Decision workers acquired no private candidate source.

The separate [capture adapter](train/isolated_evaluation_capture_v1.py) now
inventories distributions on the byte-pinned harness path before its lazy
import and deduplicates identical path entries. Real metadata-discovery tests
reproduce cold/warm path stability and still detect actual installation
changes; all 16 focused capture tests pass. Frozen capture/worker/image/trainer
bytes were not edited. This correction does not retroactively qualify the four
failed histories; fresh bound verification remains required. No actual cloud
RAM or temporary-path filesystem failure has been established.

The [81-binding notice package](Outputs/training-source-notices-20261124-v1/verification.json)
now retains 472 instances, including the five Dateutil parent AUTHORS files and
Packaging 1412's MIT header. The
[finite source-lineage assessment](Outputs/training-source-lineage-disposition-20261124-v1/assessment.json)
resolves the cited Hatch object identity, but quarantines Babel 1132 after an
answer-free benchmark identifier/base-commit match and leaves nine Babel
vendored-tzlocal hold/scope dispositions open. Thus **at most 80 selected
candidates remain provisional**, not admitted; the immutable 81-row projection
still contains the quarantined record and must not be used as approved training
data. No clean 80-row reissue is claimed. The four exact selected-input Babel
facts and the other finite admission gates remain separate.

The later automated runs stopped before further evaluation. Protected
151,235,858-byte validation ciphertext was independently hash-verified without
decryption. [All four renewed VM/disk absences](Outputs/gcp-corpus-cleanup-20261124-v4/batch-retirement.json)
were verified by 00:49:33.9809829 UTC on November 25, followed by only the
20 named SSH access-file removals. Do not extend or recreate workers under this
spent renewal. Static source review can continue; actual evaluation needs a
working authorized execution route and separate approval for new cloud
capacity. **Not training ready: qualified 0/0/0. The 80/20/60, eight-group and
30 same-location floors have not changed; no GPU/optimizer/training approval.**

The [static fork-surface review](Outputs/training-babel-tzlocal-exposure-20261124-v1/assessment.json)
now binds all nine affected rows: no direct fork-file reads/targets or exact
eligible 25-character implementation matches. This does not narrow or waive the
source-group/related-lineage hold; authorized adjudication remains necessary.
The [selected native-input recovery](Outputs/selected-babel-input-closure-20261125-v1/verification.json)
also verifies all 12 original Babel 1291/681/837 native-input files. Comparing
actual captured snapshots, not later recipes, against retained composites
establishes [Babel 681's 2.8.0-data and Babel 837's 2.9.1-data use](Outputs/selected-babel-input-closure-20261125-v1/composite-use-comparison-v1.json).
The earlier 681 2.7.0 description is superseded, not evidence of a new recapture.
Wheel-data production/regeneration remains unproved. Babel 681's upstream
extract sibling change is omitted from its actual numbers-only positive while
the sibling stays at parent bytes; record an accurate versioned scope
disposition rather than rewrite its old empty exclusion metadata.
[Babel 1291 still needs its augmented-data origin](Outputs/selected-babel-input-closure-20261125-v1/babel-1291/generated-data-origin-gap-v1.json):
1,084 captured `.dat` files versus zero in the retained revision archive.
All qualification counts and original floors remain unchanged.

The [Babel 1291 origin assessment](Outputs/selected-babel-input-closure-20261125-v1/babel-1291/generated-data-origin-assessment-v2.json)
now identifies the exact augmented parent archive and verifies that all 1,084
added data files match the retained Babel 2.18.0 wheel and that all 1,271
archive files match the recorded initial snapshot. The wheel's upstream build
and CLDR generation history remain unproved. The separate
[Babel 681 scope disposition](Outputs/training-babel-681-scope-disposition-v1/assessment.json)
records the omitted upstream `extract.py` and `tests/test_numbers.py` edits:
the selected positive is numbers-only, while those files stayed at parent
bytes. Static evidence supports the extraction change being distinct from the
decimal-formatting task; it is not an admission or hold waiver. These findings
do not change the qualified counts or authorize training.

An aggregate check of the hash-pinned selected encoding found that **none of
the 81 selected records fits the registered 4,096-token full-sequence cap**:
the shortest is 4,528 tokens and the longest is 12,025. Excluding quarantined
Babel 1132 leaves 80 provisional records, still with zero at or below 4,096.
The 18,000-token CPU audit does not amend the training registration. Resolving
this requires complete admissible shorter histories or a separately approved,
validated larger-context registration; neither truncation nor GPU training is
authorized by this finding.
