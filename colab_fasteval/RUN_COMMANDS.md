# Experiment commands (PowerShell on Windows)

Run these from `C:\Users\biges\Gemma\Gemma_Competition`.
Keep authorization in a visible VS Code terminal. Do not paste consent URLs
into source files or logs shared with others.

## Memory v8 (pre-registered; one push authorized)

Package `kaggle_pkg\push_memory_v8`. User chose B at the feasibility fork: keep the
full 104/arm design but DROP the per-task pytest check (the v4 cost driver) from
BOTH arms to restore v3-like throughput. The memory note save is kept and the
verifier gate still runs the regression check. Retains the dispatch + audit fixes
and the byte-identical wiring fixture. Eval deadline 2850s; per-pass cap 1800s.

```powershell
kaggle kernels status comfyops/e4b-task-memory-20261114
# Execute ONCE after confirming the previous version is ERROR:
kaggle kernels push -p kaggle_pkg\push_memory_v8 --timeout 3600 --accelerator NvidiaL4
```

Keep the240-second smoke and60-minute platform caps. No automatic retry or Drive
consent. Preserve earlier versions; use NEW output directories:

```powershell
kaggle kernels pull comfyops/e4b-task-memory-20261114 -p Outputs\e4b_task_memory_kaggle_20261115_v8_source -m
kaggle kernels output comfyops/e4b-task-memory-20261114/8 -p Outputs\e4b_task_memory_kaggle_20261115_v8
kaggle kernels output comfyops/e4b-task-memory-20261114/8 -p Outputs\e4b_task_memory_kaggle_20261115_v8 --file-pattern '\.log$'
kaggle quota --format json
```

## Memory v7 (ERROR version 7; smoke passed, main timed out; do not push again)

Wiring smoke cleared and the memory note channel worked, but the v4 protocol was
too slow: main passes hit 1800s at 15-21/26 tasks and the run aborted. 104/arm is
infeasible at that speed. Partial shared-task read: memory 6/19 vs control 9/19.
Addressed by the lean v8 above. Artifacts in
`Outputs\e4b_task_memory_kaggle_20261115_v7`.

## Memory v6 (ERROR version 6; historical, do not push again)

Dispatch fix worked (note saved), but `audit_wiring` required `action=="note"`
in the call args and missed it. Fixed in v7 above. Artifacts in
`Outputs\e4b_task_memory_kaggle_20261115_v6`.

## Memory v5 (ERROR version 5; historical, do not push again)

V5 reached GPU and graded the fixture, but ERRORED before main rounds: the
fixer's note call omitted `"action":"note"`, so the old `memory.py` silently
recalled. Fixed in v6 above. Artifacts in
`Outputs\e4b_task_memory_kaggle_20261115_v5`.

## Corrected memory v4 (failed version 4; historical, do not push again)

The user authorized fixing the discovered defects and resubmitting. Frozen
package: `kaggle_pkg\push_memory_v4`; arms: `colab_fasteval\arms_memory_kaggle_v4`.
Both arms have identical repaired protocol/gate; saved evidence is withheld in
control. Shared changes mean old v3 scores are historical, not an unchanged
baseline. No leaderboard submission or Drive consent.

```powershell
kaggle kernels status comfyops/e4b-task-memory-20261114
# ALREADY executed once as version 4. Historical command, DO NOT rerun:
# kaggle kernels push -p kaggle_pkg\push_memory_v4 --timeout 3600 --accelerator NvidiaL4
```

Four L4s requested; 60-minute platform cap, 45-minute main evaluation deadline,
240-second smoke cap. First notebook cell verifies actual GPU allocation.
Do NOT re-push while queued/running. New artifacts belong in separate directories:

```powershell
kaggle kernels pull comfyops/e4b-task-memory-20261114 -p Outputs\e4b_task_memory_kaggle_20261114_v4_source -m
kaggle kernels output comfyops/e4b-task-memory-20261114 -p Outputs\e4b_task_memory_kaggle_20261114_v4
```

Remote v4 is now ERROR (2026-11-15): 240-second agent-smoke timeout after healthy
startup; no main rounds. Artifacts are downloaded. The partial task log shows a
successful recall followed by search drift; missing structured traces are not
proof that recall failed. Do not rerun without a new registration/approval.
For version-specific logs only:

```powershell
kaggle kernels output comfyops/e4b-task-memory-20261114/4 -p Outputs\e4b_task_memory_kaggle_20261114_v4 --file-pattern '\.log$'
```

## Check Colab sessions and cost (read-only)

```powershell
wsl -d Ubuntu -- bash -lc '~/colabw sessions; ~/colabw usage'
wsl -d Ubuntu -- bash -lc '~/colabw status -s e4b-ctx-history-parallel-20261114'
```

The surviving session is named `parallel`, but it is recovering the original
`e4b_context_history_20261114_r4_1429` experiment. CLI `IDLE` does not mean
the detached evaluation process is idle. Check its actual log through the API.

```powershell
python colab_fasteval\_runtimes.py
```

Use the exact runtime name printed above, including the trailing dots:

