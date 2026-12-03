# Multi-flaw E4B LoRA v1: spec (2026-11-25)

Purpose: train one experimental E4B adapter on the 81 real repair records so the agent makes the right edit after
exploring (the recurring "right file, wrong fix" failure). Seven days remain; this is an experimental run, not a
qualified dataset. Results are judged by the evaluation in section 6, not by training loss.

## 1. Data
- Source: `Outputs/selected-training-mechanisms-projection-20261124-v1/`.
  - `data.jsonl` (81 rows; gives `source_group` per id), SHA-256 `f86924cf…9799`.
  - `encoding.json` (pre-tokenised `input_ids` and `prefix` per row, fixer surface, `enable_thinking=true`); its
    `signature.data_sha256` must equal the SHA-256 of `data.jsonl`. Using the stored tokens avoids any tokenizer or
    chat-template drift.
- The surface is the same fixer system prompt as `agent_ca5/prompts/system.md` and `kaggle_pkg/taskdefs/system.md`.
- Supervision: only tokens after `prefix` (the final assistant turn: reasoning plus the `edit_file` call). Prompt and
  tool outputs are masked. No truncation.
- Lengths: 4,528-12,025 full tokens (median 5,053); 53-4,668 target tokens; 468,862 full / 43,262 target tokens.
- No overlap with evaluation repos: training repos are packaging, funcy, humanize, babel, dateutil, cerberus,
  exif-py; the eval DB holds fastapi, rich, requests, httpx only.

## 2. Split (by repository, fixed)
- Excluded: `babel-1132` (quarantined: benchmark identifier match).
- Validation (10): every row from `dateutil/dateutil` (7), `pyeve/cerberus` (2), `ianare/exif-py` (1).
- Train (70): `pypa/packaging` 30, `Suor/funcy` 18, `python-humanize/humanize` 14, `python-babel/babel` 8.

## 3. Training settings (editable in the notebook)
Starting point is Dmitrii Gluzdov's public E4B recipe (`Outputs/intel_gemma_lora_kit/e4b_training_recipe.md`:
r16, alpha 8, lr 2e-5, q/k/v/o + gate/up/down, 37 updates; 7 vs 5 base on his 40-task panel).
- LoRA r=16, alpha=8 (scale 0.5), dropout 0.05, all seven projections that exist in each layer.
  Do not raise alpha/r above 0.5 without a reason: log L2452 records alpha 32 / r 16 trained to loss 0.30 collapsing
  tool-call arguments.
- AdamW lr 2e-5, betas (0.9, 0.999), weight decay 0.01, 5% linear warmup then cosine to 10%; grad clip 1.0.
- Accumulation 4 examples per update, 2 epochs, seeded shuffle per epoch: 18 updates/epoch, 36 total.
- Loss: target-token-weighted sum per window, using the tested 512-token checkpointed chunk loss
  (`chunked_repair_loss_v1`) and gradient checkpointing.
- Base: packed E4B `gemma-4-e4b-it-qat-w4a16-ct/2` on Drive, dequantised to bf16 with the existing
  `packed_memory_lora.load_text_model` (model.safetensors 11,513,861,828 B).

## 4. Run and outputs
- GPU: one L4 (the tested path: p5 and the 12,025-token probe, 21.6 GB peak with q/v r8). A larger single GPU is
  allowed. If a window hits CUDA OOM it is skipped and logged; the run aborts if more than 10% of windows are skipped.
- Estimated time on L4: ~10 min staging, ~17-20 min/epoch, ~50-60 min total.
- Drive output `gemma_fasteval/lora_runs/<RUN_TAG>/`:
  - `status.json` rewritten after every update (step, loss, ETA, peak memory) for remote monitoring.
  - `curve.jsonl`, `val.jsonl` (validation NLL before training and after each epoch).
  - `checkpoints/step_NNNNNN/` every 6 updates and at each epoch end: serving-format adapter plus optimizer state;
    `RESUME=True` continues from the latest one after a disconnect.
  - `adapter/` final serving-format adapter (tensor names under `model.language_model.layers.`, short
    `target_modules`), `report.json`.
- Checks kept (cheap): finite non-zero gradients, adapter on/off logit difference > 0, reload equivalence. Skipped
  to save time: the CPU reference-fidelity load (already passed for this exact checkpoint SHA in p5).

## 5. Known risks
- 70 examples, 36 updates: the effect may be small. Checkpoints allow picking an earlier or later point.
- Memory on L4 with MLP adapters at 12K tokens is untested; OOM skip covers the four rows over 10K tokens.
- Serving: our experiment runner `kaggle_pkg/tool_lora_runner.py` hard-codes `max_lora_rank=8`; the eval must use
  16. The official scorer sizes the rank from the adapter (`comp_official/HARNESS_README.md` L169).
- MLP adapters slow decoding; the speed gate below applies.

## 6. Evaluation (pre-register before launch)
- Tasks: the 17 swing + 5 hard E4B tasks, against the existing 100-attempt baseline
  (`Outputs/e4b-swing-task-repeats-r100/RESULTS_TABLE.md`).
- Measures: solves, conversion (gold-file edit to solve), recurring wrong fix, overflow rate, mean attempt time.
- Pass: solve rate up by at least the detectable effect for the run size (gpu-usage rule 1), no rise in overflow,
  time ratio <= 1.10. Otherwise the adapter is not submitted.
