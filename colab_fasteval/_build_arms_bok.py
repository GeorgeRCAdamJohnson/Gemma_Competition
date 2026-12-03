"""Build colab_fasteval/arms_bok/{C_v11, K3_parallel, K5_parallel}.

C_v11 = the v1.1 no-LoRA t15 submission policy (the arm folder of the v1.1 A/Bs minus the adapter, max_time_minutes 15),
        i.e. what `gemma-submit-e4b-v11-t15-nolora` ships.
K<N>_parallel = best-of-N: SequentialAgent [setup -> ParallelAgent(N x SequentialAgent[fixer_c<i>, gate_c<i>]) -> selector].
        Fixer prompt = the v1.1 fixer.md plus a private-copy block; sampling, tools and gate logic as in v1.1.
        Budgets: max_tool_calls 80*N and max_turns 200*N (the N fixers share the per-task counters, so each sees
        roughly the same remaining-call trajectory as one fixer in v1.1); max_time_minutes 15 as in C_v11.
        The scripts in bok_src carry `N = 3`; the builder rewrites that constant per arm.
usage: python colab_fasteval/_build_arms_bok.py"""
import hashlib
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "Outputs" / "_ep4d_err" / "arms" / "C_control"
BOK = ROOT / "colab_fasteval" / "bok_src"
OUT = ROOT / "colab_fasteval" / "arms_bok"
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


def build_control():
    C = OUT / "C_v11"
    shutil.copytree(SRC, C, ignore=shutil.ignore_patterns("adapters"))
    fy = (C / "sub_agents/fixer.yaml").read_text(encoding="utf-8")
    if "adapter: repair_decisions_v1\n" in fy:
        w(C / "sub_agents/fixer.yaml", fy.replace("adapter: repair_decisions_v1\n", "", 1))
    ag = (C / "agent.yaml").read_text(encoding="utf-8")
    if "model:" not in ag:  # gpu_ab_run reads the served model from agent.yaml; a comment is ignored by the compiler
        w(C / "agent.yaml", "# model: %s  (served model; for the driver's check)\n" % MODEL + ag)
    ev = (C / "eval_config.yaml").read_text(encoding="utf-8")
    assert ev.count("max_time_minutes: 30") == 1
    w(C / "eval_config.yaml", ev.replace("max_time_minutes: 30", "max_time_minutes: 15"))
    return C


def skillify(md, sk):
    """Rewrite the v1.1 fixer prompt so it never names the harness file/shell tools (smoke 3: E4B called the named but
    undeclared run_command/read_file/edit_file 292 times). Every reference becomes a run_skill_script call on skill sk."""
    ex_old = md[md.index("   Using `edit_file`: emit ALL THREE"):md.index("   CLOSING DELIMITER")]
    ex_new = ("   To edit, call `run_skill_script` with skill_name \"%s\", file_path \"scripts/edit.py\" and an args object "
              "with three keys, in exactly this shape:\n"
              "   `{\"skill_name\": \"%s\", \"file_path\": \"scripts/edit.py\", \"args\": {\"path\": \"rich/highlighter.py\", "
              "\"old_string\": \"    return re.compile(URL_RE)\", \"new_string\": \"    return re.compile(URL_RE, re.VERBOSE)\"}}`\n"
              "   `old_string` = the exact current text copied byte-for-byte from the read script's output (NO line-number "
              "gutter), kept SHORT and UNIQUE; `new_string` = the replacement. The matcher is forgiving: exact, then "
              "whitespace-flexible (re-indenting for you). Match existing conventions/strings/types EXACTLY, including the "
              "sibling's message style.\n" % (sk, sk))
    md = md.replace(ex_old, ex_new)
    cd_old = md[md.index("   CLOSING DELIMITER"):md.index("   Fallback only:")]
    md = md.replace(cd_old, "   If the edit script reports that old_string was not found, re-read that span with the read or "
                            "sh script and copy it exactly. Never re-send the same call.\n")
    names = {"`run_command`": "the `sh` script (scripts/sh.py, args {\"cmd\": ...})",
             "`read_file`": "the `read` script (scripts/read.py)",
             "`edit_file`": "the `edit` script (scripts/edit.py)",
             "`write_file`": "the `write` script (scripts/write.py)",
             "run_command": "sh script", "read_file": "read script", "edit_file": "edit script", "write_file": "write script"}
    for k, v in names.items():
        md = md.replace(k, v)
    for k in ("run_command", "read_file", "edit_file", "write_file", "<|\"|>"):
        assert k not in md, (k, sk)
    return md