```powershell
python colab_fasteval\colab_mcp.py exec 'runtimes/REPLACE_WITH_EXACT_NAME' colab_fasteval\_ab_status.py
```

For the runtime verified after the crash (use only while it still appears in
the runtime list):

```powershell
python colab_fasteval\colab_mcp.py exec 'runtimes/6dbe41e7_4f0f_487a_b706_1de6a3d2aa38........' colab_fasteval\_ab_status.py
```

No commands in this section create a GPU or trigger Drive consent.

## Read saved results locally

```powershell
$run = 'G:\My Drive\gemma_fasteval\ab_runs\e4b_context_history_20261114_r4_1429'
(Get-Content -LiteralPath "$run\progress.json" -Raw | ConvertFrom-Json).passes |
    Select-Object round,arm,rc,n,solved,seconds |
    Format-Table -AutoSize
```

Drive sync may lag. Completed arm-passes are checkpointed; an in-flight pass
may not appear until it finishes. Gate acceptance is not task resolution.

## Start a NEW registered Colab experiment (allocates a GPU)

Edit settings in `colab_startup_template.sh`, or supply NEW names:

```powershell
wsl -d Ubuntu -- env SESSION_NAME=NEW_REGISTERED_SESSION RUN_TAG=NEW_REGISTERED_TAG bash /mnt/c/Users/biges/Gemma/Gemma_Competition/colab_fasteval/colab_startup_template.sh
```

Type the exact session name when asked (no extra brackets). After confirming
readiness for Drive consent, approve access in the browser and press Enter in
that same terminal. Leave the terminal open. Do not use this command to recover
an existing run: it creates a runtime and rejects nonempty output tags.

The command previously used to attempt the independent replication was:

```powershell
wsl -d Ubuntu -- env SESSION_NAME=e4b-ctx-history-parallel-20261114 RUN_TAG=e4b_context_history_20261114_parallel bash /mnt/c/Users/biges/Gemma/Gemma_Competition/colab_fasteval/colab_startup_template.sh
```

**Historical reference only: do not rerun it now.** That session was repurposed
for recovery; two concurrent GPUs were never confirmed.

## Stop only the named Colab runtime (ends its running work)

```powershell
wsl -d Ubuntu -- bash -lc '~/colabw stop -s e4b-ctx-history-parallel-20261114; ~/colabw usage'
```

Uncheckpointed work may be lost. Existing Drive checkpoints remain.
The cumulative stop balance is **309.72 CU**; the current template does NOT
automatically enforce it. Its driver deadline is checked between passes.
There is no continuous local monitor unless explicitly started and verified.

## WSL recovery

Test first:

```powershell
wsl -d Ubuntu -- echo WSL_OK
```

Only if WSL hangs and no important WSL/Docker jobs are running:

```powershell
wsl --shutdown
wsl -d Ubuntu -- echo WSL_OK
```

Shutdown stops ALL WSL distributions, including any local keepalive terminals.
Restart Windows if WSL remains unresponsive.

## Kaggle commands

Build and launch the separately registered five-pair, four-L4 notebook:

```powershell
python kaggle_pkg\_build_context_history_kaggle.py
if ($LASTEXITCODE -eq 0) {
    kaggle kernels push -p kaggle_pkg\push_context_history --accelerator NvidiaL4 -t 7200
}
```

**Do not push again while an existing version is queued or running.** The first
cell requires exactly four L4s; requested hardware does not prove allocation.
This uses Kaggle GPU quota and does not submit to the competition leaderboard.

Check and download:

```powershell
kaggle kernels list --mine --page-size 5
kaggle kernels status comfyops/e4b-context-history-20261114
kaggle kernels logs comfyops/e4b-context-history-20261114
kaggle kernels output comfyops/e4b-context-history-20261114 -p Outputs\e4b_context_history_kaggle_20261114
```

These are notebook runs, not leaderboard submissions. The Kaggle cohort is
separate from Colab: do not silently pool scores or label Kaggle task outcomes
as completed Colab rounds. Four GPUs must be confirmed from execution output,
not inferred from a requested machine shape.

The first push on 2026-11-14 succeeded (version 1); immediate status was QUEUED.
That is not confirmation of four GPUs or a successful evaluation.

## New task-memory build (CPU only; no experiment launched)

The existing context-history launcher above does NOT run the memory experiment.
The isolated pair is `arms_memory_v1/N_none` and `arms_memory_v1/M_memory`.
The builder refuses existing outputs; do not delete/rebuild an experiment arm
after registration. Choose a fresh `--out` for later revisions.

```powershell
python colab_fasteval\_build_memory_arm.py --out colab_fasteval\arms_memory_next
python -m unittest colab_fasteval.tests.test_task_memory train.tests.test_memory_lora_smoke -v
wsl.exe --distribution Ubuntu --exec python3 -m unittest colab_fasteval.tests.test_task_memory train.tests.test_memory_lora_smoke -v
```

### Colab LoRA compatibility smoke, not full training

