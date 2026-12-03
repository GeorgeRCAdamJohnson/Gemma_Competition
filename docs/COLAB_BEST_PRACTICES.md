# Colab competition notebooks

Use the [Colab notebook template](../notebooks/colab-seed-pilot.ipynb) for the
end-to-end, user-run evidence-to-edit engineering pilot. Use the existing
[foreground WSL launcher](../colab_fasteval/colab_startup_template.sh) for
registered evaluation A/Bs on the cached harness, or run the evaluation on
[Kaggle](KAGGLE_BEST_PRACTICES.md). Don't use the legacy credential-upload
notebook as a starting point.

For an experimental E4B training run, use the editable
[long-context Colab notebook](../train/colab_e4b_lora_training.ipynb). It
defaults to inspect-only. Before training, set the Drive dataset/model paths,
current rate and balance, user-approved CU/time ceilings, a new run tag, and
the explicit training confirmation. The default accumulation is one because
the four-example long-context window remains untested. Experimental or
provisional data stays labeled unqualified; a training receipt is not a
serving or repair result. The launcher accepts packed-memory tool-state
JSONL plus its hash-matching `manifest.json`; the selected real-source
projection has a different format and must not be passed directly.

## Start without rediscovering the setup

1. Preregister the exact inputs, run tag, purpose, output receipts, GPU count,
   maximum displayed CU/hour and job CU/time limits. Snapshot the CU balance
   and active assignments first. Use one **L4** for this pilot. Don't quietly
   substitute a T4 or G4. Don't allocate an additional runtime to troubleshoot
   a stale notebook controller.
2. In VS Code use the notebook's **kernel picker**:
   **Select Another Kernel… → Colab → named runtime → Python 3 (ipykernel)**.
   The separate toolbar **Colab** menu is not the kernel picker. The kernel
   label alone doesn't establish that it is connected to the expected remote
   session. Run only the settings cell to prove a connection before the run.
3. Ask the user **“ready” before a fresh Drive prompt**. They approve it in the
   notebook or their visible foreground WSL terminal and press Enter when
   required. An internal tool shell isn't interactive for them. If Drive is
   already mounted, don't prompt again. Never copy or print local credentials
   or rely on Colab Secrets being available to a headless client.
4. Check the Drive cache: `MyDrive/gemma_fasteval/{wheelhouse,colab_env}` and
   `MyDrive/gemma-4-developer-agent-cache/models/.../2`. Use the recorded
   model and wheel hashes. Restore `/content/venv` and run the pinned trainer
   in a **foreground child with live output and a process-group deadline**.
   Don't replace Torch in a notebook kernel that already imported it.

## Repair-decision development pilot

Open [the repair-decisions v1 notebook with visible output](../train/colab_repair_decisions_v1_visible.ipynb)
and use **Run All on CPU** first. Expect `SETTINGS_OK` in the settings cell
and `NOTEBOOK_START` followed by `CORPUS_OK` in the final cell. If you see
`SETTINGS_OK` only, continue to the final cell; no training has started.
If even `SETTINGS_OK` is missing, verify that the cell ran on a connected
kernel before allocating a new runtime. The notebook verifies the embedded
[train/validation ZIP](../train/data/repair-decisions-v1/repair-train-validation-v1.zip).
Keep the [replay audit ZIP](../train/data/repair-decisions-v1/replay-audit-v1.zip)
local and separate; it contains the test oracles and wrong edits.

The [frozen registration](../train/data/repair-decisions-v1/registration.json)
allows three engineering updates on one L4 (3,780 seconds from the launch
cell, at most 2.0 CU/hour and 2.1 estimated job CU). Follow the notebook's
approval and Drive settings when intentionally launching. Its one-lineage
32-case corpus is not the independent promotion corpus; no 64-update run or
leaderboard claim follows. Do not warm-start the eventual full run from this
pilot.

## Runnable template: one-L4 seed pilot