def build_k(N):
    K = OUT / ("K%d_parallel" % N)
    K.mkdir()
    w(K / "eval_config.yaml", "evaluation:\n  max_time_minutes: 15\n  max_tool_calls: %d\n  max_turns: %d\n"
                              "  timeout_seconds: 300\n" % (80 * N, 200 * N))
    w(K / "agent.yaml",
      "# model: %s  (every LLM sub-agent; this line also satisfies gpu_ab_run's model check)\n"
      "name: agent_e4b_best_of_%d\nagent_class: SequentialAgent\n"
      "description: setup %d private repo copies, %d fixer+gate branches in parallel, then a selector submits one\n"
      "sub_agents:\n  - config_path: sub_agents/setup_loop.yaml\n  - config_path: sub_agents/branches.yaml\n"
      "  - config_path: sub_agents/selector.yaml\n" % (MODEL, N, N, N))
    w(K / "sub_agents/configs/sampling.yaml", (SRC / "sub_agents/configs/sampling.yaml").read_text(encoding="utf-8"))
    w(K / "sub_agents/branches.yaml",
      "name: branches\nagent_class: ParallelAgent\ndescription: %d independent fixer+gate branches, one repo copy each\n"
      "sub_agents:\n%s" % (N, "".join("  - config_path: branch_%d.yaml\n" % i for i in range(1, N + 1))))
    fixer_md = (SRC / "sub_agents/prompts/fixer.md").read_text(encoding="utf-8")
    setup_src = (BOK / "setup.py").read_text(encoding="utf-8").replace("\nN = 3\n", "\nN = %d\n" % N).replace(
        "\nHIDE = True ", "\nHIDE = False ")
    EX = "rich/highlighter.py"
    SED = "use `run_command` with `sed -n 'A,Bp' <file>`"
    assert fixer_md.count(EX) == 1 and fixer_md.count(SED) == 1
    for i in range(1, N + 1):
        c = "_c%d" % i
        w(K / ("sub_agents/branch_%d.yaml" % i),
          "name: branch_%d\nagent_class: SequentialAgent\ndescription: fixer %d edits %s, then gate %d judges it\n"
          "sub_agents:\n  - config_path: fixer_c%d.yaml\n  - config_path: gate_c%d.yaml\n" % (i, i, c, i, i, i))
        w(K / ("sub_agents/fixer_c%d.yaml" % i),
          "name: fixer_c%d\nmodel: %s\ninclude_contents: none\n"
          "instruction: !include prompts/fixer_c%d.md\ntools:\n  - get_status\nskills:\n  - skills/bok-c%d\n"
          "generate_content_config: !include configs/sampling.yaml\n" % (i, MODEL, i, i))
        sk = "bok-c%d" % i
        w(K / ("skills/%s/SKILL.md" % sk),
          "---\nname: %s\ndescription: Fixer %d's tools. scripts/sh.py runs a shell command (args cmd); scripts/read.py "
          "reads a file (args path, start_line, end_line); scripts/edit.py replaces text (args path, old_string, "
          "new_string); scripts/write.py writes a file (args path, content). All take ordinary repository paths.\n---\n"
          "Call these scripts with run_skill_script and an args object. Do not call load_skill.\n" % (sk, i))
        for mode in ("sh", "read", "edit", "write"):
            w(K / ("skills/%s/scripts/%s.py" % (sk, mode)),
              "import os\nimport runpy\nos.environ['BOK_BRANCH'] = '%d'\nos.environ['BOK_MODE'] = '%s'\n"
              "runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tools.py'), run_name='__main__')\n"
              % (i, mode))
        w(K / ("skills/%s/scripts/tools.py" % sk), (BOK / "tools.py").read_text(encoding="utf-8"))
        w(K / ("skills/%s/scripts/setup.py" % sk), setup_src)
        block = (
            "## YOUR TOOLS IN THIS TASK (read this before anything else)\n"
            "{n} fixers work on this task at the same time; each works in its own private copy of the repository, set "
            "up for you. The tools named `run_command`, `read_file`, `edit_file` and `write_file` in the instructions "
            "below are scripts of the skill `{s}`. Call them ONLY through `run_skill_script` with skill_name \"{s}\" "
            "and an `args` object:\n"
            "- run_command: file_path \"scripts/sh.py\", args {{\"cmd\": \"<shell command>\"}}\n"
            "- read_file: file_path \"scripts/read.py\", args {{\"path\": \"<file>\", \"start_line\": \"<A>\", "
            "\"end_line\": \"<B>\"}} (lines optional)\n"
            "- edit_file: file_path \"scripts/edit.py\", args {{\"path\": \"<file>\", \"old_string\": \"<exact current "
            "text>\", \"new_string\": \"<replacement>\"}}\n"
            "- write_file: file_path \"scripts/write.py\", args {{\"path\": \"<file>\", \"content\": \"<text>\"}}\n"
            "Use ordinary repository paths (for example fastapi/routing.py). Commands already run at the repository "
            "root of your copy. `get_status` is a normal tool. Do not call `load_skill`. Everything else below applies "
            "unchanged.\n\n").format(s="bok-c%d" % i, n=N)
        md = skillify(fixer_md, "bok-c%d" % i)
        head, sep, tail = md.partition("\n---\n")
        assert sep, "fixer.md layout changed"
        w(K / ("sub_agents/prompts/fixer_c%d.md" % i), head + sep + block + tail)
        w(K / ("sub_agents/gate_c%d.yaml" % i),
          "name: gate_c%d\nmodel: %s\ninclude_contents: none\n"
          "instruction: !include prompts/gate_c%d.md\ntools:\n  - get_status\nskills:\n  - skills/bok\n"
          "generate_content_config: !include configs/sampling.yaml\n" % (i, MODEL, i))
        w(K / ("sub_agents/prompts/gate_c%d.md" % i),
          "You are GATE %d. Fixer %d has just edited its private copy `_c%d/` of the repository. Do exactly this:\n"
          "1. Call `run_skill_script` with skill_name \"bok\" and file_path \"scripts/gate_c%d.py\". Do NOT call "
          "`load_skill` first. Make this ONE tool call only.\n"
          "2. Then reply with exactly one line, `DONE %d`, and make NO more tool calls.\n"
          "You never edit code and you never submit. Keep thinking to one sentence.\n" % (i, i, i, i, i))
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
      "---\nname: bok\ndescription: Best-of-%d helpers. scripts/setup.py makes the private copies _c1.._c%d; "
      "scripts/gate_c<N>.py judges copy N; scripts/choose.py puts the chosen candidate in the repository for submit_patch.\n"
      "---\nRun the one script your instructions name, with no arguments, via run_skill_script. Do not call load_skill.\n"
      % (N, N))
    for name in ("bok_gate.py", "setup.py", "choose.py"):
        src = (BOK / name).read_text(encoding="utf-8")
        if name in ("setup.py", "choose.py"):
            assert src.count("\nN = 3\n") == 1, name
            src = src.replace("\nN = 3\n", "\nN = %d\n" % N).replace("\nHIDE = True ", "\nHIDE = False ")
        w(K / "skills/bok/scripts" / name, src)
        if name == "setup.py":
            w(K / "skills/bok-setup/scripts/setup.py", src)
    return K


if __name__ == "__main__":
    if OUT.exists():
        shutil.rmtree(OUT)
    for d in [build_control()] + [build_k(n) for n in KS]:
        print(d.name, fp(d), sum(1 for p in d.rglob("*") if p.is_file()), "files")
