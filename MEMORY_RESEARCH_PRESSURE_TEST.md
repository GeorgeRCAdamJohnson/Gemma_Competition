# Memory for the E4B Agent: Research Pressure-Test & Redesign

## Corrected assessment (2026-11-15)

**The memory path remains open.** Our evidence identifies concrete differences in what
successful and unsuccessful trajectories find, do, and preserve. It does not yet establish
that cross-task experience memory improves E4B, or that compaction caused the 15/26 or
16/26 results. Those are different statements. My earlier response dismissed the user's
motivation without tracing it, and the original report then swung between unsupported
optimism and an overbroad claim that memory was closed. Both are retracted.

### The original "why": decisions, examples, and preserved work

1. **The high-pass forensic did more than count scores.** The
   [same-task divergence analysis](GEMMA_EXPERIMENT_LOG.md#2026-11-12----divergence-analysis-the-high-passes-are-not-luck----each-swing-task-turns-on-one-early-choice)
   compared solved and failed E4B logs and found task-specific differences in early search,
   target selection, and edit content. For example, its logged `rich_4077` analysis reports
   13 solved and 79 failed runs: all 13 solving trajectories edited `file_proxy.py`, while
   75 of 79 failed trajectories edited `console.py` at some point. These are associations,
   not randomized proof that any one early action causes a solve. The script pools several
   arm configurations and uses a regex over truncated text logs; validate raw cases and
   separate cohorts before treating its counts or first-action classifier as definitive.
   The [script](Outputs/_divergence.py) and [logged summary](GEMMA_EXPERIMENT_LOG.md)
   retain its method and limitations.
2. **A worked example was observed, not just imagined.** An older
   [31B success-side forensic](GEMMA_EXPERIMENT_LOG.md) describes `fastapi_14492` finding a
   correct sibling example, reading it, and making a matching small edit. It called this
   "template-as-oracle." The original raw 31B trace has not been reverified in this review:
   treat this as the log's documented case, not an independently rechecked causal result.
   It was a repository example, **not** a previous run's transcript fed into the model.
   Later E4B analysis found that unsuccessful runs read siblings more often than successful
   runs; that does not test whether a **relevant, correctly applied worked example** helps.
3. **Relevant exposure alone is not enough.** In two directly inspected, same-arm E4B
   `C_pack1` runs of `rich_4077`, the
   [round-1 winner](Outputs/ab_logs/e4b_ab_20261110/C_pack1/round_1/logs/rich_4077.log)
   read and edited `rich/file_proxy.py`, adding `isatty` delegation; task grading resolved it.
   The [round-2 failure](Outputs/ab_logs/e4b_ab_20261110/C_pack1/round_2/logs/rich_4077.log)
   read a `rich/progress.py` example delegating `isatty` to its handle **and** read
   `rich/file_proxy.py`, but edited `rich/console.py` instead. Its existing-test gate accepted
   the edit; task grading failed. The log shows the information was encountered, not whether
   the model retained or understood every token. This pair points to **selecting and applying
   the right information**, not merely providing more examples.
4. **Preserving prior work already mattered in one observed task.** The
   [gate audit](GEMMA_EXPERIMENT_LOG.md) describes E4B `G_startup/round_8/fastapi_14492`:
   the agent made the requested tutorial change, the gate rejected it against an existing
   test expecting the old behavior, and a later attempt changed unrelated license files. The
   gate restored the earlier tutorial edit and task grading passed. The saved final patch
   also contains the unrelated changes; a passing task test is not a clean-patch guarantee.
   This is a concrete case of saved patch state contributing to the final result, not proof
   that compaction erased knowledge or that an improved memory system caused a net gain.
5. **The 16/26 comparison itself contains a second, more direct preservation failure.**
   In `C_pack1/round_4/rich_3454`, four initial edit attempts failed because the old string
   did not match. On retry, step 24 successfully added `@` to the URL character class: its
   removed and added lines match the final `G_startup` winning patch exactly. The gate at
   step 33 accepted it, but the verifier then wrote `submit_patch` as text, not a tool call.
   The next fixer status reported `patch_submitted: false`; after a system instruction to
   continue, the fixer edited again, adding a space alongside `@`, and the run eventually
   overflowed. Its saved final patch contains that added space and the task result failed;
   the G patch containing only `@` passed. This is not a replay proving that C's intermediate
   workspace would pass: its tests had also been edited. It does show a matching source
   candidate was reached, accepted by the gate, then not successfully submitted or protected.
   A candidate checkpoint plus verified native submission is therefore a concrete target.
6. **Different searches exposed different evidence on the 16/26 pass.** On
   `fastapi_14492`, both arms were told their first edit targeted a non-source file. The
   control then ran an unrestricted grep whose 5,000-character returned output did not
   contain the target path; the treatment's focused Python/Markdown grep returned the
   requested tutorial source and the model edited it. The treatment's gate rejected the
   requested edit against the old test expectation, but eventually restored an earlier
   source candidate. This is a concrete difference in usable information and preservation,
   not evidence of cross-task transcript sharing.

### What the 15/26 and 16/26 results mean

The user confirmed that the 16/26 was `G_startup` round 4 against 10/26 control;
it is their highest observed E4B pass. The six paired differences include target selection,
edit semantics, candidate preservation, and submission behavior.
Across eight rounds, the gate treatment scored 86/208 against 90/208 control. The identified
15/26 was the no-history arm in round 5 of a separate context-history experiment. Its full
five-round comparison was 58/130 no-history versus 50/130 full-history, and did not meet
the preregistered directional rule. We have not established which 15/26 run the user meant.
Neither experiment supplied a curated library of successful cross-task repair patterns.

Score variation consistent with sampling does **not** make the differing decisions
uninteresting or irreducible. The useful engineering question is whether an intervention
can make the favorable behavior more repeatable, without harming other tasks.

### Distinct mechanisms and status

| Mechanism | What was actually measured | What remains open |
|---|---|---|
| Current-task candidate ledger | V3: memory 40/104, control 47/104. V7-V9 have incomplete subsets. V9: 17/45 memory, 19/48 control; no completed same-round pairs. Raw-trace findings below identify sparse candidate exposure and repeated-edit/preservation failures. Synthetic wiring success is not a main-task result. | Whether usable working-state/candidate representations improve repeated matched outcomes. Do not infer V3's dispatch cause from later smoke bugs, or a negative memory effect from V9's small incomplete difference. |
| Retained conversation history | The five-round history toggle was formally inconclusive under its registered rule. | Structured task state and candidate preservation are not equivalent to replaying the conversation. Exact model-visible payloads and actual compaction were not captured. |
| Within-repository line donors | Experiment 3 retracted the earlier 74% estimate; its strict line-donor threshold reported 4.7% coverage. | That test does not measure reuse of abstract strategies or solutions retrieved from other tasks. It is not a universal ceiling on memory. |
| Cross-task experience / worked examples | The documented 31B case and existing traces motivate it; no controlled E4B transfer result is established here. | Retrieve and apply generalized, relevant prior experience on held-out issues, including regressions and irrelevant-example controls. |
| LoRA, other skills and selection | Earlier specific adapters, orchestration, locator and gate variants have logged nulls or failures. | Different mechanisms need their own evidence and must respect competition packaging and runtime limits. None is automatically proven or universally closed. |

### Research pressure test

- [SWE-Exp](https://arxiv.org/html/2507.23361v2), sections 5.2-5.3, tests structured
  experience reuse for software repair. In its DeepSeek experience-count experiment the
  authors report 37.8% with zero experiences and 42.0% with one; more experiences reduced
  performance from that peak. Their later discussion instead states 37.2% for the zero
  condition, so the exact baseline needs clarification. An ablation replacing abstraction
  with raw issue/gold-patch demonstrations was worse in that system. This supports a
  *testable design direction*, not an expected E4B lift.
- [REM](https://arxiv.org/html/2610.27377v1), section 5, compares structured experience,
  summaries and raw trajectories. Its three-replicate Sonnet result is 27.6% versus 24.9%
  no-memory, but the paired solve difference was not significant (exact McNemar p=0.22).
  Raw/oracle trajectories did not improve resolution in that agent. The model, benchmark,
  retrieval configuration and context policy differ from ours.
- [CodeRAG-Bench](https://arxiv.org/html/2406.14497) shows useful retrieved code context
  can help, but retrieval and use remain difficult. Its canonical SWE-bench documents are
  ground-truth edited files; this is not evidence that a deployable cross-task memory bank
  will provide the same benefit, nor that E4B necessarily benefits more.
- [Reflexion](https://arxiv.org/html/2303.11366v4) demonstrates feedback-based episodic
  memory in other settings. Test feedback can be wrong: our gate rejection of the requested
  `fastapi_14492` edit illustrates why stored test outcomes need provenance and should not
  automatically be treated as truth.

### V9 raw-trace forensic: the mechanism beneath the score (2026-11-15)

**Correction to my initial result framing:** 17/45 versus 19/48 is a small,
descriptive difference in an incomplete experiment, not evidence that memory
degrades E4B. A specific "noise band" or equivalence conclusion was not
established either. The runner produced no same-round pairs with both arms
graded. On the 22 issues with all four first-arm outcomes available, the
equal-coverage descriptive counts are still 17/44 memory and 19/44 control.
Those repeated issues, different round/GPU assignments and missing crossovers
are not 88 independent randomized observations.

I subsequently downloaded and inspected the **actual 93 graded-run traces,
grade rows and available final patches**, not just the progress log.
Each raw grade row matches the saved progress record, and re-running the
registered trace audit reproduces all 93 saved audits exactly. The
[trace census](Outputs/e4b_task_memory_kaggle_20261115_v9_review/trace_census.json)
records trace hashes, native calls, memory payloads, gates, actual grades and
behavioral counts. Missing traces for the 11 globally stopped tasks remain
unavailable; they are not counted as zero-use or ordinary scored failures.

Case selection covered the one memory-exposed success; all three issues
with a memory solve and no control solve; the strongest two-control-solves/
zero-memory-solves issue; the historically important FileProxy task; and
specific regression-feedback failures. These are exploratory, outcome-selected
case studies, not an unbiased estimate of how often each mechanism matters.

#### What the model actually received and requested

| Observable, graded runs only | Memory (45 runs) | Control (48 runs) |
|---|---:|---:|
| Fixer invocations / recall-first invocations | 56 / 56 | 62 / 62 |
| Recall calls / structured recall payloads | 57 / 57 | 62 / 61 |
| Nonempty candidate recalls | 11, across 9 runs | 0 |
| Note calls with successful save receipts | 61, across 39 runs | 75, across 42 runs |
| Full-patch `show` calls | 0 | 2; both explicitly rejected as evidence withheld |
| Nonempty recalls containing a truncated patch preview | 7, across 6 runs | Not applicable |

All 13 candidate entries in the 11 nonempty memory responses were explicitly
marked **`currently_applied=false`**, with baseline fingerprints and historical
failure warnings. Notes and recall dispatch are demonstrably functioning in
this revision. This is different from V3's zero-note observation and should
not be collapsed into that earlier failure.

**But the useful treatment exposure is sparse:** 36/45 memory runs receive
no nonempty saved-candidate recall. Only one of the nine candidate-exposed
runs resolves. This is **not** evidence that recalled candidates cause failure:
candidate recalls happen after a rejection/retry, so those cases are selected
for difficulty and earlier failure. There is also no cross-task example bank;
every ledger belongs to one task workspace.

#### New preservation evidence: OpenAPI repair reached, then damaged

In `M_memory/round_3/fastapi_14463`, successful edits at steps 5, 8 and 11
replace the shallow response copy with `copy.deepcopy(additional_response)`
and add `import copy` without removing the typing imports. I replayed those
**exact successful replacements on the changed spans** from the passing
control's patch. Their net changed spans equal the final patch of
`N_none/round_4/fastapi_14463`; both task prompts also hash identically.
The [verification receipt](Outputs/e4b_task_memory_kaggle_20261115_v9_review/intermediate_span_check.json)
records the scope: unknown unchanged spans are placeholders, and this is
**not an independently regraded intermediate workspace**.

The [raw memory trace](Outputs/e4b_task_memory_kaggle_20261115_v9_review/memory_results/M_memory/round_3/fastapi_14463/traces/trace_fastapi_14463.json)
then shows:

- Steps 12-13 reissue the already successful step-11 replacement and receive
  `old_string not found`. Step 16 reads the source and visibly returns the
  already-present `copy.deepcopy(...)` line.
- The run nevertheless repeats stale replacements. Across the trajectory,
  27 failed calls have the exact argument object of an earlier successful edit.
- Later successful edits add duplicate `import copy` statements and replace
  the `from fastapi.utils import (` line with another import, leaving its
  indented imported names orphaned.
- The final task test fails collection with
  [an `IndentationError`](Outputs/e4b_task_memory_kaggle_20261115_v9_review/memory_results/M_memory/round_3/fastapi_14463/test_outputs/fastapi_14463.log).
  The run also ends with the recorded context-window error.

The other memory repeat finds the same deep-copy repair but replaces the
entire typing import with `import copy`; its final test fails with
[`NameError: Any is not defined`](Outputs/e4b_task_memory_kaggle_20261115_v9_review/memory_results/M_memory/round_1/fastapi_14463/test_outputs/fastapi_14463.log).
Both controls preserve imports, make the small copy change, and resolve;
the [round-4 task output](Outputs/e4b_task_memory_kaggle_20261115_v9_review/memory_results/N_none/round_4/fastapi_14463/test_outputs/fastapi_14463.log)
reports one passing test.

**Why this matters to memory:** the failed round-3 run never reaches the
gate. Our [candidate recorder](colab_fasteval/arms_memory_kaggle_v8/M_memory/skills/submit-gate/scripts/check.py#L169)
is invoked at gate finalization, not after successful source edits inside
the fixer. Therefore the promising step-11 state never becomes a saved
candidate. The current ledger does not cover this observed preservation
failure. This supports testing *working-state/candidate protection*, not
claiming that the existing ledger has already produced a gain. It also
does not establish forgetting, actual compaction, or a causal replay result.

#### The one candidate-exposed success: hyperlink repair survives a loop

In [M round 1, `rich_3454`](Outputs/e4b_task_memory_kaggle_20261115_v9_review/memory_results/M_memory/round_1/rich_3454/traces/trace_rich_3454.json):

1. Step 4 successfully adds `@` to the URL regex.
2. The fixer also changes a protected test; the gate rejects and rolls back
   that candidate at step 12.
3. Step 14 returns the saved source diff, test-change rejection and explicit
   rolled-back state. Step 16 successfully reapplies a source-only `@` change;
   step 17 saves a note. This is observed retry recovery after useful recall,
   **not proof that recall caused it**: both control repeats also resolve.
4. Instead of terminating, the fixer makes 35 failed edit calls over the full
   trajectory, including stale anchors after its successful edit. Step 54
   still reads the already-correct source. There is no full-patch `show` call,
   second gate call or native `submit_patch` call.
5. The surviving source-only final patch is graded resolved;
   [83 task tests pass](Outputs/e4b_task_memory_kaggle_20261115_v9_review/memory_results/M_memory/round_1/rich_3454/test_outputs/rich_3454.log).

The other memory repeat never successfully edits the regex: it repeatedly
invented suffixes such as `\\b`/`\\n` in the old-string anchor, makes 46 failed
edits, and ends with no patch and a context error.

This distinction is important: **reached and retained a useful candidate**
versus **never applied the edit**. Also, native submission absence is not
automatically a scored failure in this harness: this very run resolves
without a native submission call. A failed submission followed by a damaging
edit is a specific risk, not a universal explanation for every failure.

#### Relevant evidence can be delivered but still misapplied

- **`rich_3882`, M round 3:** the first patch invents
  `Console.is_markup_enabled()`. The gate and saved recall explicitly expose
  its `AttributeError`, discarded patch and rolled-back state. The retry
  adds a different-signature `on_validate_error` method earlier in the class;
  the existing later definition remains. Regression tests accept it, but
  the [actual task test](Outputs/e4b_task_memory_kaggle_20261115_v9_review/memory_results/M_memory/round_3/rich_3882/test_outputs/rich_3882.log)
  still prints literal `[prompt.invalid]` markup and fails. N round 2 changes
  the existing call to `self.console.print(Text.from_markup(str(error)))`
  and resolves. Useful negative evidence reached the retry, but did not
  produce a contract-correct patch.
- **`rich_3518`:** memory repeats change `Column.highlight` from `False` to
  `None`, triggering an existing equality assertion. The recall explicitly
  contains that rejection and the saved change; the retries mostly revisit
  the same default change and terminate on context errors. N round 2 leaves
  that default intact and changes the column construction/inheritance
  behavior, then resolves. The distinguishing lesson is *apply inheritance
  at the right lifecycle point*, not merely remember a failed assertion.
- **`rich_4077`:** both arms have one solve and one failure. The successful
  traces edit `file_proxy.py` and explicitly delegate `isatty`; failed
  traces pursue `console.py` exception handling. The M round-3 winner reads
  the proxy after several console reads, then makes the forwarding edit.
  It receives no nonempty candidate recall. This repeats the historical
  localization/contract pattern, not a newly established memory gain.
  Its patch also replaces `__getattr__` with `isatty`, whereas the control
  winner adds `isatty` without removing generic delegation: a passing task
  label alone does not make every winning patch an equally safe training donor.

#### The memory-only solve issues have substantive differences, not attributed gains

The three issues solved in memory but neither control repeat are:

| Issue | Observed winning decision | Contrasting control behavior |
|---|---|---|
| `fastapi_14458` | Guard class objects as non-generator/non-coroutine dependencies across all three detection properties. | Broader detection rewrites pursue class `__call__` behavior; one repeat overflows. |
| `fastapi_9425` | Handle both `type(None)` and the string `"None"` in typed return annotation resolution. | One edits response-body routing; the other handles `type(None)` but omits the string form. |
| `rich_2725` | Reorder middle/footer segment tuples at the rendering consumer in `table.py`. | One overflows without an edit; another changes the producer in `box.py` and times out. |

Their successful memory traces have **zero nonempty candidate recalls**.
These examples show that exact contract coverage and the right edit boundary
can turn failures into solves; they do not demonstrate that retrieved memory
made those decisions happen. A future pattern bank or training curriculum
could teach those mechanisms on independent issues, but must exclude related
evaluation answers and validate clean donor patches.

#### Repeated-action and runtime failures remain measurable on both arms

Across all roles in the 93 graded traces:

| Observable | Memory | Control |
|---|---:|---:|
| Source/test `edit_file` calls | 414 | 388 |
| Failed edit calls | 313 | 275 |
| Failed calls repeating an already failed argument object in that run | 228 | 189 |
| Failed calls repeating an earlier successful argument object | 127 | 116 |
| Recorded context-window failures | 8 | 8 |
| Recorded 30-minute agent timeouts | 4 | 8 |

Repeated counts are events, not distinct bugs, and unequal cohorts do not
establish comparative efficiency. Context errors again report the same
27,769 input plus 5,000 output request against a 32,768 context limit;
this is not proof that the memory payload caused the overflow.

The invalid control recall audit is specifically `fastapi_14077` round 4:
its final recall request returns **BudgetExceeded at 80/80 calls**, with no
stdout payload. It is not evidence of broken recall parsing or dispatch.
Gate acceptance also remains a proxy: 14/29 memory runs and 13/31 control
runs with an accepted gate still fail actual task grading.

#### What this forensic justifies next

The important result is **not a net-score breakthrough**. It is a much more
specific failure model:

1. The agent sometimes reaches a matching useful source candidate, then
   repeats stale edits or damages unrelated imports before finalization.
2. Gate-only candidate capture misses those intermediate states.
3. Returned candidate evidence is sparse and its truncated previews are
   never expanded in the memory arm.
4. Even complete failure evidence can be used at the wrong semantic boundary.

Continue memory work, but test the relevant intervention: explicitly
fingerprint and protect successful working states; distinguish "old anchor
gone because the requested new code is already present" from "edit never
applied"; expose the decisive changed spans/contract/failure scope; and
stop stale re-edit loops before they destroy a candidate. Do not silently
report an edit as successful without verifying the current source.
Any execution changes must be symmetric in a new baseline, separately
preregistered and task-paired before drawing score conclusions.

For LoRA, these traces motivate training **state-to-next-action and exact
evidence use**, rather than merely repeating a recall call that is already
performed first in 118/118 observed fixer invocations. No new training job,
adapter improvement or GPU launch follows from this report.

### Paper Track review: what transfers to our agent (2026-11-15)

I reviewed five relevant Kaggle writeups and the public verification paper below,
including the attached reproduction code behind the largest claimed repair gain.
These are author-reported findings, not experiments we independently reproduced.
**The useful common theme is evidence selection and preservation, not a demonstrated
E4B memory or LoRA solve-rate breakthrough.** Localization, context admission,
diagnostic integrity and actual repair are different endpoints.

#### 1. Found Is Not Fit: finding a file is not admitting its evidence

[Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/new-writeup-1791032888799).
This CPU study audits 57 SWE-bench Lite issues across 12 repositories. It reports
roughly 63-65% top-five target recall, but only about 40-47% target admission under
a 64-KiB whole-file context policy. Twelve target files exceed that budget by
themselves, so even oracle whole-file selection has a 45/57, or 78.9%, ceiling.
Chunking and import diffusion have uncertainty intervals including zero.
There is **no Gemma inference or end-to-end repair experiment**, and a byte budget
is not our tokenizer's token budget.

**Connection to our traces:** `fastapi_14492` already supplied a concrete example:
the unrestricted, truncated grep did not return the requested tutorial path,
whereas a focused search did. A saved candidate whose useful diff is outside
the preview has the same delivery problem. A retrieval hit or successful
`recall` call does not establish that the discriminating evidence reached the
model. Measure the actual returned source/diff spans and native token costs.

#### 2. CodeGraph-Loc: concise symbols beat a graph-first assumption

[Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/codegraph-loc-does-code-graph-structure-help-gemma).
The dataset contains 300 Lite bugs; the reranking experiment conditions on the
278 whose gold file appears in a fixed 30-file candidate pool. Full-repository
BM25 Hit@1 is 45.7%; naive import-graph PageRank lowers it to 41.0%.
For the reported Gemma 26B-A4B, conditional reranking is 71% with paths, 75%
with symbols, and 76% with symbols plus graph. For 31B it is 76%, 80%, 78%.
There is one run per Gemma condition, and the served checkpoint is not established
as identical to our packed E4B. These are **file-selection rates, not repair rates**.

**Implication:** a compact record containing a path, qualified symbol, exact
behavioral contract and relevant source span is a better-supported next
representation to test than dumping an entire graph or transcript. This does
not justify rebuilding localization that our previous runs already solved,
nor does it show that symbols alone fix `rich_4077`: one failed trajectory
encountered the relevant file but chose the wrong edit location.

#### 3. Missing edges: audit the current tools, not an old description

[Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/missing-edges-an-audit-of-the-code-graphs-behind).
The author audits 127 released graphs and reports 14-21% runtime-call recall
for the released graphs versus 62-69% for rebuilt graphs across FastAPI, Rich
and Requests. This is coverage of observed calls, not a model solve-rate gain;
the tool audit explicitly concerns **swegemma 0.2.7**.

Our inspected extracted harness already has
[fallback node-name resolution and case-insensitive relation matching](harness_src/x/swegemma/graph/graph_utils.py#L529).
It still merges incoming/outgoing neighbors and alphabetically caps the result.
The [embedding path](harness_src/x/swegemma/graph/embedding_utils.py#L388)
uses cached embeddings and symbol-key fallbacks, not an unrestricted semantic
text encoder. Therefore we should not repeat the old exact-name-only or
uppercase-edge complaints as verified current defects. Verify the actual
installed wheel and graph on each experiment before teaching tool behavior.
An empty graph lookup is not evidence that the relevant dependency is absent.

#### 4. Tests as Search Signals: useful hypothesis, no measured gain

[Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/new-writeup-1790970232902).
The author explicitly presents a proposed protocol, with no benchmark runs,
model outputs or hardware measurements. The proposal uses failure identifiers,
assertions and traceback paths to reseed bounded retrieval and replace stale
excerpts. It is a sensible way to connect test feedback to a memory lookup,
but **not empirical evidence that the policy improves E4B**.

For us, the retained evidence must also identify what was tested: task commit,
candidate hash, command, exit status, failing assertion and whether the candidate
is currently applied. Our gate's rejection of the requested `fastapi_14492`
change shows why "test failed" cannot automatically invalidate a task-compliant
candidate or become an unqualified negative training label.

#### 5. The large graph-plus-LoRA headline is not reproduced by its attachment

[Local SWE-Agent writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/new-writeup-1790672833894)
claims a 14.2% to 46.0% repair improvement, 5,000 synthetic traces and
rank-16/alpha-32 training. In the attached
[pipeline.py](https://storage.googleapis.com/kaggle-forum-message-attachments/3529973/51902/pipeline.py),
the `apply_unified_diff` tool branch returns a fixed success/test-pass message.
It does not apply the patch or execute tests; the attachment also does not
reproduce the claimed training or 150-issue repair evaluation.

**Conclusion:** that supplied reproduction is insufficient to substantiate
the headline. This is not a finding about the author's intent, and it does
not invalidate LoRA. It means we cannot use 46% as a target forecast, or copy
its scale and recipe on the strength of the claimed result. Require real
patch artifacts, commands, exit codes and task outcomes for our own work.

#### 6. Verifiable traceback compression: preserve assertions independently

[Public paper and verification resource](https://github.com/msingatullin/gemma-4-developer-agent/blob/main/paper/writeup.md),
linked to its Paper Track entry and executable notebook. Across 11 authentic
pytest logs, the author reports 72.01% fewer UTF-8 bytes while retaining selected
diagnostic markers. Its 88 format perturbations reveal that an older compressor
and its certificate could agree while losing evidence in 10 cases; an independent
guard retains the defined markers in all 88. These are correlated fixture
perturbations and marker checks, **not semantic-equivalence or repair proofs**.
A five-authentic-issue 31B pilot solves the same one issue with raw, compressed
and tail-only traces; compressed input uses 9.76% fewer API tokens than raw.
There is no established solve improvement or E4B transfer result for compression.

**Connection:** saving a note is no more proof of useful memory than a
compressor certifying its own output is proof of retained evidence. Audit
candidate identity, changed source lines, failure assertion and application
state independently of the memory writer. Do not equate shorter output with
better information or silently drop diagnostics when a budget is exhausted.

#### What changes in our plan, and what does not

1. **Do not interrupt the frozen V9 memory comparison.** Its task-local
   ledger question remains distinct from cross-task pattern transfer.
2. **Make evidence delivery measurable.** Record whether a retrieved candidate
   contains the relevant span, whether `show` exposes it, what action follows,
   and whether the same candidate survives retry and native submission.
   The existing `rich_3454` intermediate-candidate/submission failure is a
   more specific target than adding another generic "remember" instruction.
3. **For a separate experience-memory arm**, use compact, provenance-backed
   mechanism/contract/example records with held-out issues and equal-budget
   irrelevant-example controls. No reviewed paper supplies a validated E4B
   solve-rate gain for this exact design.
4. **Keep LoRA engineering and capability evidence separate.** The
   24-example recall/show pilot tests the packed-base gradient/export path;
   repeating an already compliant recall call is not a capability advance.
   A subsequent curriculum must train substantive evidence use or repair
   decisions and be tested through the actual served adapter. This pilot
   was interrupted during checkpoint staging by its monitoring connection;
   it has not established model loading, training or export.
5. **Do not blindly train the cached external corpus.** A CPU scan of
   `Outputs/intel_gemma_lora_kit/lora_external_A.jsonl` finds 14 trajectories
   from 14 repositories outside our four benchmark repositories. Under its
   cached `context_tokens` metadata and an exact native `call:edit_file{`
   completion filter, zero edit steps fit 4,096 tokens; only two fit 8,192.
   This is a preflight filter, not an E4B retokenization or independent regrade.
   The corpus therefore needs an explicit evidence-preserving representation
   and tokenizer audit before a short-context repair-training run. Preserve
   source licenses, revisions, teacher provenance and unverified success labels.

**Bottom line:** these papers strengthen the case for testing *usable,
correctly bound and preserved evidence*. They do not prove that our memory
intervention works, that memory is invalid, or that a LoRA headline transfers
to our leaderboard. The promising distinction is between having encountered
information and reliably using the right information to produce and retain
the right patch.

### Next evidence beyond the current engineering experiments

Build a provenance-preserving, deduplicated cohort of same-task, same-configuration
successes and failures. Inspect full traces and grade outputs for whether the relevant
example was available, actually read, applied, and retained through retries; distinguish
never found, found but misapplied, and correct candidate lost or restored. Blind-review a
sample and report ambiguous cases. Existing truncated console logs cannot prove the exact
model input or compaction behavior.

For a future preregistered experiment, independently test (1) preserving task-local
candidate/contract state and (2) supplying a compact prior repair pattern, with baseline
and equal-budget irrelevant/generic-content controls. Split by issue, exclude duplicate or
related solutions and all model variants of held-out tasks, check competition rules, keep
gate/model/budgets fixed, capture model-visible inputs and costs, and report per-task
regressions as well as gains. The 26 familiar tasks overlap the 129-task public corpus;
excluding their IDs alone is not sufficient leakage control. Establish per-task scheduling
and runtime feasibility before spending GPU time. This report does not register or
launch a new cross-task transfer experiment. V9 and the separate synthetic LoRA
compatibility pilot have their own registrations in the experiment log.

### Retractions and record preservation

The archived draft below is kept for provenance, **not as an actionable or verified
report**. Retracted claims include: "7,239 E4B attempts" as a clean census, the 100-task
ceiling and 76-task localization split, a selection prediction toward 26/26, categorical
claims that memory/skills/LoRA are closed or that retrieval must win, the claimed cause of
V3's zero writes, and memory being demonstrably slower in V7/V8. Partial timed-out passes
do not establish relative throughput or a paired memory effect. The previous report's
unverified source claims and rankings should not guide a build or launch.

<details>
<summary>Archived original draft: contains retracted claims; do not rely on it</summary>


**Date:** 2026-11-15
**Scope:** Pressure-test our task-memory work (what we built, what we measured, what we propose next)
against current published research on retrieval-augmented code repair and LLM agent memory.
**Context:** Gemma E4B (~4B effective) agentic SWE-repair agent on fastapi/rich/requests/httpx
tasks, run offline on Kaggle L4x4. Leaderboard top ~0.29; 31B ca5 0.20; our E4B pack1 0.06.

> Grounding note: claims below are tagged **[lit]** (from cited literature) or **[ours]** (from
> our own runs). Numbers from the literature are quoted from the sources in the Citations section;
> treat them as reported results, not independently reproduced by us.

> **2026-11-15 update — now pressure-tested against our own history (Section 10).** We mined
> **7,239 E4B attempts across 129 tasks** and **1,247 traces**. The data materially revises the
> lever ranking below: best-of-N + **reliable selection** has *enormous, quantified* headroom on
> our exact eval set, memory's A/B signal is **swamped by sampling variance**, and the bulk
> constraint is **raw model capability**, not localization. See Section 10 for the numbers; the
> original literature synthesis (Sections 1–9) is unchanged.

---

## 1. Executive verdict

1. **Our negative memory results are *consistent with the literature*, not an anomaly.** Naive /
   within-task memory frequently fails to help and can actively hurt. That is a repeatedly
   reported finding, not a sign we did something uniquely wrong. **[lit]**
2. **But "memory is invalid here" is NOT supported.** The specific sub-type we *propose*
   next — **cross-task retrieval of gold exemplars for a weak model** — is one of the
   better-evidenced wins in the literature, *because* weak models benefit from retrieval far more
   than strong ones. We simply never built that version. **[lit] [ours]**
3. **The single biggest SWE-repair lever in the literature is not memory at all** — it is
   **best-of-N sampling + test-based patch selection**. Our agent does ~1 attempt with a gate that
   false-accepts wrong edits. Fixing *that* is likely higher-value than any memory design, and it
   is complementary to memory. **[lit] [ours]**
4. Design constraints the research imposes on us: **curate ruthlessly, compress injection, prefer
   BM25, same-repo retrieval, and tell the model to treat exemplars as reference not gospel.**
   Ignoring these is how memory goes negative. **[lit]**

Bottom line: keep pursuing memory, but (a) pursue the *cross-task retrieval* version, (b) do it with
the literature's guardrails, and (c) run it **alongside** a sampling/selection fix, which the
evidence says is the larger lever.

---

## 2. What we actually built and measured (recap)

- **What we built:** a *within-task scratchpad*. It records the ≤3 retry candidates inside a single
  task and exposes them on retries. Every task starts with **empty** memory; there is **no
  cross-task accumulation, no retrieval across tasks, no learned transfer**. Our own deep audit:
  "no cross-task learned transfer was implemented; all 104 initial recalls empty." **[ours]**
- **What we measured:**
  - v3 (full, but with a *silently broken* note/show write-channel): memory **40/104** vs control
    **47/104**; memory won 0/4 rounds. **[ours]**
  - v5–v7: fixed the write-channel (notes now save) and the audit; v7 was the first run where the
    memory write channel actually functioned (18–33 note saves/pass vs **zero** before). **[ours]**
  - v7 main rounds timed out (protocol too slow); partial, confounded shared-task read: memory
    **6/19** vs control **9/19**; `show` calls = **0** everywhere. **[ours]**
- **Honest status:** we have tested a crippled, then a working-but-trivial, *within-task* scratchpad.
  We have **not** tested cross-task memory. The negative is on the weak version.

---

## 3. What the literature says

### 3.1 Retrieval helps code repair — and helps *weak* models most
- **CodeRAG-Bench** (CMU/CarperAI, arXiv:2406.14497): providing retrieved context yields large
  gains on hard coding tasks — **GPT-4o +27.4% on SWE-bench with gold documents**; best
  retrieve-then-rerank setup gives **+21 points over the no-retrieval baseline**. Crucially there is
  a **~9-point gap between retrieved and gold** context — retrieval *quality* is the bottleneck.
  They explicitly pick **StarCoder2-7B as "a weaker model that benefits the most from contexts."** **[lit]**
- **RACG survey** (arXiv:2510.04905): "strong models (e.g., GPT-4o) often gain little from retrieval
  on library-related tasks due to prior memorization, while **weaker models benefit more but risk
  context overload**, leading to verbose or erroneous outputs." Also: "RAG-based models surpass
  small fine-tuned models," and **RAG + fine-tuning combine** for further gains. **[lit]**
- **Implication for us:** a 4B model is squarely in the "benefits most from retrieval" regime — the
  opposite of my earlier "small-model ceiling" pessimism. But "benefits more *but risk context
  overload*" is a direct warning for a 4B context window.

### 3.2 BM25 is good enough — and offline-friendly
- Multiple studies in the RACG survey: "**BM25 retrieval achieves the best performance for code
  matching**"; "BM25 striking an excellent balance of simplicity and effectiveness"; "with the right
  embedding models, RAG achieves higher accuracy than fine-tuning alone, with **BM25 again striking
  an excellent balance**." CodeRAG-Bench shows BM25 competitive with neural retrievers on code. **[lit]**
- **Implication for us:** our offline BM25 choice (no internet, no embedding model needed on Kaggle)
  is *the* pragmatic and well-supported first cut, not a compromise.

### 3.3 Memory is NOT a free win — it can actively hurt
- **Experience-following empirical study** (arXiv:2505.16067): memory-augmented agents exhibit
  **error propagation** (a bad retrieved record is replicated/amplified) and **misaligned experience
  replay** (outdated/irrelevant memories hurt the current task). Adding noise to initial memory
  caused a **rapid performance drop within 500 executions**. **Selective add/delete** (not naive
  growth) recovered **+10% absolute**. **[lit]**
- **MemTrapBench / agent-memory evaluations** (2026): across two model families and five memory
  frameworks, **every memory strategy underperformed a no-memory baseline, the best still dropping
  >10%** — even when memory was stored and retrieved *correctly*. The fix that worked, **AdaptiveMem**,
  is *inference-time*: tell the model to recognize and discount a biasing memory. Also: a model
  already at its ceiling "gained nothing however the guidelines were dosed," while mid models "did
  best with a **compact core plus task-specific retrieval to limit token overhead**." **[lit]**
- **Implication for us:** our scratchpad losing (40 vs 47) is *exactly* what this literature
  predicts for naive memory. The lesson is not "stop" — it is "**curate, compress, and prompt the
  model to discount**," which we never did.

### 3.4 The dominant SWE-repair lever is sampling + test-based selection, not memory
- **Agentless** (review of Xia et al.): a fixed localize → repair → test pipeline. Its gains come
  from **sampling many patches and selecting by tests**, *not* from localization quality (it is
  *below* several baselines at file-level localization). Ablation: majority-vote **25.67%** →
  + regression tests **27.00%** → + reproduction tests **32.00%**. **[lit]**
- **SWE-bench leaderboard dissection** (arXiv:2506.17208): top Lite ~48% (Claude 3.5 Sonnet / GPT-4),
  Verified up to ~68%. Systems like **SWE-Fixer fine-tune Qwen2.5 twice** (one retriever, one patch
  editor) and "query the LLM to generate a repair based on the top-5 retrieved files, **retrying
  until a valid patch**." **[lit]**
- **Kimi-Dev** (arXiv:2509.23045): "structured Agentless training induces **transferable skill
  priors** (localization, repair, self-reflection)," reaching **60.4% SWE-bench Verified** at 72B and
  enabling efficient SWE-agent adaptation. Supports the LoRA/skill-prior path. **[lit]**
- **Implication for us:** our gate that false-accepts a wrong first edit and terminates retries is
  the *weakest* version of the single most important lever. Best-of-N + test-based selection is
  likely worth more than memory, and it is independent of it.

### 3.5 Procedural / experiential memory precedents (what "good" looks like)
- **Reflexion:** store natural-language self-critiques as episodic memory; HumanEval pass@1
  **67% → 91%**. Language feedback carries more signal than scalar reward. **[lit]**
- **Voyager:** a **skill library** (reusable code) as long-term memory → 3.3× more items, 15× faster
  skill acquisition in Minecraft. **[lit]**
- **ExpeL:** retrieve offline **successful *and* failed** trajectories as in-context demonstrations
  without weight updates. **[lit]**
- **Implication for us:** the winning memory stores *procedural, curated, high-signal* artifacts
  (critiques, reusable code, gold trajectories) — not raw scratch state. Our gold-patch corpus is a
  good source of exactly this.

### 3.6 Test overfitting caveat
- **Investigating Test Overfitting on SWE-bench** (arXiv:2511.16858): patches that pass observed or
  auto-generated tests can still miss cases or break functionality. **[lit]**
- **Implication for us:** whatever selection/gate we build, "passes the test" ≠ "correct." Our deep
  audit already found gate false-accepts; the literature confirms this is a general hazard.

---

## 4. Pressure-test: our proposed design vs the evidence

Proposed design (recap): offline **BM25 over the 129-task gold corpus** (fastapi 67 / rich 48 /
requests 13 / httpx 1; **all with gold patches**), same-repo preference, inject top-k solved
siblings as **compressed "contract cards"** (changed lines + message/contract pattern + file), with
strict leakage control (for the 26 local eval tasks, retrieve only from the other 103). **[ours]**

| Design choice | Research verdict | Action |
|---|---|---|
| Retrieval for a 4B model | **Supported** — weak models benefit most (2406.14497, 2510.04905) | Proceed |
| Offline **BM25** | **Supported** — best balance for code matching (2510.04905) | Proceed |
| **Cross-task** exemplars (vs our scratchpad) | **Supported** — ExpeL/Voyager/Reflexion; the version that works | Switch to this |
| Inject **full 6.7k-char gold diffs** | **Challenged** — context overload for weak models (2510.04905) | Use **contract cards**, cap tokens |
| Naive store growth | **Challenged** — error propagation (2505.16067); memory can hurt (MemTrap) | **Curate** (gold only); selective add |
| Treat exemplar as gospel | **Challenged** — correct memory can still distort (MemTrap) | Add **AdaptiveMem-style** "discount" prompt |
| Same-repo retrieval | **Supported** — library-specific retrieval helps most (2406.14497) | Keep repo filter |
| Memory as the *primary* lever | **Challenged** — sampling + test-selection dominates (Agentless) | Pair with best-of-N + selection |

### What this changes about our plan
- **Keep:** BM25, cross-task gold exemplars, same-repo filter, leakage split (103 → 26),
  contract-card compression, three-arm A/B (baseline / scratchpad / retrieval).
- **Add (from the literature):**
  1. **Curation gate** on the store — gold patches only; drop over-long/multi-file outliers that
     would overload context (median problem statement 418 chars is fine; 10k-char outliers are not).
  2. **Discount prompt** — explicitly instruct the fixer that an exemplar is a *reference pattern
     from a different issue*, to be adapted, not copied (counters MemTrap-style distortion).
  3. **Token budget cap** on injected context (e.g., ≤ ~1.2k chars/exemplar, k=2) — directly
     mitigates the "weak model + context overload → verbose/erroneous" failure.
  4. **A retrieval-quality probe** — measure retrieved-vs-ideal exemplar overlap offline before
     spending GPU, because the literature's 9-point retrieved-vs-gold gap says *retrieval quality is
     the bottleneck*, not the idea.

---

## 5. Reconciling our results with the literature

- **"Memory lost for us" (40 vs 47)** ⇄ **"naive memory underperforms no-memory by >10%"** (MemTrap,
  2505.16067). Consistent. Our result validates the literature; it does not indict retrieval memory.
- **"show = 0, initial recalls empty"** ⇄ our store had **nothing cross-task to retrieve**. The
  channel was starved of content, so there was nothing for the model to use. The literature's wins
  all assume a *populated, curated* store.
- **"memory arm slower"** ⇄ **"weak models benefit but risk context overload / verbosity"**
  (2510.04905). More injected text = more latency and more distraction. Compression is mandatory.
- **"gate false-accepts wrong first edits"** ⇄ **Agentless shows test-based selection is the main
  lever**; we are doing the weakest form of it. This is the clearest high-value fix, memory aside.

---

## 6. Where memory ranks among our levers (evidence-weighted)

1. **Best-of-N sampling + test-based patch selection** (Agentless: +6.3 pts from selection alone).
   Highest evidence, independent of memory, directly targets our gate false-accept failure. **[lit]**
2. **Cross-task retrieval memory (gold exemplars, curated, compressed)** — strong evidence *for weak
   models*, with explicit guardrails. The version worth building. **[lit]**
3. **LoRA / skill-prior fine-tuning** (Kimi-Dev, SWE-Fixer) — strong, but higher compute/data lift;
   **combines** with retrieval rather than competing. **[lit]**
4. **Within-task scratchpad (what we built)** — weakest; keep only as the control arm. **[ours]**

A gold run almost certainly *layers* 1–3. The competition "wall" teams hit is usually treating these
as either/or and under-investing in sampling+selection.

---

## 7. Risks & mitigations (carried into the build)

| Risk | Source | Mitigation |
|---|---|---|
| Context overload on 4B → verbose/wrong | 2510.04905 | contract cards, k=2, hard token cap |
| Copying an exemplar that doesn't fit | MemTrap, 2505.16067 | "adapt not copy" discount prompt; same-repo + similarity threshold |
| Error propagation from bad store entries | 2505.16067 | gold-only store, curation gate, no self-write of unverified patches |
| Retrieval quality is the real bottleneck | 2406.14497 (9-pt gap) | offline retrieval-quality probe before GPU |
| Test overfitting in selection | 2511.16858 | prefer regression + reproduction tests; never equate "tests pass" with "correct" |
| Memory latency eats the GPU budget | ours (v7 timeout) | compression; precomputed offline index; lean protocol (v8) |

---

## 8. Recommended next steps

1. **Let v8 finish** → clean baseline-vs-scratchpad number (the denominator). **[in progress]**
2. **Build (CPU, offline):** BM25 index over the 129 gold patches; contract-card renderer; leakage
   split; exemplar injection into the fixer prompt; "adapt-not-copy" discount text; token cap.
3. **Offline retrieval-quality probe:** for each of the 26, does top-k retrieve a *same-repo,
   same-pattern* sibling? If retrieval is poor, fix retrieval before any GPU spend.
4. **Add a fourth arm later:** best-of-N + test-based selection (the highest-evidence lever), to run
   against/with retrieval.
5. **A/B (one GPU run):** baseline / scratchpad / **R_retrieval** on the 26, leakage-safe, lean
   protocol, with the guardrails above.
6. **Only then** consider a small edit-only LoRA, trained to combine with retrieval (per SWE-Fixer /
   Kimi-Dev), with isolated evaluation.

---

## 9. Citations

- **CodeRAG-Bench: Can Retrieval Augment Code Generation?** arXiv:2406.14497. Retrieval gains on
  SWE-bench (GPT-4o +27.4% gold docs; +21 retrieve-rerank over no-retrieval; 9-pt retrieved-vs-gold
  gap); StarCoder2-7B "benefits the most from contexts"; BM25 competitive.
- **Retrieval-Augmented Code Generation: A Survey (Repository-Level).** arXiv:2510.04905. Strong
  models gain little (memorization); weak models benefit more but risk context overload; BM25 best
  balance; RAG can surpass small fine-tuned models; RAG+FT combine.
- **How Memory Management Impacts LLM Agents: An Empirical Study of Experience-Following Behavior.**
  arXiv:2505.16067. Error propagation; misaligned replay; noise → rapid degradation; selective
  add/delete → +10% absolute.
- **MemTrapBench / agent-memory evaluations** (2026 summary, llm-digest.com). Every tested memory
  framework underperformed no-memory by >10% even with correct retrieval; AdaptiveMem inference-time
  discount; mid models prefer compact core + task-specific retrieval; ceiling models gain nothing.
- **Agentless: Demystifying LLM-based Software Engineering Agents** (review). Gains from sampling +
  test-based selection, not localization; majority-vote 25.67% → +regression 27% → +reproduction 32%.
- **Dissecting the SWE-Bench Leaderboards.** arXiv:2506.17208. Top Lite ~48%, Verified ~68%;
  SWE-Fixer fine-tunes Qwen2.5 twice (retriever + editor); retry-until-valid-patch.
- **Kimi-Dev: Agentless Training as Skill Prior for SWE-Agents.** arXiv:2509.23045. Transferable
  skill priors; 60.4% SWE-bench Verified (72B).
- **Investigating Test Overfitting on SWE-bench.** arXiv:2511.16858. Tests-pass ≠ correct.
- **Reflexion** (episodic language-reinforcement memory): HumanEval pass@1 67% → 91%.
- **Voyager** (skill library as long-term memory): 3.3× items, 15× faster skill acquisition.
- **ExpeL** (retrieve offline success/failure trajectories as in-context demonstrations).
- **MemGPT / Mem0** (tiered external memory; conflict-aware updates) — architecture precedents.

---

## 10. Pressure-test against our own history (7,239 E4B attempts, 1,247 traces)

Mined all local runs under `Outputs/` (285 `task_results.jsonl`, 1,247 traces), E4B only
(31B excluded; it had only 9 single-shot rows). "resolved" here is the **harness grade** (apply
agent patch + task `test_patch`, run hidden tests), i.e. official-style, not the agent's own gate.

### 10.1 There is a hard model-capability ceiling
- **100 of 129 tasks were NEVER solved** in 7,239 attempts. Only **29 were ever solved**; of tasks
  attempted ≥5×, only **2 solve reliably**, **27 are flaky**, **100 never**.
- Mean per-attempt harness solve rate **0.369**, but **oracle "solved-ever" only 0.225** — the
  solves concentrate in a few tasks; most are unreachable at any sampling depth. **[ours]**
- **Reconciles with [lit]:** matches the "weak model has a real capability gap" regime. Neither
  memory nor sampling can manufacture solutions for the 100 — that is **LoRA / capability territory**.

### 10.2 The failure mode is REASONING, not localization (tempers the retrieval case)
- Of the 100 never-solved tasks, **76 DID edit the gold file at least once and still failed**
  (reasoning/contract ceiling); only **24 never found the gold file** (localization). Solved-ever
  tasks touched the gold file 93% of the time. **[ours]**
- **Implication:** retrieval's strongest, best-evidenced lever — the **localization hint** — can
  only address ~**24/129** failures. The other 76 reached the right code and still could not write a
  passing fix. Exemplar **contract cards** might help a slice of those (exact message/API shape), but
  most are genuine 4B reasoning limits. **Retrieval memory upside here is real but bounded** — it is
  NOT a silver bullet, and our data is more sobering than Section 4's table implied.

### 10.3 Best-of-N + reliable selection has ENORMOUS headroom — on our exact eval set
- On the **26 A/B tasks** (the set we score memory on): **solved-ever 26/26**, **25/26 flaky**,
  mean **231 attempts/task**. Yet a single pass solves only ~**5–11/26** (v7/v8 partial). The gap
  between per-pass (~19–42%) and oracle (**100%**) is the selection/sampling headroom. **[ours]**
- Across all 129: of 27 flaky tasks, the solve-rate bands are ≤10%: 7, 10–30%: 7, 30–50%: 5, >50%:
  8 → **13 flaky tasks at >30%** are **cheap best-of-N wins** (a handful of samples + reliable
  test-based selection captures them). **[ours]**
- **Reconciles with [lit]:** this is exactly the Agentless finding (sampling + test-based selection
  is the dominant lever) — and our numbers show the headroom is larger here than memory's effect.

### 10.4 This explains why the memory A/B has been inconclusive
- With **25/26 A/B tasks flaky**, a single 4-round pass is mostly measuring **luck**. The memory-vs-
  control deltas we have (v3 40 vs 47; v7 partial 6 vs 9) are **within the run-to-run variance** of a
  25/26-flaky set. We have been trying to detect a small memory effect through a very noisy ruler. **[ours]**
- **Consistent with [lit]:** naive memory's effect is small and easily swamped; MemTrap/2505.16067
  show it can even be negative. Our inability to see a clean positive is expected.
- Secondary confirmation: in **both** v7 and v8 the memory arm completed **fewer** tasks per fixed
  time than control (v8: memory 18–19/26 vs control 23/26), matching "weak model + injected context
  → slower/verbose" (2510.04905). **[ours]**

### 10.5 Revised, evidence-weighted lever ranking (supersedes Section 6 for our setup)
1. **Reliable test-based selection + modest best-of-N.** Our own data: 26/26 A/B solvable, 25/26
   flaky, 13 tasks >30% solve rate, per-pass only 5–11/26. This is the **largest, cheapest, most
   certain** lever and it is CPU/analysis-heavy, not GPU-heavy. The agent's gate false-accepts are
   literally discarding correct patches we already generate. **[ours + lit]**
2. **LoRA / capability lift.** 100 never-solved + 76 reach-and-fail point to a raw capability gap
   that only weight-level change can move (Kimi-Dev, SWE-Fixer). **[ours + lit]**
3. **Cross-task retrieval memory.** Bounded but real: ~24 localization failures + a slice of the 76
   contract failures. Best run **with** reliable selection, and only with the Section 4 guardrails
   (contract cards, token cap, discount prompt, curation). **[ours + lit]**
4. **Within-task scratchpad.** Keep only as the control arm. **[ours]**

### 10.6 What this means for the running experiment
- **v8 timed out again** (full 104/arm is infeasible even lean: a single 26-task pass still needs
  >1800s; memory slower than control). More importantly, **10.3–10.4 show the 104/arm memory A/B is
  low-value**: even run perfectly, it is measuring a small effect against 25/26-flaky noise.
- **Recommendation:** stop re-pushing the full memory A/B. Redirect to (1) a **selection harness**
  (best-of-N + regression/reproduction-test selection) measured on the same 26 — our data predicts a
  large lift from ~5–11 toward 26 — and keep building the **retrieval store** to layer on top. This
  is not abandoning memory; it is sequencing by evidence, and the evidence is our own.

### 10.7 Caveats
- "resolved" is harness grading, which can still **test-overfit** (2511.16858); a few flaky "solves"
  may be weak-test artifacts. That strengthens, not weakens, the case for **reliable** selection.
- Attempt counts are uneven (score tasks ~224–233, others fewer); flakiness bands are most reliable
  on the heavily-sampled tasks. Directionally robust, not a significance test.

</details>

