"""Build colab_fasteval/arms_hyb/{C_v11, H3_parallel, H5_parallel}: best-of-N with HYBRID tools.

Smoke 3 (K arms, skill-only tools): E4B made 292 calls to the removed run_command/read_file/edit_file. Here the fixers
KEEP the native read/search tools (run_command, read_file, get_status, code-graph tools) on the shared repo root, which
stays at the original code until the selector runs. Only edit_file/write_file are removed: edits go through the
branch skill bok-c<i> (scripts/edit.py, scripts/write.py), which writes into the fixer's private copy _c<i>.
Prompt = v1.1 fixer.md with the edit instructions rewritten to the edit script and the shell-edit fallback removed.
Gates, setup (HIDE False), selector: as in the K arms (bok_src). Budgets: tool calls 80*N, turns 200*N, 15 min.
usage: python colab_fasteval/_build_arms_hyb.py"""
import hashlib
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "Outputs" / "_ep4d_err" / "arms" / "C_control"
BOK = ROOT / "colab_fasteval" / "bok_src"
OUT = ROOT / "colab_fasteval" / "arms_hyb"
KS = (3, 5)
MODEL = "gemma-4-e4b-it-qat-w4a16-ct"


def w(p, text):
    p.parent.mkdir(parents=True, exist_ok=True)
    data = text.encode("utf-8") if isinstance(text, str) else text
    assert b"\r" not in data, p
    p.write_bytes(data)


def fp(d):
    fs = {p.relative_to(d).as_posix(): p.read_bytes() for p in d.rglob("*") if p.is_file()}
    return hashlib.sha1(b"".join(k.encode() + fs[k] for k in sorted(fs))).hexdigest()[:12]


def rd(p):
    return p.read_text(encoding="utf-8")


def build_control():
    C = OUT / "C_v11"
    shutil.copytree(SRC, C, ignore=shutil.ignore_patterns("adapters"))
    fy = rd(C / "sub_agents/fixer.yaml")
    if "adapter: repair_decisions_v1\n" in fy:
        w(C / "sub_agents/fixer.yaml", fy.replace("adapter: repair_decisions_v1\n", "", 1))
    ag = rd(C / "agent.yaml")
    if "model:" not in ag:
        w(C / "agent.yaml", "# model: %s  (served model; for the driver's check)\n" % MODEL + ag)
    ev = rd(C / "eval_config.yaml")
    assert ev.count("max_time_minutes: 30") == 1
    w(C / "eval_config.yaml", ev.replace("max_time_minutes: 30", "max_time_minutes: 15"))
    return C


def hybrid_prompt(md, sk, n):
    """v1.1 fixer.md, with every edit instruction pointing at the branch edit script and no shell-edit fallback."""
    a = md.index("   Using `edit_file`: emit ALL THREE")
    b = md.index("   NOTE on reading a span:")
    edit_txt = (
        "   To EDIT, call `run_skill_script` with skill_name \"{s}\", file_path \"scripts/edit.py\" and an args object, in "
        "exactly this shape:\n"
        "   `{{\"skill_name\": \"{s}\", \"file_path\": \"scripts/edit.py\", \"args\": {{\"path\": \"rich/highlighter.py\", "
        "\"old_string\": \"    return re.compile(URL_RE)\", \"new_string\": \"    return re.compile(URL_RE, re.VERBOSE)\"}}}}`\n"
        "   `old_string` = the exact current text copied byte-for-byte from `read_file` output (NO line-number gutter), "
        "kept SHORT and UNIQUE; `new_string` = the replacement. The matcher is forgiving: exact, then "
        "whitespace-flexible (re-indenting for you). Match existing conventions/strings/types EXACTLY, including the "
        "sibling's message style.\n"
        "   `file_path` is ALWAYS \"scripts/edit.py\" (the script); the source file you change goes INSIDE args as "
        "\"path\". If the edit script replies STOP, the task is already decided: make no more tool calls and reply "
        "with one DONE line.\n"
        "   If the edit script says old_string was not found, it shows the closest lines: copy them exactly, or re-read "
        "that span with `read_file` or `run_command` "
        "(`sed -n 'A,Bp' <file>`) and copy it exactly. Never re-send the same call. After every applied edit the script "
        "runs the existing tests on your copy and returns `check`. ACCEPTED only means nothing obvious broke: make every "
        "other change the problem needs, then reply DONE. REJECTED shows what broke and UNDOES your edit (files back to "
        "the original text): make a different fix. An edit that would break Python syntax is refused, not applied. "
        "NEVER edit files with shell "
        "commands (no sed -i, no python write, no heredoc into a source file): only the edit script counts.\n").format(s=sk)
    md = md[:a] + edit_txt + md[b:]
    md = md.replace("THEN make the minimal fix with 1 `edit_file` call. That is your PRIMARY edit mechanism. Run a python "
                    "heredoc via `run_command` ONLY as a fallback if `edit_file` reports it could not match the anchor.",
                    "THEN make the minimal fix with 1 call of the edit script (below). It is your ONLY edit mechanism.")
    md = md.replace("The moment `edit_file` returns status \"ok\"",
                    "Once ALL the changes the problem needs are applied (each edit script call returned status \"ok\")")
    md = md.replace("(`edit_file` returned status \"ok\")",
                    "(every change the problem needs is applied and the last check was not REJECTED, or the script told "
                    "you to reply DONE)")
    md = md.replace("- Apply SOURCE edits with `edit_file` (step 2). The run_command python-replace shape is a fallback ONLY "
                    "after `edit_file` fails.",
                    "- Apply SOURCE edits ONLY with the edit script (step 2); shell edits are not seen by the checker.")
    for k in ("edit_file", "write_file", "<|\"|>"):
        assert k not in md, (k, md[max(0, md.find(k) - 200):md.find(k) + 100])
    head, sep, tail = md.partition("\n---\n")
    assert sep
    block = ("## HOW YOU EDIT IN THIS TASK (read this before anything else)\n"
             "{n} fixers work on this task at the same time. Reading and searching work as usual: `run_command`, "
             "`read_file`, `get_status` and the code tools look at the ORIGINAL repository. You have NO `edit_file` "
             "tool. Every edit goes through `run_skill_script` with skill_name \"{s}\" and file_path \"scripts/edit.py\" "
             "(args path, old_string, new_string); it applies the edit to your own private copy, which the checker "
             "tests. (To create a new file: file_path \"scripts/write.py\", args path, content.) Your edits are NOT "
             "visible to `read_file` or `run_command`. To see a file WITH your edits (needed before a second edit near "
             "the first one): file_path \"scripts/read.py\", args path (optional start_line, end_line). Do not call "
             "`load_skill`.\n\n").format(s=sk, n=n)
    return head + sep + block + tail