Entry point: [memory_lora_smoke.py](../train/memory_lora_smoke.py).
Upload it to an already provisioned Colab training environment. Mount Drive only
after the user is ready, using visible consent. Set local authorized Kaggle/cache
checkpoint directories; no Hugging Face model downloads. The known cached
W4A16 model is a SERVING checkpoint, not a valid `--base`.

These are Colab/Linux terminal commands (replace paths first):

```bash
# Configuration/weight-presence checks only; no model load or GPU work:
python memory_lora_smoke.py \
  --base "$E4B_UNQUANTIZED_QAT_BASE" --serving-base "$E4B_SERVING_BASE"

# Only after a successful preflight, fresh registration and cost/runtime check:
python memory_lora_smoke.py \
  --base "$E4B_UNQUANTIZED_QAT_BASE" --serving-base "$E4B_SERVING_BASE" \
  --train-smoke --steps 3 --seconds 600 --out "$FRESH_SMOKE_OUTPUT"
```

If training dependencies are missing, use
[requirements_memory.txt](../train/requirements_memory.txt) without upgrading
the Gemma-aware environment blindly. The opt-in smoke uses one synthetic native
tool-call example, rank 8, no truncation, assistant-only labels and at most
three optimizer steps. The parent stops its worker after 600 seconds by default
(900 maximum); no automatic retry. Output directories must be new.
The cutoff stops the training worker, NOT the Colab runtime or its billing;
stop the runtime separately when finished.

This is NOT a trained memory policy, validated adapter, or submission artifact.
Exact QAT weight lineage, native tool serialization parity with serving, and
served-adapter compatibility still need verification. Real training must use
issue-disjoint examples, excluding every held-out issue's E4B AND 31B traces.
No new GPU allocation or training has occurred during this build.

## Kaggle memory arm: version 3 submitted

**Latest status: v3 COMPLETE; final receipts verified.** Control 47/104,
memory 40/104; memory won zero rounds (three losses, one tie). Delivery audit
104/104, but context overflows occurred in 8 control / 11 memory task-runs.
Do not promote this arm or repush/retry automatically. Full artifacts are
downloaded into the separate v3 directory below; all 208 main traces/results
and 104 memory audits have been verified.

History: v2 ERROR; source and outputs downloaded successfully.
All three fixer invocations recalled first, but the third tool execution hit
the 12-call smoke budget: three calls, two payloads, strict audit invalid.
The task itself resolved with two official tests passing. No paired rounds ran.
`push_memory_v3` is the frozen, submitted correction using the same v2 arms.

History: v1 ERROR after its smoke; no paired rounds ran. The skill
executed successfully on the third fixer invocation but was skipped/misrouted
on the first two. Version 2 corrects the invocation instructions; it does not
weaken the recall check. Do NOT repush the frozen v1 notebook.

The separately pre-registered private run is
[E4B task memory](https://www.kaggle.com/code/comfyops/e4b-task-memory-20261114).
**Do not push another version while queued/running or without approval.**
It requests four L4s, four paired rounds on 26 tasks, plus a separate recall
smoke. Notebook wall limit is 60 minutes; main evaluation limit is 45 minutes.

```powershell
kaggle kernels status comfyops/e4b-task-memory-20261114
kaggle kernels logs comfyops/e4b-task-memory-20261114
kaggle kernels pull comfyops/e4b-task-memory-20261114 -p Outputs\e4b_task_memory_kaggle_20261114_v3_source --metadata
kaggle kernels output comfyops/e4b-task-memory-20261114 -p Outputs\e4b_task_memory_kaggle_20261114_v3
```

Look for `ALLOCATED_GPUS`, both `STRUCTURAL_COMPILE_OK` lines,
`MEMORY_SMOKE_OK`, eight main `PASS_END` records and
`ALL_4_PAIRED_ROUNDS_COMPLETE`. A push/QUEUED status proves none of these.
Inspect smoke stderr/traces if it aborts. The v3 smoke uses the same
80-call / 30-minute / 200-turn task limits as main evaluation, but retains
its independent 240-second process timeout and concurrency 1. This avoids
artificially blocking retry recalls with the old 12-call limit; a timeout
still fails explicitly. Smoke is NOT included in the 104-outcomes-per-arm totals.
Main task budgets,
sampling and gate decisions are unchanged. Interpret recall delivery and
errors alongside scores; this is not an unseen cohort or leaderboard prediction.

### CPU-only change-first recall cards (not submitted)

`arms_memory_cpu_cards_v1` is a separate frozen pair. Only the memory renderer
and its skill documentation differ from the v3 memory arm; prompts, sampling,
gate policy and control are preserved. Previews retain changed lines and named
failure evidence under the same 4,000-character recall cap. They omit unchanged
context and are not apply-ready; `show` still reads the original saved patch.
No new GPU allocation or model training.

```powershell
python -m unittest colab_fasteval.tests.test_task_memory colab_fasteval.tests.test_memory_kaggle -v
wsl.exe --distribution Ubuntu --exec python3 -m unittest colab_fasteval.tests.test_task_memory colab_fasteval.tests.test_memory_kaggle -v
```

The builder refuses existing outputs. For another CPU build, choose a fresh
destination; do not overwrite any registered Kaggle arm or push directory.
