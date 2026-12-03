"""bok branch tools: run_command / read_file / edit_file / write_file for ONE branch, executed inside its private copy
_c<N> of the repository. The fixer passes PLAIN repository paths (fastapi/routing.py); this script maps them into the
copy, so path compliance does not depend on the model (smoke 2026-11-28: E4B never adds a copy prefix).

Called through per-branch wrappers (sh.py, read.py, edit.py, write.py) that set BOK_BRANCH and BOK_MODE.
Arguments arrive as long options from run_skill_script's `args` dict:
  sh:    --cmd "<shell command>"                      (runs with cwd = the copy)
  read:  --path <file> [--start_line A] [--end_line B]
  edit:  --path <file> --old_string <text> --new_string <text>
  write: --path <file> --content <text>
Output mirrors the harness tools: a JSON object with status ok / error."""
import difflib
import json
import os
import re
import subprocess
import sys

OUT_CAP = 5000        # run_command output cap (harness: 5,000 characters)
READ_LINES = 150      # read_file default window (harness: 150 lines / 10,000 characters)
READ_CHARS = 10000
CMD_TIMEOUT = 240


def find_root():
    cands = [p for p in os.environ.get("PYTHONPATH", "").split(os.pathsep) if p] + ["/workspace"]
    home = os.environ.get("HOME", "")
    if home:
        cands.append(os.path.join(os.path.dirname(home.rstrip("/")), "workspace"))
    d = os.path.abspath(os.getcwd())
    while d and d != "/":
        cands.append(os.path.join(d, "workspace"))
        d = os.path.dirname(d)
    for c in cands:
        try:
            r = subprocess.run("git rev-parse --show-toplevel", shell=True, cwd=c, capture_output=True, text=True,
                               timeout=10)
            top = r.stdout.strip()
            if r.returncode == 0 and top:
                return os.path.dirname(top) if re.search(r"[\\/]_c\d+$", top) else top
        except Exception:
            pass
    return cands[0]


def parse(argv):
    out, key = {}, None
    for a in argv:
        if a.startswith("--") and a[2:] in ("cmd", "command", "path", "filepath", "file_path", "start_line", "end_line",
                                            "old_string", "new_string", "content", "old", "new"):
            key = a[2:]
            out[key] = ""
        elif key is not None:
            out[key] = a if out[key] == "" else out[key] + " " + a
    alias = {"command": "cmd", "filepath": "path", "file_path": "path", "old": "old_string", "new": "new_string"}
    return {alias.get(k, k): v for k, v in out.items()}


def done(**kw):
    print(json.dumps(kw, ensure_ascii=False))
    sys.exit(0)


ROOT = find_root()
BRANCH = os.environ.get("BOK_BRANCH", "1")
COPY = os.path.join(ROOT, "_c" + BRANCH)


def ensure_copy():
    if not os.path.isdir(COPY):  # setup did not run: make the copies now (without hiding the root)
        import contextlib
        import io
        import runpy
        os.environ["BOK_NO_HIDE"] = "1"
        with contextlib.redirect_stdout(io.StringIO()):
            runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "setup.py"), run_name="__main__")
    if not os.path.isdir(COPY):
        done(status="error", error_type="SetupError", error_message="private copy %s could not be created" % COPY)


def resolve(path):
    p = (path or "").strip().strip("'\"")
    for pre in ("/workspace/", "./", "_c%s/" % BRANCH, "./_c%s/" % BRANCH):
        if p.startswith(pre):
            p = p[len(pre):]
    p = re.sub(r"^_c\d+/", "", p)  # a path into another copy is mapped into this branch's copy
    if os.path.isabs(p):
        rel = os.path.relpath(p, ROOT)
        p = re.sub(r"^_c\d+/", "", rel) if not rel.startswith("..") else p
    full = os.path.normpath(os.path.join(COPY, p))
    if not full.startswith(os.path.normpath(COPY)):
        done(status="error", error_type="PathError", error_message="path outside the repository: %s" % path)
    return p, full