def build_h(N):
    K = OUT / ("H%d_parallel" % N)
    K.mkdir()
    w(K / "eval_config.yaml", "evaluation:\n  max_time_minutes: 15\n  max_tool_calls: %d\n  max_turns: %d\n"
                              "  timeout_seconds: 300\n" % (80 * N, 200 * N))
    w(K / "agent.yaml",
      "# model: %s  (every LLM sub-agent; this line also satisfies gpu_ab_run's model check)\n"
      "name: agent_e4b_best_of_%d_hybrid\nagent_class: SequentialAgent\n"
      "description: %d fixer+gate branches in parallel (copies made by the first edit, no setup agent), then a selector submits one (%d)\n"
      "sub_agents:\n  - config_path: sub_agents/branches.yaml\n"
      "  - config_path: sub_agents/selector.yaml\n" % (MODEL, N, N, N))
    w(K / "sub_agents/configs/sampling.yaml", rd(SRC / "sub_agents/configs/sampling.yaml"))
    w(K / "sub_agents/branches.yaml",
      "name: branches\nagent_class: ParallelAgent\ndescription: %d independent fixer+gate branches, one repo copy each\n"
      "sub_agents:\n%s" % (N, "".join("  - config_path: branch_%d.yaml\n" % i for i in range(1, N + 1))))
    fixer_md = rd(SRC / "sub_agents/prompts/fixer.md")
    setup_src = rd(BOK / "setup.py").replace("\nN = 3\n", "\nN = %d\n" % N).replace("\nHIDE = True ", "\nHIDE = False ")
    for i in range(1, N + 1):
        sk = "bok-c%d" % i
        w(K / ("sub_agents/branch_%d.yaml" % i),
          "name: branch_%d\nagent_class: SequentialAgent\ndescription: fixer %d edits _c%d, then gate %d judges it\n"
          "sub_agents:\n  - config_path: fixer_c%d.yaml\n  - config_path: gate_c%d.yaml\n" % (i, i, i, i, i, i))
        w(K / ("sub_agents/fixer_c%d.yaml" % i),
          "name: fixer_c%d\nmodel: %s\ninclude_contents: none\ninstruction: !include prompts/fixer_c%d.md\n"
          "tools:\n  - run_command\n  - read_file\n  - get_status\n  - get_code_neighbors\n  - search_similar_code\n"
          "  - get_code_subgraph\nskills:\n  - skills/%s\ngenerate_content_config: !include configs/sampling.yaml\n"
          % (i, MODEL, i, sk))
        w(K / ("skills/%s/SKILL.md" % sk),
          "---\nname: %s\ndescription: Fixer %d's edit tools. scripts/edit.py replaces text in a file (args path, "
          "old_string, new_string); scripts/write.py writes a new file (args path, content); scripts/read.py shows a file "
          "with your edits (args path, start_line, end_line). Ordinary repository paths.\n"
          "---\nCall a script with run_skill_script and an args object. Do not call load_skill.\n" % (sk, i))
        for mode in ("edit", "write", "read"):
            w(K / ("skills/%s/scripts/%s.py" % (sk, mode)),
              "import os\nimport runpy\nos.environ['BOK_BRANCH'] = '%d'\nos.environ['BOK_MODE'] = '%s'\n"
              "runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tools.py'), run_name='__main__')\n"
              % (i, mode))
        w(K / ("skills/%s/scripts/tools.py" % sk), rd(BOK / "tools.py"))
        w(K / ("skills/%s/scripts/bok_gate.py" % sk), rd(BOK / "bok_gate.py"))
        w(K / ("skills/%s/scripts/setup.py" % sk), setup_src)
        w(K / ("sub_agents/prompts/fixer_c%d.md" % i), hybrid_prompt(fixer_md, sk, N))
        w(K / ("sub_agents/gate_c%d.yaml" % i),
          "name: gate_c%d\nmodel: %s\ninclude_contents: none\n"
          "instruction: !include prompts/gate_c%d.md\ntools:\n  - get_status\nskills:\n  - skills/bok\n"
          "generate_content_config: !include configs/sampling.yaml\n" % (i, MODEL, i))
        w(K / ("sub_agents/prompts/gate_c%d.md" % i),
          "You are GATE %d. Fixer %d has just edited its private copy of the repository. Do exactly this:\n"
          "1. Call `run_skill_script` with skill_name \"bok\" and file_path \"scripts/gate_c%d.py\". Do NOT call "
          "`load_skill` first. Make this ONE tool call only.\n"
          "2. Then reply with exactly one line, `DONE %d`, and make NO more tool calls.\n"
          "You never edit code and you never submit. Keep thinking to one sentence.\n" % (i, i, i, i))
        w(K / ("skills/bok/scripts/gate_c%d.py" % i),
          "import os\nimport runpy\nos.environ['BOK_BRANCH'] = '%d'\n"
          "runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'bok_gate.py'), run_name='__main__')\n" % i)
    w(K / "sub_agents/setup_loop.yaml",
      "name: setup_loop\nagent_class: LoopAgent\nmax_iterations: 2\n"
      "description: run setup twice (idempotent) so one flaky setup call cannot skip it\n"
      "sub_agents:\n  - config_path: setup.yaml\n")
    w(K / "sub_agents/setup.yaml",
      "name: setup\nmodel: %s\ninclude_contents: none\ninstruction: !include prompts/setup.md\n"
      "tools:\n  - get_status\nskills:\n  - skills/bok-setup\ngenerate_content_config: !include configs/sampling.yaml\n" % MODEL)
    w(K / "skills/bok-setup/SKILL.md",
      "---\nname: bok-setup\ndescription: Makes the private repository copies. Its only script is scripts/setup.py.\n---\n"
      "Run scripts/setup.py with no arguments via run_skill_script. There is no other script.\n")
    w(K / "skills/bok-setup/scripts/setup.py", setup_src)
    w(K / "sub_agents/prompts/setup.md",
      "You are SETUP. Do exactly this:\n1. Call `run_skill_script` with skill_name \"bok-setup\" and file_path "
      "\"scripts/setup.py\". Do NOT call `load_skill` first. Make this ONE tool call only.\n"
      "2. Then reply with exactly one line, `READY`, and make NO more tool calls.\nKeep thinking to one sentence.\n")
    w(K / "sub_agents/selector.yaml",
      "name: selector\nmodel: %s\ninclude_contents: none\ninstruction: !include prompts/selector.md\n"
      "tools:\n  - get_status\n  - submit_patch\nskills:\n  - skills/bok\n"
      "generate_content_config: !include configs/sampling.yaml\n" % MODEL)
    w(K / "sub_agents/prompts/selector.md",
      "You are the SELECTOR. %d fixers have finished. Do exactly this:\n"
      "1. Call `run_skill_script` with skill_name \"bok\" and file_path \"scripts/choose.py\". Do NOT call `load_skill` first.\n"
      "2. When its output contains `Call submit_patch now`, call `submit_patch` ONCE.\n"
      "3. Then reply with one short sentence and make NO more tool calls.\n"
      "You never edit code. One tool call per turn. Keep thinking to one sentence.\n" % N)
    w(K / "skills/bok/SKILL.md",
      "---\nname: bok\ndescription: Best-of-%d helpers. scripts/gate_c<N>.py judges copy N; scripts/choose.py puts the "
      "chosen candidate in the repository for submit_patch.\n---\n"
      "Run the one script your instructions name, with no arguments, via run_skill_script. Do not call load_skill.\n" % N)
    for name in ("bok_gate.py", "choose.py"):
        src = rd(BOK / name)
        if name == "choose.py":
            assert src.count("\nN = 3\n") == 1
            src = src.replace("\nN = 3\n", "\nN = %d\n" % N)
        w(K / "skills/bok/scripts" / name, src)
    w(K / "skills/bok/scripts/setup.py", setup_src)
    return K


if __name__ == "__main__":
    if OUT.exists():
        shutil.rmtree(OUT)
    for d in [build_control()] + [build_h(n) for n in KS]:
        print(d.name, fp(d), sum(1 for p in d.rglob("*") if p.is_file()), "files")
