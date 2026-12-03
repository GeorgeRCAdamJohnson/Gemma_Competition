"""Build colab_fasteval/arms_h3l/{H3_parallel, H3L_parallel} for the crash-fix A/B.
H3_parallel  = colab_fasteval/arms_hyb/H3_parallel copied byte-for-byte (the arm under test, hash 188c460d73f4).
H3L_parallel = H3 with two changes aimed at the TaskGroup crash (a ContextWindowExceededError in ONE branch cancels the
ParallelAgent, the selector never runs, the root is untouched -> empty patch):
  1. fresh-context retries: each branch is a LoopAgent(max_iterations 3) of [fixer_c<i>, gate_c<i>] (the control's
     LoopAgent shape). A REJECTED in-branch check undoes the edit and tells the fixer to end its turn; the gate replies
     `RETRY: <failure>`, and the next iteration's fixer starts from that message only (include_contents none), instead of
     piling retries into one growing context. ACCEPTED (or a kept docs-only edit) -> the gate replies FINISHED and later
     iterations end at once.
  2. provisional root: every ACCEPTED check puts the branch's diff in the repository root (the first accepted branch
     owns the root; it keeps it updated), so the harness's fallback diff scores it if another branch crashes later.
     The selector already reverses any root diff before applying its choice.
Code: bok_src tools.py / bok_gate.py with FRESH = True; prompts patched below. Budgets unchanged (240 calls, 600 turns, 15 min).
usage: python colab_fasteval/_build_arm_h3l.py"""
import hashlib
import json
import shutil
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
H3 = ROOT / "colab_fasteval" / "arms_hyb" / "H3_parallel"
BOK = ROOT / "colab_fasteval" / "bok_src"
OUT = ROOT / "colab_fasteval" / "arms_h3l"
N = 3
sha = lambda b: hashlib.sha256(b).hexdigest()


def arm_hash(d):
    files = {p.relative_to(d).as_posix(): sha(p.read_bytes()) for p in sorted(d.rglob("*"))
             if p.is_file() and "__pycache__" not in p.parts}
    return sha(json.dumps(files, sort_keys=True).encode())[:12], len(files)


def w(p, text):
    data = text.encode("utf-8") if isinstance(text, str) else text
    assert b"\r" not in data, p
    p.write_bytes(data)


def fresh(name):
    src = (BOK / name).read_text(encoding="utf-8")
    assert src.count("\nFRESH = False") == 1, name
    return src.replace("\nFRESH = False", "\nFRESH = True", 1)


REJ_OLD = ("REJECTED shows what broke and UNDOES your edit (files back to the original text): make a different fix.")
REJ_NEW = ("REJECTED shows what broke and UNDOES your edit (files back to the original text): then reply "
           "`DONE: rejected` at once and make NO more tool calls; a fresh attempt follows, told what failed.")
RETRY_OLD = "5. RETRY RULE: if the latest message is `RETRY: ...`"
FINISHED_RULE = ("0. FINISHED RULE: if the latest message is exactly `FINISHED`, your branch already has an accepted fix: "
                 "reply `DONE` immediately and make NO tool calls.\n")


