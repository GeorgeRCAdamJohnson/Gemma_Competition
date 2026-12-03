# LoRA training for the Gemma competition

**Use three distinct acceptance checks:** training/export, serving/routing,
and actual repair. Passing any one does not pass the next.

## Pick the right reference

| Need | Reference |
|---|---|
| Repeat the working Colab seed pilot | [Colab template and start instructions](COLAB_BEST_PRACTICES.md) |
| Run the equivalent one-L4 Kaggle engineering pilot | [Runnable Kaggle pilot](../train/kaggle_evidence_to_edit_pilot.ipynb) and [builder](../train/build_evidence_to_edit_notebook.py). Private/internet-off, pinned E4B model and wheelhouse. Its runnable GPU path was built and CPU-tested; the recorded successful seed training was on Colab. |
| Learn from the 32-update p5 training run | [Tool-state spec](../LORA_TOOL_USE_SPEC.md) and [Colab p5 notebook](../train/colab_tool_lora_ide.ipynb). Reuse the infrastructure, not an expectation that its curriculum will improve repair. |
| Build a qualifying full evidence-to-edit corpus | [Evidence-to-edit spec](../LORA_EVIDENCE_TO_EDIT_SPEC.md). The [full-corpus Kaggle notebook](../train/kaggle_evidence_to_edit.ipynb) is deliberately gated, not the runnable pilot. |

## Repeatable workflow

1. **Train the missing decision.** Audit raw traces, grades and retained
   patches before choosing labels. p5 had zero terminal `edit_file` or
   `write_file` targets in its 2,048 training examples. Evidence-to-edit
   teaches the next native repair edit from evidence already available to the
   fixer, not the verifier, a proposed patch in prose, or the test oracle.
   Test candidate preservation and handoff as separate changes.
2. **Verify data before GPU use.** Use independent non-security programs,
   split by source lineage/family, exclude benchmark tasks, reference fixes,
   near-duplicates and sensitive material. Replay the baseline and positive
   with the native tool; a cleanly applicable wrong edit should fail the
   intended assertion. Keep oracle receipts separate from model inputs and
   sealed labels inaccessible to training. Check the actual tokenizer,
   rendered native calls, truncation and assistant-only masks.
3. **Freeze the environment and budget.** Use exact supported packed Kaggle
   base weights, not a similar Hugging Face checkpoint. Pin the model
   version/hash, data files, dependency versions, adapter targets, rank,
   alpha, seed, steps, batch/accumulation, token cap, runtime, cleanup and
   promotion rule. Do a disposable bounded pilot before expanding a corpus
   or spending more GPU time.
4. **Validate the training/export.** Check actual target coverage before
   stepping, finite losses and nonzero finite gradients, base/reference
   fidelity, zero-adapter equality, nonzero adapter effect and native reload
   equivalence. Save per-update native checkpoints plus the mapped export,
   config, hashes, loss/validation report, device/peak memory and time.
   The mapped adapter should independently reload without inheriting session
   state. Small NLL changes are not evidence of repair lift.
5. **Validate deployment.** Upload only the exact mapped adapter and config
   to an approved private versioned Kaggle dataset; never upload credentials,
   base weights, or training/oracle data with it. Require route, repeatable
   effect, native parser and context checks on every intended lane before the
   first evaluation task. Keep the verifier on base if only the fixer was
   trained. Follow the [Kaggle runbook](KAGGLE_BEST_PRACTICES.md).
6. **Measure repairs.** Use unchanged prompts, budgets, tool surface, model
   and cohort unless that is the variable under test. Prefer a concurrent
   paired comparator when estimating lift; a separate repeat only compares
   distributions descriptively. Report actual grades, errors, per-task
   retention, round floors and traces—not only averages or a best round.

## Hard-won E4B details

- The working packed path restored Torch `2.10.0`, Transformers `5.13.1`,
  compressed-tensors `0.15.0.1`, PEFT `0.21.3`, Accelerate `1.15.0`,
  safetensors `0.8.0`, and jsonschema `4.26.0`. Transformers 5 chat templates
  can return `BatchEncoding`; choose `return_dict=False` when the caller
  needs token IDs. Check reference-prompt length before model loading.
- The pinned E4B q/v rank-8 alpha-4 recipe has **q42 + v24** modules and
  **132 exported tensors**; 18 shared-KV layers make q and v counts
  different. Don't relax the count to make preflight green. These counts
  are not portable to 31B. Transfer the curriculum and validation method,
  not the E4B weights or assumed target counts.
- The three-update Colab seed completed all engineering gates on one L4
  (peak 14.34 GiB; ~0.468 CU estimated from the launch cell, distinct from
  the displayed balance delta). Its five fixture families are not the
  production tool surface or the qualifying full corpus.
- Seed's first Kaggle score39 diagnostic verified 13/39 with correct routing;
  that shows evaluation worked and motivates repeats, not a leaderboard
  forecast. Don't substitute a successful engineering pilot, an accepted
  patch, or one high round for a registered repair comparison.