def sh(a):
    cmd = a.get("cmd", "")
    if not cmd.strip():
        done(status="error", error_type="ArgumentError", error_message="missing --cmd")
    cmd = re.sub(r"^\s*cd\s+(\.?/?_c\d+|/workspace)\s*&&\s*", "", cmd)  # already in the copy
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in (os.path.join(COPY, "src"), COPY) if os.path.isdir(p)),
               PYTHONDONTWRITEBYTECODE="1")
    try:
        r = subprocess.run(["bash", "-c", cmd], cwd=COPY, capture_output=True, text=True, timeout=CMD_TIMEOUT, env=env)
        so, se, rc = r.stdout or "", r.stderr or "", r.returncode
    except subprocess.TimeoutExpired:
        done(status="error", error_type="TimeoutError", error_message="command timed out after %ds" % CMD_TIMEOUT)
    so = so.replace(COPY + "/", "").replace(COPY, ".")
    se = se.replace(COPY + "/", "").replace(COPY, ".")
    if rc == 0:
        done(status="ok", stdout=so[:OUT_CAP], stderr=se[:1500], exit_code=0)
    done(status="error", error_type="CommandError", error_message=se[:1500],
         details={"stdout": so[:OUT_CAP], "stderr": se[:1500], "exit_code": rc})


def read(a):
    rel, full = resolve(a.get("path"))
    if not os.path.isfile(full):
        done(status="error", error_type="FileReadError", error_message="file not found: %s" % rel)
    lines = open(full, encoding="utf-8", errors="replace").read().splitlines()
    try:
        s = int(float(a.get("start_line") or 1))
        e = int(float(a.get("end_line") or 0)) or min(len(lines), s + READ_LINES - 1)
    except ValueError:
        s, e = 1, min(len(lines), READ_LINES)
    s, e = max(1, s), min(len(lines), max(s, e))
    text = "\n".join(lines[s - 1:e])
    trunc = len(text) > READ_CHARS or (not a.get("end_line") and e < len(lines))
    done(status="ok", filepath=rel, content=text[:READ_CHARS], start_line=s, end_line=e, total_lines=len(lines),
         truncated=trunc)


def _flex_find(src, old):
    """Whitespace-flexible match: compare line by line with leading/trailing whitespace stripped."""
    s_lines, o_lines = src.split("\n"), [l.strip() for l in old.strip("\n").split("\n")]
    hits = [i for i in range(len(s_lines) - len(o_lines) + 1)
            if [l.strip() for l in s_lines[i:i + len(o_lines)]] == o_lines]
    return hits, s_lines, len(o_lines)


def edit(a):
    rel, full = resolve(a.get("path"))
    old, new = a.get("old_string"), a.get("new_string")
    if old is None or new is None:
        done(status="error", error_type="ArgumentError", error_message="edit needs path, old_string and new_string")
    if not os.path.isfile(full):
        done(status="error", error_type="FileEditError", error_message="file not found: %s" % rel)
    src = open(full, encoding="utf-8", errors="replace").read()
    n = src.count(old) if old else 0
    if n == 1:
        out, strategy = src.replace(old, new, 1), "exact"
    elif n > 1:
        done(status="error", error_type="FileEditError",
             error_message="Target string occurs %d times in %s. Please provide more surrounding context." % (n, rel))
    else:
        hits, s_lines, k = _flex_find(src, old)
        if len(hits) != 1:
            done(status="error", error_type="FileEditError",
                 error_message=("old_string not found in %s" % rel) if not hits else
                 "Target string occurs %d times in %s. Please provide more surrounding context." % (len(hits), rel))
        i = hits[0]
        ind = re.match(r"\s*", s_lines[i]).group(0)
        o_ind = re.match(r"\s*", old.strip("\n").split("\n")[0]).group(0)
        new_lines = [(ind + l[len(o_ind):] if l.startswith(o_ind) else l) for l in new.strip("\n").split("\n")]
        out, strategy = "\n".join(s_lines[:i] + new_lines + s_lines[i + k:]), "whitespace_flexible"
    open(full, "w", encoding="utf-8").write(out)
    diff = "".join(difflib.unified_diff(src.splitlines(True), out.splitlines(True), "a/" + rel, "b/" + rel, n=2))
    done(status="ok", filepath=rel, occurrences=1, strategy=strategy, diff=diff[:3000])


def write(a):
    rel, full = resolve(a.get("path"))
    os.makedirs(os.path.dirname(full) or COPY, exist_ok=True)
    open(full, "w", encoding="utf-8").write(a.get("content", ""))
    done(status="ok", filepath=rel, bytes=len(a.get("content", "")))


if __name__ == "__main__":
    try:
        ensure_copy()
        {"sh": sh, "read": read, "edit": edit, "write": write}[os.environ.get("BOK_MODE", "sh")](parse(sys.argv[1:]))
    except SystemExit:
        raise
    except Exception as e:  # never crash the agent loop
        done(status="error", error_type=type(e).__name__, error_message=str(e)[:500])
