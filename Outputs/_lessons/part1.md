# Lessons part 1: GEMMA_EXPERIMENT_LOG.md lines 1-6500 (2026-10-01 to ~2026-10-11)

Method note: I read the top-of-file standing truth in full, the heading index for the whole range, a keyword scan (CORRECT/RETRACT/WRONG/ROOT CAUSE/OOM/crash/timeout etc.) over all 6,500 lines, and the full text of the key sections (v1 run, v9 retraction, v10 non-reproducibility, forum bugs, inline_snapshot, v21/v22). Sections I only saw through the keyword scan are marked "(scan)". Line numbers are the log's. "Inference" marks my reading, not the log's statement.

## 1. TIME SINKS

- **Sibling-conformance method (Exp 1-3, v1, v2).** The opening thesis ("74% of gold fixes have a sibling donor") drove the design of v1/v2 and the first LB submission. It was retracted on the same day (2026-10-01) once the real per-task graphs were loaded: true coverage was ~12% lenient, 3-5% strict. (L406-450, L1-L~330 Exp 1/3 text; retraction in "RETRACTS Experiment 1" section, before L406)
- **Local 12B/E2B/Ollama/GGUF specialist-LoRA saga (2026-10-02 to 10-03, ~L1718-L2830).** About 1.5 days went into local QLoRA stacks, HF-eval throughput, GGUF conversion, adapter A/Bs and dose-response sweeps. Final results: specialist E2B/12B adapters were all worse than base, and the "12B regresses" verdict was retracted because the base was Ollama's blob, not ours. (L2014, L2285, L2328, L2680, L2745)
- **Three consecutive E2B SFT-format bugs.** Prose targets caused narration, raw role-labelled text caused immediate `<eos>`, and the correct template then hit E2B capacity limits. The log itself says "iterating formatting bugs, not testing the hypothesis". (L2186-L2269, esp. L2210-2212)
- **Prompt-lever treadmill v3 to v20 (10-02 to 10-10).** Eighteen single-variable prompt/budget variants, each a Kaggle GPU run on a 5-6 task sample, produced one repeatable rich resolve (rich_4077) and never beat v6 = 0.12. The log's own conclusion at L5340-L5382 is "budget/prompt tuning EXHAUSTED". (consolidated table L~170-195; L5340, L5782, L5842)
- **Commitment-LoRA gates v19-LORA, v2 (all-linear) runs #1-#5 (10-11).** Training plus five gate runs ended in "NULL at every usable strength"; run #1 was invalid (wrong adapter wired), run #3 overbaked. A pressure-test then rated the v3 commitment LoRA RED. (L5882-L6105)
- **v21 "kill both interface walls" gate (10-11).** One GPU gate removed edit_file/read_file in favour of run_command heredocs/sed. It failed because the real killer was 15 calls of reads (search-death), not the interface. (L6284-L6370)
- **Hypothesis chains built on a single trace.** The "serialization is THE root cause" claim came from one live rich_4079 trace and was corrected the same day with a 66-trajectory tally. Each one-trace claim cost a plan rewrite. (L6197, L6226-6235)
- **Dev runs on a 6-task sample that stacked the hardest task types.** v7/v8 "flat/regressed" readings were partly a sample artifact (rich_4076 wrong file, rich_4079/fastapi_15661 hard). Several days of A/B reads were on a sample that could not discriminate. (L4063-L4085)
- **Daily-slot waste.** The CPU packaging notebook submit_v15_cpu burned a daily scored slot on a zip with no agent run behind it (ref 56896956, "structurally ~0"). A v12 submit was rejected 400 Bad Request because an earlier upload was still PENDING. (L5305, L4871, L4899)
- **Weekly GPU quota spent without validated output.** The log notes ~11.5 dev GPU-hrs left at v12 time, a 30 GPU-hr/week Kaggle budget, and "45h/week" burned by reloading the 18 GB model on each Kaggle run. The Colab fast-eval pipeline was a response. (L3635, L4865, L5303-L5330)
- **Literature and forum-intel entries that did not change decisions** (Plastic Surgery Hypothesis, TFD-Agent, theprint 2B collection, Agentless-style research). They produced "INSPIRATION not replication" corrections, not experiments. (L1508-L1665, L2594, L3351; scan; inference on value)

## 2. INFRASTRUCTURE FAILURES

