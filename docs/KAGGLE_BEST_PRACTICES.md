# Kaggle competition notebooks

Use the [Kaggle Seed39 template](../notebooks/kaggle-seed39/kaggle-seed39.ipynb)
for an exact Seed39 evaluation replication. For a different experiment, use
the [evaluation builder](../kaggle_pkg/_build_tool_lora_kaggle.py) and freeze a
new registration. For training, use the paths in the [LoRA runbook](LORA_BEST_PRACTICES.md).
None of these evaluation launches spends a leaderboard submission slot.

## Before spending GPU time

1. State the question, exact tasks and rounds, one intended change, valid-grade
   rule, comparison and decision threshold, failure/early-stop rules, and
   platform and per-task deadlines. Freeze hashes for the notebook, model,
   adapter/config, task definitions, agent/skill tree, and relevant runtime
   inputs. Keep the original result and package immutable.
2. Read `kaggle quota` and active jobs; bound the new job **and work already
   running**. Device-hours = allocated device count x wall hours. The Seed39
   eval used four L4s; the one-L4 training pilot is not interchangeable. Use
   SDK timedelta `.total_seconds()` for quota math. If included quota or the
   actual hardware cannot be verified, stop; don't fall back to paid scale-up.
3. Use a private, internet-off notebook with the pinned Kaggle model, wheelhouse,
   task/snapshot datasets, and adapter dataset. Keep credentials, raw task
   payloads and test answers out of the notebook. Use only inputs required by
   that profile. No Hugging Face model downloads.
4. On all serving lanes require the expected GPU, dependency versions and input
   hashes, advertised context, repeatable nonzero adapter effect, native
   tool-call parsing, and compiled role routing before task dispatch. Check
   **observed** fixer/verifier routes again in the task traces.

## Runnable template: Seed39 evaluation

From the repo root, use a fresh title and path for a registered replication:

```powershell
python -m notebooks.prepare kaggle --title "E4B Seed39 replication 20261118" --out "Outputs\seed39-replica-package"
python -m kaggle_pkg.run_experiment check --package "Outputs\seed39-replica-package"
python -m kaggle_pkg.run_experiment launch --package "Outputs\seed39-replica-package" --output "Outputs\seed39-replica" --expected-version 1 --accelerator NvidiaL4
```

The checked-in notebook is **inspect-only**: it displays the profile without
mounting anything or loading a model. The prepare command creates a new,
execution-enabled notebook and recalculates its hashes. Don't toggle the
checked-in notebook or hand-edit a prepared package. This profile preserves
39 tasks, one pass, the Seed adapter on the fixer only, a base verifier, 32K,
and four L4s. Its 4,800 s wall cap is an upper bound of **5.33 device-hours**.
It needs the existing private datasets mounted under their registered names
(see `kernel-metadata.json` alongside the notebook). New arms, task counts,
windows and round plans don't belong in this exact-replication profile.

To confirm package integrity without a Kaggle account or GPU, run
`python -m kaggle_pkg.run_experiment check --package "notebooks\kaggle-seed39"`.
This verifies the local notebook and bundle, not remote dataset access or GPU
availability. The launcher rejects the inspect-only template.

## Paired E4B fixer thinking diagnostic

```powershell
python -m kaggle_pkg._build_e4b_fixer_thinking --rounds 5 --fixer-budget 2048
python -m kaggle_pkg.run_experiment check --package "Outputs\e4b-fixer-thinking-2048-r5-package"
```

Set the 1-5 paired rounds and treatment thinking budget (0-4,095) at build
time. Don't edit the generated notebook: it is frozen and hash-checked.
The profile uses 20 allowlisted Seed39 maintenance cases and a 90-minute
platform cap (six device-hours on four L4s). Both arms use the same
repair-decisions adapter, 32K context, and 5,000-token output cap. Only the
fixer's thinking budget changes; the control fixer and both verifiers stay at
4,096. Check `compiled_thinking.json` and the per-GPU `TASK_START` records
before interpreting the results. This is a screen on a selected practice
cohort, not a held-out evaluation.

## Monitor, recover, and score

| What you see | What to do |
|---|---|
| Upload returned a version; source read returns 403 | List **owned** notebooks. Kaggle can derive the slug from the title; use the actual slug only after checking that the private version matches the frozen source. Preserve both IDs in the receipt. **Do not push again.** |
| Monitor died or log is blank | Check the pinned version and receipt; `python -m kaggle_pkg.run_experiment resume --output "Outputs\seed39-replica"` is read-only on Kaggle. If push acceptance was ambiguous, reconcile first and only then use `--recover-version N` on the existing receipt. |
| All task rows printed; Kaggle still says `RUNNING` | Wait for terminal state and export. `kernels pull` gets source, not run outputs; use the pinned collector for raw evidence. |
| Kaggle `COMPLETE`, experiment `complete: false` | Report missing, ungraded and abnormal rows. Platform completion is not approval of the experiment. Don't silently rerun. |
| Need an actual leaderboard entry | This is separate and requires an explicit request. After the diagnostic finishes, use a verified `submission.zip` with the allowed agent files, exact adapter/config under `adapters/<alias>/`, and no tasks, traces, or base weights. Check the [official format](../comp_official/HARNESS_README.md), submit once, and verify the returned reference/status before considering any retry. |

Once a submission is authorized and quota is confirmed, the known-good
file-upload form is `kaggle competitions submit -c gemma-4-developer-agent
-f <verified-zip> -m "<description>"` (one line). The scorer serves one allowed
base on four L4s with TP4 and a 32,768-token window. The diagnostic uses four
TP1 lanes; it is not scorer parity even at the same context length.

Preserve the version-pinned notebook, registration/receipt, raw grades, test
logs, traces, patches and progress under one output root. A verified solve is a
completed, error-free attempt with nonempty test output, exit 0 and the right
observed route. Exit 1 can be a clean fail, but collection errors, timeout and
overflow are separate; an overflow can coexist with a failing grade. Gate
`ACCEPTED` is not a solve. At 32,768 tokens with 5,000 reserved for generation,
27,768 input tokens fit. An error reporting “at least 27,769” may be an early
tokenization cutoff, not the actual prompt length.

For comparison, report complete rounds separately, task/round denominators,
lower-tail scores, clean discordant pairs, and per-task gains/losses. A
separately executed arm is descriptive, not a contemporaneous paired control.
Never turn local percentages into a leaderboard prediction.

## Collecting outputs of a large run (added 2026-12-02)
- kaggle kernels output <slug> -p <dir> returns ONE _output_.zip for big outputs. Download it once, then extract only what
  you need with System.IO.Compression (PowerShell: [IO.Compression.ZipFile]::OpenRead(...), filter $_.FullName by regex,
  ExtractToFile). comfyops/e4b-scorerlike129-a: 277,493 entries, 2.0 GB; traces/logs/patches/test outputs (1,065 files)
  extracted in seconds. Much faster than fetching files one by one.
- Keep scratch out of /kaggle/working: anything written there is saved as output (the scorer-like sandbox's Pythons and
  package folders were 99% of that zip). Write build/venv folders under /tmp.
