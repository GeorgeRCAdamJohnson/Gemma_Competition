# Gemma 4 Developer Agent — Competition Work

Declarative-YAML agent for the Kaggle **Gemma 4 Developer Agent** competition.
The scorer runs the submitted agent on hidden tasks; the practice benchmark
is separate. This repo evaluates both 31B and E4B, with one base model per
submission. Submissions package agent configuration, prompts, permitted
skills, and optional LoRA adapters, not an arbitrary Python entrypoint.

## Running experiments: start here

| Workflow | Runbook | Notebook |
|---|---|---|
| Kaggle competition evaluation | [Kaggle best practices](docs/KAGGLE_BEST_PRACTICES.md) | [Seed39 evaluation template](notebooks/kaggle-seed39/kaggle-seed39.ipynb) |
| Colab runtime setup, consent and recovery | [Colab best practices](docs/COLAB_BEST_PRACTICES.md) | [Colab seed pilot template](notebooks/colab-seed-pilot.ipynb) |
| Experimental E4B LoRA training | [Colab and LoRA best practices](docs/COLAB_BEST_PRACTICES.md) | [Editable long-context Colab notebook](train/colab_e4b_lora_training.ipynb) |
| LoRA data, training, export and serving checks | [LoRA best practices](docs/LORA_BEST_PRACTICES.md) | [Kaggle seed training pilot](train/kaggle_evidence_to_edit_pilot.ipynb) |

Use the runbooks for procedure; use [HANDOFF.md](HANDOFF.md) and the newest
[experiment log entries](GEMMA_EXPERIMENT_LOG.md) for what has actually run.

**Competition closed 2026-12-02.** Post-mortem: [docs/LESSONS_LEARNED.md](docs/LESSONS_LEARNED.md). Starting a new
competition: [docs/NEXT_COMPETITION_HANDOFF.md](docs/NEXT_COMPETITION_HANDOFF.md).

## What's here

- `GEMMA_EXPERIMENT_LOG.md` — the full append-only research log: every version's pre-registered bar,
  measured result, and verdict. The honest trail (nulls included).
- `submit_vN/` — each agent version. `notebook_src.py` is the source; `_assemble.py` builds the
  `.ipynb` that Kaggle runs; `kernel-metadata.json` is the kernel config. The agent definition
  (agent.yaml / prompts/system.md / configs/sampling.yaml / eval_config.yaml) is written inline by the
  notebook and is the scored artifact inside `submission.zip`.
- `local_eval/` — a local warm-server harness (llama.cpp) that runs the agent loop + gold-test verify
  for fast, free iteration (weaker stand-in model; mechanics/ranking only).
- `colab_fasteval/` — a Colab warm-server harness that runs the REAL 31B w4a16 off Kaggle quota and
  loops config variants against one warm server (the fast dev gate).
- `train/`, `train_kaggle/` — LoRA (QLoRA) training scaffolding for a loop-discipline adapter.
- `probe_*.py` — model-free analyses of the 129 gold patches (sibling-conformance, mistake shapes,
  localization signal, etc.).
- `comp_files/` — competition reference: `HARNESS_README.md` (the authoritative harness spec) + sample
  agent configs. Large data (graphs/embeddings/snapshots/model/wheels) is gitignored.

## Key findings (see the log for the measured detail)

- **Localization word-traps**: the problem's symptom word often points at the WRONG file (e.g. "inline
  table" → `markdown.py`, not `table.py`). An anti-word-trap localization rule reliably reaches the right
  file on the 31B.
- **Trajectory length is the hidden lever**: the harness compacts history (retain ~5 events) and (per a
  confirmed vLLM/ADK bug) drops reasoning between tool calls, so LONG runs lose coherence and loop. SHORT
  runs that finish before compaction stay coherent.
- **Edit-guillotine**: `edit_file` is budget-gated; the agent that localizes correctly often runs out of
  calls before landing the edit. Budget too tight (12) guillotines; too loose (40) wanders/times out.
- **Prompt rules decay in the long zone**: edit-early / anti-loop instructions get ignored past ~call 10-15
  — pointing at a weights-level (LoRA) fix for loop discipline.
- **fastapi has an `inline_snapshot` dependency gap** affecting ~18 tasks (collection failures); rich is
  unaffected — one reason this work is rich-focused.

## Author
George / Adam Johnson (Kaggle: comfyops, HF: bigesta)

## Check history before another experiment

In the VS Code chat agent picker, select **Gemma Experiment Reviewer**. The
[agent definition](../.github/agents/gemma-experiment-reviewer.agent.md) lives in the
parent Kaggle workspace's `.github/agents/` folder; open that workspace to discover it.
It is read-only and uses targeted searches of the log, existing KB, proposals,
submission records, and actual run artifacts rather than loading the entire history.
The [workspace instructions](../.github/copilot-instructions.md) also require a
history check for Gemma experiment recommendations in normal chats.

Example requests:

- "Have we already tested this idea: shorten the E4B prompt? Compare the nearest runs."
- "12B fails with hidden_size 3840 versus 256. Find the existing fix before changing code."
- "Review submit_remap_e4b against submit_size_e4b. What is measured, and what remains unproven?"

The reviewer returns **ALREADY-TESTED**, **KNOWN-FIX**, **REPLICATE**, **NEW-AXIS**,
**CONFOUNDED**, or **NEEDS-EVIDENCE**, with source links and one recommended next action.
It cannot run experiments, edit the log, or submit to Kaggle. Its recommendation is
advisory, not a deterministic execution block. The generated KB may lag newer runs;
the reviewer must check the underlying evidence and later corrections.