- **v1 loop bugs: submit_patch spam, /tmp path jail, write_file `filepath` omissions, 5-min wall.** The model called submit_patch 20-40x, fought `/tmp` ("Path traversal detected") and failed write_file 6x until timeout. Fixes were prompt rules in v2/v3. (L478-L535, esp. L498-L510)
- **Raising max_tool_calls 25 to 40 (v2) pushed 4 of 6 tasks into the 5-min timeout.** Scored 0.10 at LB but regressed locally; "I changed the wrong variable". Fix: v3 tightening, zero timeouts, 6-task mean ~248 s. (L560-L645, L788-L811)
- **Ollama/llama.cpp tooling.** Ollama gave wrong tool-call behaviour and tensor-count errors on the MoE GGUF, so the local backend was switched to llama-server with `--jinja`, `-c 32768 --parallel 1`, and ASCII-safe prints because cp1252 crashed on an emoji after success. (L878-L930; scan)
- **Local harness bug: read_file injected `N: ` line-number prefixes** into content. Fixed; three of the author's earlier claims were retracted. (L1140-L1183)
- **cp1252 reader-thread crashes in the HF eval path** (git() missing encoding, `resolve_path` int crash) blocked 12B eval; fixed. (L2061, L2353-L2355; scan)
- **GGUF base mismatch.** Serving our adapter over Ollama's `gemma4/12b` blob (wrong sha vs the correct one) made the adapter emit `1`-collapse. Rule recorded: "NEVER serve our adapter over Ollama's blob". Cost: all GGUF-path adapter conclusions retracted. (L2680-L2790, esp. L2745-L2767)
- **Local `verify()` did not match the harness scoring rule**, corrupting the local judge for every task. Left open at L4185 with the instruction to use `swegemma eval` before trusting local numbers. (L4093-L4115, L4185)
- **Track A 31B QLoRA OOM at step 16/48** (GPU0 pipeline shard 14.56 GiB, 758 MiB over). Fixed with halved maxlen, `max_memory` caps, 40 GiB CPU spill and per-12-step checkpoints; Stage-1 then PASSED. Resumable trainer (RULE A) became reusable. (L3829-L3897, L4147, L4191)
- **Wheelhouse/competition mount path differs between interactive and batch Kaggle sessions** (`/kaggle/input/...` vs `/kaggle/input/datasets/metric/...`; no `/competitions/` segment interactively). Glob found 0 wheels, pip crashed. Fix: try known path then glob fallback and print the resolved dir. (L4215-L4246)
- **Concurrent (parallel) scoring corrupts results.** The v9 parallel pass said 1/10; the anchor guard found rich_4077 flipped vs serial; serial gave 0/10. Parallel scoring was rejected for this harness; root cause not found. (L4312-L4342)
- **Interactive Draft Session is faster than the committed batch run.** v10 "2/10" became 0/10 in the committed kernel because both wins moved from 277-288 s to 302-305 s, past the 300 s cap. Rule: judge only by the committed kernel output (`kaggle kernels output`). (L4777-L4820)
- **Stale kernel pushed instead of revised v12** (the Kaggle copy was the older LoRA build, run ~2 h earlier). Fixed by re-pushing "v2". (L4882-L4890)
- **v12 "V2" notebook crashed at vLLM startup** (status ERROR, no output); a V1 committed zip was instead uploaded with `kaggle competitions submit -f`, which worked and spent the slot. (L4822-L4840)
- **v18 first push crashed before the agent ran.** `SyntaxError` from a `'''`-delimited outer string containing triple quotes in an embedded system.md; a full GPU run was wasted. Fix: add a pre-flight syntax check of the generated cell. (L5458-L5473)
- **v22 gate void.** Status ERROR, 0-byte log, no traces. Root causes: the dev CELL 4 custom loop did not pass `max_tool_calls`/`max_time` into `config.budget` (ran 40/10 instead of 28/5), and a crash in `evaluate_task` voided everything. Fixes: set `SWE_MAX_TOOL_CALLS`/`SWE_MAX_TIME_MINUTES`/`SWE_MAX_TURNS` from the yaml, per-task try/except with traceback, flush partial SUMMARY after every task, `enable_lora=bool(adapters)`. (L6455-L6499)
- **v2 gate run #1 wired the wrong adapter** (a glob picked the sample adapter; v1-lora's 1/5 is "likely the SAMPLE adapter"), and a PowerShell-written adapter config crashed. Both fixed. (L5934-L5985)
- **Training-data masking bug:** single-turn mask gave loss ~0 so nothing was learned; found and fixed before shipping the v2 adapter. (L5934-L5940)
- **Host harness defects:** reasoning dropped between tool calls (vLLM 0.19.1 reads `reasoning`, ADK sends `reasoning_content`), `include_thoughts:false` also disables generation, compaction loses tool results, 12 h overrun errors the whole submission, and inline_snapshot wheel missing. Existing submissions were not re-scored. (L936-L984, L5148-L5190, L5268-L5300, L12-L33 of the facts block)
- **Undeclared tool-call fatality claim** was wrong: in swegemma 0.2.11 undeclared calls return a ValueError and the run continues. (L36-L38 correction; resolved 2026-11-10, outside this range)