The separate [repair-choice probe](../train/colab_repair_choice_probe_visible.ipynb)
defaults to CPU inspection. The final cell prints `FIXTURE_CHECK_OK` and
`INSPECT_ONLY`; neither indicates a GPU run or a saved report. In GPU mode,
`GPU_RUN_START` identifies the results directory. Reuse an existing L4 session
rather than allocating one just to recover missing output. On one L4 the probe compares base E4B against the existing
repair-decisions adapter with identical source and failure evidence. It
records first-edit passes, additional sampled passes, and inference time; it
does not train or test 31B. The job caps are 45 minutes and 1.5 estimated CU at
2.0 CU/hour. Results go to `MyDrive/gemma_fasteval/lora_runs/e4b-repair-choice-probe-v1`.
If that run stopped after restoring the cache because the PEFT pin was missing,
use the [retry notebook](../train/colab_repair_choice_probe_retry_2.ipynb) on the
same L4 with `ALLOW_PINNED_INSTALL = True`. It checks approval before creating
an output directory, accepts only the PEFT mismatch in an existing environment,
and writes to `e4b-repair-choice-probe-v1-retry-2`.

The shipped notebook defaults to `inspect` (no GPU check, Drive mount or
training). Generate a fresh copy for each distinct run tag. This command is
local; it replays fixtures against the already-accessible cached edit wheel
and does not open a consent prompt or allocate anything:

```powershell
python -m notebooks.prepare colab --wheelhouse "G:\My Drive\gemma_fasteval\wheelhouse" --tag seed-pilot-replica-20261118 --out "Outputs\colab-seed-pilot-replica.ipynb"
```

Register that notebook and its budget before using it. In its settings cell:

- `MODE = "cpu_check"` replays fixtures using an accessible `CPU_WHEELHOUSE`.
  Point that setting at the same local wheelhouse when testing on Windows.
  It does not mount Drive or touch the accelerator.
- `MODE = "pilot"` runs the full three-update engineering pilot. Enter the
  **visible** `RATE_CU_PER_HOUR` (at most 2.0 for this profile), allow the
  pinned environment restore, and set `DRIVE_CONSENT = "ready"` only after
  consent is coordinated. Run All on the confirmed one-L4 runtime. The
  notebook refuses to overwrite a run directory. It does not create, release
  or automatically retry runtimes for you. Use a fresh kernel when switching
  between different generated notebooks to avoid stale imported modules.

Colab pilot results persist in `MyDrive/gemma_fasteval/lora_runs/<run-tag>`.
Collect `registration.json`, `environment_preflight.json`, `runtime.json`,
`run.log`, `outcome.json`, the training report, checkpoints and the mapped
adapter/config. Use verified reports rather than a cell's success indicator.
The profile's 2.1 CU cap is enforced by a conservative launch-cell time
limit; allocation or idle time outside that clock can still bill.

## Recover or close out

| Symptom | Recovery |
|---|---|
| `Kernel is dead` / `notebook controller is DISPOSED` | Check whether the runtime is still assigned. Close and reopen **just the notebook**, then pick the **same named runtime** and run only settings. This recovered the actual controller failure; allocating another L4 alone did not. |
| CLI stream drops / empty consent prompt | A dropped stream is not evidence that the remote job died. Check the exact named runtime, mount probe and persisted/remote progress before doing anything. Prefer the foreground notebook for training. If CLI consent is needed, use the user's visible terminal and fresh “ready”. |
| Installed packages don't match | Verify the actual child interpreter and local restore logs. Only install approved exact pins in a freshly restored venv. Don't modify an incomplete or mismatched existing venv in place. |
| Output path already exists | Inspect its receipts/logs. Stop, or use a new preregistered tag for a deliberate new attempt. Never delete or overwrite prior results to unblock Run All. |

For legacy evaluation, copy the WSL launcher **beside its helper scripts**,
set `INPUT_BUNDLE`, `SESSION_NAME`, `RUN_TAG`, `ARMS_DIR`, `ROUNDS`,
`ROUND_FROM` and `DEADLINE_H` to the registered values, and inspect the
`~/colabw` wrapper before proceeding. In the user's visible WSL terminal,
run `bash -n ./your-eval-run.sh` before `bash ./your-eval-run.sh`, and type
the exact session name only after the budget and consent check. Results go
to `MyDrive/gemma_fasteval/ab_runs/<run-tag>`. An interrupted chain may leave
a VM active; check rather than rerunning. After any work, confirm output has persisted and release
the approved session. Verify **zero active sessions / 0.00 CU/hour** if no
other approved jobs remain. Report the visible balance delta separately from
elapsed-time estimates; neither is an itemized bill.