def build():
    assert arm_hash(H3)[0] == "188c460d73f4", arm_hash(H3)
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    shutil.copytree(H3, OUT / "H3_parallel")
    L = OUT / "H3L_parallel"
    shutil.copytree(H3, L)
    ag = (L / "agent.yaml").read_text(encoding="utf-8")
    ag = ag.replace("name: agent_e4b_best_of_3_hybrid\n", "name: agent_e4b_best_of_3_hybrid_loop\n", 1)
    ag = ag.replace("description: 3 fixer+gate branches in parallel",
                    "description: 3 fixer+gate LOOP branches (fresh-context retries, provisional root) in parallel", 1)
    w(L / "agent.yaml", ag)
    gate_src = fresh("bok_gate.py")
    for i in range(1, N + 1):
        w(L / ("sub_agents/branch_%d.yaml" % i),
          "name: branch_%d\nagent_class: LoopAgent\nmax_iterations: 3\n"
          "description: fixer %d edits _c%d, gate %d judges it; a rejected attempt is undone and retried with a fresh "
          "context (max 3)\nsub_agents:\n  - config_path: fixer_c%d.yaml\n  - config_path: gate_c%d.yaml\n"
          % (i, i, i, i, i, i))
        w(L / ("skills/bok-c%d/scripts/tools.py" % i), fresh("tools.py"))
        w(L / ("skills/bok-c%d/scripts/bok_gate.py" % i), gate_src)
        md = (L / ("sub_agents/prompts/fixer_c%d.md" % i)).read_text(encoding="utf-8")
        assert md.count(REJ_OLD) == 1 and md.count(RETRY_OLD) == 1, i
        md = md.replace(REJ_OLD, REJ_NEW, 1)
        md = md.replace("## Workflow (tight)\n", "## Workflow (tight)\n" + FINISHED_RULE, 1)
        assert FINISHED_RULE in md
        w(L / ("sub_agents/prompts/fixer_c%d.md" % i), md)
        w(L / ("sub_agents/prompts/gate_c%d.md" % i),
          "You are GATE %d. Fixer %d has just worked on its private copy of the repository. Do exactly this:\n"
          "1. Call `run_skill_script` with skill_name \"bok\" and file_path \"scripts/gate_c%d.py\". Do NOT call "
          "`load_skill` first. Make this ONE tool call only.\n"
          "2. The script's output ends with a line `Reply exactly: <TEXT>`. Reply with exactly <TEXT> (for example "
          "`FINISHED`, or `RETRY: ...` with the text it gives) and make NO more tool calls.\n"
          "You never edit code and you never submit. Keep thinking to one sentence.\n" % (i, i, i))
    w(L / "skills/bok/scripts/bok_gate.py", gate_src)
    # H3P = H3 + provisional root at in-branch check time only (no loop, prompts unchanged)
    P = OUT / "H3P_parallel"
    shutil.copytree(H3, P)
    prov = lambda name: (BOK / name).read_text(encoding="utf-8").replace("\nPROV_CHECK = False", "\nPROV_CHECK = True", 1)
    assert "\nPROV_CHECK = True" in prov("tools.py") and "\nPROV_CHECK = True" in prov("bok_gate.py")
    ag = (P / "agent.yaml").read_text(encoding="utf-8")
    w(P / "agent.yaml", ag.replace("name: agent_e4b_best_of_3_hybrid\n", "name: agent_e4b_best_of_3_hybrid_prov\n", 1))
    for i in range(1, N + 1):
        w(P / ("skills/bok-c%d/scripts/tools.py" % i), prov("tools.py"))
        w(P / ("skills/bok-c%d/scripts/bok_gate.py" % i), prov("bok_gate.py"))
    w(P / "skills/bok/scripts/bok_gate.py", prov("bok_gate.py"))
    # H3P2 = H3P + two fixer-prompt additions from the H3/H3P trace read (Outputs/_h3p_branch_stats.py):
    #  (a) crashed branches re-read the same files 2.5x (vs 1.2x solved): the fixer re-reads to check its edit, but
    #      read_file shows the ORIGINAL (edits live in its copy) -> point it at scripts/read.py, never re-read a file;
    #  (b) 308 run_skill_script calls failed with "Argument 'skill_name' is required." -> a standalone reminder.
    P2 = OUT / "H3P2_parallel"
    shutil.copytree(P, P2)
    ag = (P2 / "agent.yaml").read_text(encoding="utf-8")
    w(P2 / "agent.yaml", ag.replace("name: agent_e4b_best_of_3_hybrid_prov\n", "name: agent_e4b_best_of_3_hybrid_prov2\n", 1))
    for i in range(1, N + 1):
        pp = P2 / ("sub_agents/prompts/fixer_c%d.md" % i)
        md = pp.read_text(encoding="utf-8")
        anchor = "Do not call `load_skill`.\n\n"
        assert md.count(anchor) == 1, i
        add = ("AFTER AN EDIT, `read_file` and `run_command` still show the ORIGINAL file (your edit is only in your copy), "
               "so re-reading a file you edited shows NO change: never do it. To check a change, call scripts/read.py "
               "with start_line/end_line around it. Never read the same whole file twice: for a span you already saw, use "
               "`run_command` with `sed -n 'A,Bp' <file>`.\n"
               "EVERY `run_skill_script` call needs ALL of: \"skill_name\": \"bok-c%d\", \"file_path\": \"scripts/edit.py\" "
               "(or write.py / read.py) and \"args\". A call without \"skill_name\" FAILS and wastes a turn.\n\n" % i)
        md = md.replace(anchor, "Do not call `load_skill`.\n" + add, 1)
        shape = "   `old_string` = the exact current text copied byte-for-byte"
        assert md.count(shape) == 1, i
        md = md.replace(shape, "   (Always include \"skill_name\": \"bok-c%d\" - it is required.)\n" % i + shape, 1)
        w(pp, md)
    # H3S = H3P + one selector change: a tie-break (no two accepted candidates agree) picks the fewest changed files
    S = OUT / "H3S_parallel"
    shutil.copytree(P, S)
    ag = (S / "agent.yaml").read_text(encoding="utf-8")
    w(S / "agent.yaml", ag.replace("name: agent_e4b_best_of_3_hybrid_prov\n", "name: agent_e4b_best_of_3_hybrid_prov_fewest\n", 1))
    ch = (BOK / "choose.py").read_text(encoding="utf-8")
    assert ch.count("\nFEWEST_FILES = False") == 1 and ch.count("\nN = 3\n") == 1
    w(S / "skills/bok/scripts/choose.py", ch.replace("\nFEWEST_FILES = False", "\nFEWEST_FILES = True", 1))
    for d in (OUT / "H3_parallel", L, P, P2, S):
        print(d.name, *arm_hash(d))
    return L


if __name__ == "__main__":
    build()