## 3. MEASUREMENT ERRORS AND RETRACTIONS

- **Experiment 1 "74% sibling-conformable" retracted** (true 12% lenient, 5% strict). Cause: only 3 of 127 graphs loaded, so the "REPO" donor pool silently fell back to the patch's own context lines, and Jaccard 0.8 let boilerplate match. (Exp 3 section before L406; log text L~300-330)
- **Over-correction the same day:** "method is dead" was itself corrected to "12% is a target" (doom-spiral). (CORRECTION to the Exp 3 writeup, before L406)
- **"Wheelhouse-fix hypothesis" and Decision A (rebuild on latest wheelhouse before tuning) falsified** by external-wheel inspection: the editor was never the blocker. (L985-L1030, esp. L1009-L1010)
- **Three local-harness claims retracted** ("tool-arg truncation bug", "12B can't synthesize", read_file noise). Cause: N-prefix bug in the local harness plus a lazy argument that was the model's choice. (L1140-L1182)
- **v4 "exploration death" diagnosis retracted** in favour of tool-call budget (15 calls) as the binding limit; time had 90 s headroom. (L1330-L1364)
- **E2B "format mismatch" theory retracted**, then "prose narration" retracted, then "argument collapse" shown to be a GGUF-path artifact, then Stage-2 "taught content not action" retracted. Four consecutive corrections of the same specialist null. (L2065, L2418-L2424, L2523-L2535, L2680-L2707)
- **12B specialist regression verdict retracted** (Ollama-base-mismatch artifact). (L2745-L2790)
- **"Skills can ship runtime .py tools" retracted** after reading HARNESS_README; Track B design re-scoped. (L3754-L3770)
- **Premature or mistaken status claims:** v7 declared "SUBMITTED" when it was only running (L3607-L3612); v8 declared negative on 5/6 tasks before fastapi_15588 ran (L3982-L4002); fastapi_15588 dismissed as "near-unwinnable" without reading gold (L4037-L4056). The task was winnable with one wrong phrase.
- **"Public LB = full hidden score" retracted.** Official rubric: public LB is ~50% of test data, the final score is the other 50%. (L3191-L3260, esp. L3235)
- **v9 "1/10 and parallel validated" retracted** (L4312, see section 2). All downstream conclusions built on the contaminated 1/10 were suspended.
- **v10 "2/10 and budget 22 to 40 is the confirmed lever" retracted** (L4777-L4816). Two marginal wins sat 12-23 s under the 300 s cap in the interactive env.
- **v11 LoRA diagnoses flip-flopped within the day:** "training objective mismatch" (L4485) was corrected to "LoRA localizes well, fix step fails" (L4526), then re-diagnosed as a 300 s time wall (L4554). The user supplied each correction.
- **"~15-call decay cliff" overstated;** refuted by a successful self-correction at calls 25-29. Corrected mechanism: contaminated repetition, not depth. (L4710-L4737)
- **"Rich should be ~100%" / "sample was cursed" refuted** by the representative-10 run (1/10 parallel, then 0/10 serial). (L4273-L4300)
- **"LoRA is net-negative/parked" retracted** as a logging-consistency bug; status set to "mis-trained once, untested". The 2026-11-09 standing truth later closed LoRA anyway (board 0.05). (L5041-L5080; L47-L50 block)
- **Scoring premise "submitting anything scores" corrected;** a well-formed wrong patch scores zero (fastapi_15588, 1,608 chars). (L5565-L5575)
- **v2 LoRA "edit-anchor discipline survives" verdict retracted** after forensics: one grepped call was generalized; the harness auto-unescapes `\n`, and the real defect was a template serialization bug. (L6006-L6024)
- **"Add commit rule to v6" next-step corrected:** the rule already existed (Prompt C) and the model ignored it. (L6105)
- **"Biggest gap = 13/129 tasks, 90% rich" superseded;** fastapi was deliberately deprioritized, not a blind spot. (L6127-L6141)
- **v21 diagnoses wrong twice:** both candidate bugs (heredoc unsupported, assert mismatch) were wrong; trace read showed search-death (rich_4079: 15 reads then BudgetExceeded). (L6326-L6370)
- **Edit-not-landing "root cause" over-weighted:** the 66-trajectory tally gave search-death ~60%, test-fail ~32%, edit mechanics small. (L6226-L6250)
- **Fastapi dev "misses" partly harness defects:** 18/67 fastapi tasks (and 0 rich) import inline_snapshot, which the starter wheelhouse lacks, so collection can fail regardless of fix quality. (L5268-L5300)
- **Dev-vs-scored budget mismatch** in the v22 CELL 4 loop (40/10 vs 28/5), meaning free-gate results may have run under the wrong budget before that fix. (L6464-L6470; inference for earlier gates using the same custom loop)

