---
name: task-memory
description: Recalls this task's saved candidate patches, observed gate feedback, and actual workspace state after rollback. Feedback is evidence, not correctness ground truth.
---
On EVERY fixer invocation, including the first, call `run_skill_script` with
`skill_name="task-memory"`, `file_path="scripts/memory.py"`,
`args={"action": "recall"}` before investigating or editing.
Use that TOOL, not `run_command`: the script is a skill resource, not a file
under the task repository's `scripts/` directory. Do not try to run it with
`python3 scripts/memory.py` or search for it in the repository.

The gate automatically checkpoints candidates BEFORE rollback and records the
workspace AFTER rollback/restoration. State lives in this task's Git metadata,
not in the submitted patch. No state is shared between repositories.

Recall reports immutable candidate IDs/hashes and which candidates exactly match
the current workspace. Change-first previews retain file/hunk headers and changed
lines, omitting unchanged context and metadata; they are NOT apply-ready patches.
Long gate observations are abridged to the verdict, a reported test and an
assertion/error when available. They remain observations, not correctness labels.
Previews may still be truncated; `args={"action": "show", "candidate": 1}` reads
the original saved patch, without changing its bytes.
For long patches, continue with the reported `offset` argument. Recall is
limited to 4,000 characters; patch reads to 3,000, below the harness output cap.
Read the relevant current source span before editing; a saved patch is NOT
necessarily applied. Recall is not permission to restore or submit it blindly.

A gate rejection is not proof the requested fix is wrong. Compare its reported
test expectation with the task's exact contract. Preserve that distinction.
Gate acceptance is also not a hidden-test success.

After your focused issue-contract check, save a short evidence note using
`args={"action": "note", "note": "Contract: ... Target: ... Observed: ... Uncertain: ..."}`.
Notes are hypotheses from the agent, not verified labels. Do not spend extra
calls writing notes when the edit budget is low.

The always-visible fixer prompt also teaches show/note; loading this body is
not required to discover them. Historical failures describe their saved
candidate, not necessarily the current source. If `gate_finalized` is true,
stop editing and let the verifier submit the finalized candidate.
The experimental control uses the same protocol but withholds candidate
previews, saved notes and full-patch reads. The common gate still stores its
own candidates for the same deterministic restoration policy.