## 4. DECISIONS THAT PAID OFF / DID NOT

Paid off:
- **Set `max_time_minutes`/`max_tool_calls` failsafes immediately** after the host forum facts (sequential, default no limit, 12 h overrun errors everything). The 5-min failsafe was in the first submission. (L~245-265 forum facts, L465)
- **Tighten for speed (v3).** Zero timeouts vs 4 in v2; 6-task mean ~248 s; 129 x 130 s = 4.7 h projected. (L788-L811)
- **Contract-anchoring prompt (v6).** 0.12 LB, +0.02 over v1/v2 0.10; the only scored gain in this range and the "SACRED" best. (L1947-L1990, L3492-L3515)
- **Pre-registered bars and the anchor guard.** The guard caught the v9 parallel contamination and forced the serial fallback. (L4312-L4326)
- **Reading kernel output instead of console scroll.** The user's cross-check exposed v10 0/10. (L4777)
- **Free local harness (llama-server 12B, ~9 s judge)** reproduced the real failure shape for zero GPU cost once infrastructure bugs were cleared. (L903-L930)
- **Model-free corpus inspection** (129 tasks) gave durable facts: bugs concentrate in few files (fastapi top-6 files ~50% of edits), 74% of tasks are small-surgical by gitmoji, localization ~71% of the game. (L3014-L3110)
- **Rich-only focus decision** dodged the inline_snapshot/fastapi defects. (L5268-L5300)
- **Pressure test before v3 commitment LoRA** (read-only, zero GPU) rated it RED and saved a training run. (L6058-L6105)

Did not pay off:
- **LoRA tracks (E2B/12B specialists, 31B localizer v1, v19-LORA, v2 all-linear, v3):** every gate at or below base. 31B localizer LoRA made localization faster but fixes worse (v11 < v10). (L2014-L2285, L4485-L4611, L5903-L5999, L6409-L6420)
- **Budget bump 22 to 40 (v10)** was an interactive-env artifact. (L4777)
- **Parallel scoring** for speed. (L4312)
- **v8 contract self-audit** (net negative, retired): structure-correct != resolved. (L3952-L4036)
- **v7 text-search-first:** tied v6 count, failed the fastapi criterion; "lever worked, miss is contract-match". (L3856, L3897)
- **v14-v16 budget/anti-loop tuning, v17 commit-to-path, v18 run_command edit, v19v3 anchor rule, v20 lean frame:** all 1/5 or worse. v19 prompt was at "capacity edge" (+156 words tipped it). (L5340-L5382, L5421-L5530, L5782, L5842-L5860)
- **v21 interface removal** (see section 1).
- **Colab fast-eval pipeline built at L5303.** Per later log (outside range) it became the main dev tool; within this range it was untested. (inference)

## 5. MISSING INFRASTRUCTURE (would have saved time on day 1)

- **Harness README read first, with an "artifacts allow" checklist.** Several wasted designs (skills shipping .py, submission surface exclusions like tools/system_instruction, adapters rules) were found only after building. (L3762-L3770, L5087-L5110, L3459-L3490)
- **A committed-environment dev gate.** Interactive sessions were faster than scored kernels (v10 artifact), and CELL 4's custom loop did not honor eval_config until v22. A harness-faithful gate on day 1 would have avoided L4777 and L6464. (L4777-L4826, L6484-L6499)
- **Serial/anchored scorer with sample-size guidance.** The 6-task sample stacked the hardest tasks; later 5-task gates have 1/5 as the noise floor. Rep-10 sample and anchor guard arrived at L4063 and L4312. (L4063-L4090, L4119-L4146)
- **Data-validity checks before probes:** assert graph count equals task count before computing donor coverage (Exp 1), and check inline_snapshot imports in test_patches before dev-run reads. (Exp 3 section; L5268)
- **A per-task trace-attribution table on day 1** (first_edit_at, edit_fail, search-death count, max_repeat). It arrived at v19 (L5740-L5780); earlier diagnoses leaned on single greps, which the log flags repeatedly (L6-L7 of the log's process rule, L1-L66 block).
- **Trace-first diagnosis rule** (diagnose from all traces of a gate plus its control). Introduced after "a session of one-grep misdiagnoses". (L~65 superseded block, bullet 6)
- **Pre-flight syntax/compile check of generated notebook cells** and a status poll for stale kernels. (L5458-L5473, L4882-L4890)
- **Daily-slot and quota ledger** (what is PENDING, what each push spends). Needed after v12 400 Bad Request, submit_v15_cpu waste, and the v7 "submitted?" confusion. (L4871, L5305, L3607)
- **A submission-validity check** ("committed GPU notebook that runs the agent; no CPU zip"). (L5305-L5312)
- **Server telemetry saved with each run** (log lines show void runs with 0-byte logs; v22 void). (L6455-L6460; inference)
- **Pinned base-model artifact check** (hash of the GGUF/bf16 base against our own conversion) to avoid the Ollama-blob mismatch. (L2745-L2767)

## 6. REUSABLE ASSETS BUILT IN THIS RANGE

- **Pre-registration discipline** (bar, null, judge, caveats) imported from Biohub, plus the standing-truth block at the top of the log. (L1-L38, L68-L82)
- **`probe_sibling.py`, `probe_mistakes.py`, `probe_diagnose.py`, `probe_target.py`:** model-free corpus probes over the 129 gold patches and 127 per-task graphs. The data-validity lesson makes them reusable templates. (Exp 1-5 sections, L406)
- **Local eval harness** (llama-server + `--jinja`, ASCII-safe printing, bug-fixed read_file) with a ~9 s judge. (L717, L903-L930)
- **`train/_corpus_inspect.py`** (bug-concentration, concept-to-file, emoji-to-strategy tables). (L3014-L3110)
- **`train/_prelocalize_test.py`** static pre-localizer (top-5 recall 3/6; top-10 69% in Track B), deprioritized but documented. (L2879, L3754; consolidated-table correction)
- **Resumable QLoRA trainer `train_lora.py`** with per-epoch and per-12-step checkpoints, device_map/max_memory caps, two-turn masking fix, nf4 on 16 GB or sharded 4xL4. (L2157-L2185, L3829-L3897, L5934-L5940)
- **`build_localization_trajectories.py` and the shared curriculum** (emoji-filtered bug tasks). (L3738-L3750, L5881)
- **Adapter-load probe (Stage-2 gate)** that checks vLLM loads the adapter on the W4A16 scored base before spending training hours. (L3652-L3660, L4255-L4270)
- **Anchor-integrity guard** (re-run anchors serially, compare verdicts, fall back). (L4119-L4146, L4312-L4326)
- **Mount-path resolvers** (known path first, glob fallback, print resolved dir) for Kaggle interactive vs batch. (L4215-L4246)
- **Attribution-logging block** (first_edit_at, edit_fail, max_repeat, search-death) from v19. (L5648-L5680, L5740-L5780)
- **Gate hardening (v22):** `SWE_MAX_*` env override from yaml, per-task try/except, partial SUMMARY flush, resolved-budget printout. (L6484-L6499)
- **`colab_fasteval/fast_eval_colab.py`:** one warm vLLM (tp=1) looping agent-config variants through the real swegemma Evaluator off Kaggle quota. (L5303-L5330)
- **Forensic documents:** V2_ADAPTER_FORENSICS.md, V3_COMMITMENT_PRESSURE_TEST.md, RICH_48_DIFFICULTY_MAP.md, FASTAPI_BASELINE_AND_EDIT_TALLY.md, EDIT_TOOL_FIX_FEASIBILITY.md. (L6006, L6084, L6161, L6226, L6252)
- **File-upload submit path** (`kaggle competitions submit -c gemma-4-developer-agent -f submission.zip`), usable when a notebook run fails. (L4822-L4840)
- **Harness facts note:** only four eval_config fields are read, timeouts default to no limit, a timeout does not zero an edited working tree (harness diffs the tree), tasks run sequentially. (L~245-265, L4635-L4660)
