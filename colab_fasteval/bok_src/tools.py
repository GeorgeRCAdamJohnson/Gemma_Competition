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
STATE = os.path.join(os.environ.get("HOME") or "/tmp", ".bok")


def norm_diff(path):
    keep = []
    try:
        text = open(path, errors="replace").read()
    except OSError:
        return ""
    for ln in text.splitlines():
        if ln.startswith("+++ ") or ln.startswith("--- "):
            keep.append(ln[:4] + ln[4:].strip())
        elif ln[:1] in "+-":
            s = re.sub(r"\s+", "", ln[1:])
            if s:
                keep.append(ln[0] + s)
    return "\n".join(keep)


def quorum_stop():
    """Two gate-ACCEPTED candidates from other branches with the same diff decide the task (the selector picks the
    largest agreeing accepted group): later edits from this branch cannot change the outcome, so stop it."""
    import glob
    groups = {}
    for p in glob.glob(os.path.join(STATE, "cand_*.json")):
        try:
            c = json.load(open(p))
        except Exception:
            continue
        if c.get("verdict") == "ACCEPTED" and c.get("size") and str(c.get("branch")) != BRANCH:
            groups.setdefault(norm_diff(c["diff"]), []).append(c["branch"])
    best = max(groups.values(), key=len) if groups else []
    if len(best) >= 2:
        return ("STOP: fixers %s already produced the same accepted fix; this task is decided. Make NO more tool calls "
                "and reply with one line: DONE: decided by other fixers." % ", ".join(str(b) for b in sorted(best)))
    return None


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


FUZZY_MIN = 0.92   # a near-exact anchor (one typo, dropped punctuation) is applied; anything looser is an error


def _fuzzy_find(s_lines, old):
    """Best window of len(old lines) by difflib ratio on whitespace-normalized text. Returns (start, length, score);
    a tie between two windows within 0.01 counts as ambiguous (score 0)."""
    o = [l.strip() for l in old.strip("\n").split("\n")]
    k = len(o)
    target = "\n".join(o)
    best = (0, k, 0.0)
    second = 0.0
    if not o or k > len(s_lines):
        return best
    for i in range(len(s_lines) - k + 1):
        cand = "\n".join(l.strip() for l in s_lines[i:i + k])
        sm = difflib.SequenceMatcher(None, cand, target, autojunk=False)
        if sm.real_quick_ratio() < FUZZY_MIN or sm.quick_ratio() < FUZZY_MIN:
            continue
        r = sm.ratio()
        if r > best[2]:
            second, best = best[2], (i, k, r)
        elif r > second:
            second = r
    if best[2] - second < 0.01 and second >= FUZZY_MIN:
        return (best[0], k, 0.0)
    if best[2] == 0.0:  # no candidate passed the quick filters: report the line with the most shared words as context
        words = set(re.findall(r"\w+", target))
        i = max(range(len(s_lines)), key=lambda j: len(words & set(re.findall(r"\w+", s_lines[j])))) if s_lines else 0
        return (i, k, difflib.SequenceMatcher(None, s_lines[i].strip() if s_lines else "", o[0]).ratio())
    return best


ESC = re.compile(r'\\(n|t|"|\'|\\)')


def unescape(s):
    """Strings nested in run_skill_script's args often arrive JSON-escaped twice (smokes 5-6): a newline as the two
    characters backslash-n, a quote as backslash-quote. Decode exactly those sequences."""
    return ESC.sub(lambda m: {"n": "\n", "t": "\t", '"': '"', "'": "'", "\\": "\\"}[m.group(1)], s)


def parses(path, text):
    if not path.endswith(".py"):
        return True, ""
    import ast
    try:
        ast.parse(text)
        return True, ""
    except SyntaxError as e:
        return False, "line %s: %s" % (e.lineno, e.msg)


CHECK_LIMIT = 3  # in-branch checks per branch; afterwards the fixer is told to finish
# FRESH (H3L arms; builder sets True): each branch is a LoopAgent [fixer, gate]. A REJECTED check undoes the edit and
# ends the fixer's turn, so the retry starts with a fresh context (as in the control) instead of growing one context
# until it overflows (A/B crashes: one branch's ContextWindowExceededError cancels the ParallelAgent and the selector
# never runs). An ACCEPTED check also puts the branch's diff in the repository root (first accepted branch owns it),
# so a later crash still leaves a scored fallback patch.
FRESH = False
# PROV_CHECK (H3P arms): only part (2) of FRESH - an ACCEPTED in-branch check puts the diff in the root at once; retries
# stay inside the fixer's turn as in H3 (H3L's loop made tasks ~2x slower: fastapi_15589 735/769 s vs H3 332/358 s).
PROV_CHECK = False


def finished_path():
    return os.path.join(STATE, "finished_%s" % BRANCH)


def check_copy():
    """Run the gate's judgement on this branch's copy right after an edit, so the fixer gets the verdict in its own turn
    (the control gets it through the verifier + a fresh retry). Never fails the edit."""
    try:
        cnt_path = os.path.join(STATE, "checks_%s" % BRANCH)
        os.makedirs(STATE, exist_ok=True)
        n = int(open(cnt_path).read()) + 1 if os.path.exists(cnt_path) else 1
        open(cnt_path, "w").write(str(n))
        g = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bok_gate.py")
        if not os.path.exists(g):
            return "not available"
        import contextlib
        import io
        import runpy
        os.environ["BOK_BRANCH"] = BRANCH
        with contextlib.redirect_stdout(io.StringIO()):
            mod = runpy.run_path(g, run_name="bok_gate_lib")
        judge = mod["judge"]
        judge.__globals__["T_PYTEST"] = 60  # run_path returns a copy of the globals; patch the functions' own dict
        msg, kind = judge()
        try:  # cache the verdict for this exact copy state, so the gate agent does not rerun the same tests
            json.dump({"hash": judge.__globals__["copy_hash"](), "msg": msg, "kind": kind},
                      open(os.path.join(STATE, "check_%s.json" % BRANCH), "w"))
        except Exception:
            pass
        head = msg.split("\n", 1)[0][:600]
        if (FRESH or PROV_CHECK) and (msg.startswith("ACCEPTED") or "only non-source/test files changed" in msg):
            try:
                _, changed = mod["changed_files"](COPY)
                acc = os.path.join(STATE, "acc_%s.diff" % BRANCH)
                if mod["save_diff"](COPY, [f for f in changed if not mod["is_test"](f)], acc):
                    mod["provisional_update"](acc)
            except Exception:
                pass
        if msg.startswith("ACCEPTED"):
            # do NOT invite DONE: smoke 7 branches stopped after the first of two needed edits (fastapi_14463)
            return (head + " This only means nothing obvious broke. If the problem needs more changes (another place, "
                    "an import, every field or variant it names), make them now; reply DONE only when the whole fix is in.")
        if "only non-source/test files changed" in msg:
            # documentation / config fixes (A/B r1+r5 fastapi_14492: the control edits .md files and solves; undoing
            # them left H3 with an empty patch). Keep the edit; the selector still prefers accepted source fixes.
            return ("NOTE: this edit touches only non-Python files (%s), so there are no tests to run; it is kept. If the "
                    "issue is about documentation or configuration that is expected; make any other changes it needs, "
                    "then reply DONE." % head.split("(", 1)[-1].rstrip(").")[:200])
        if FRESH:
            subprocess.run("git checkout -- .", shell=True, cwd=COPY, capture_output=True, timeout=60)
            try:
                open(os.path.join(STATE, "last_reject_%s.txt" % BRANCH), "w").write(head)
            except OSError:
                pass
            return (head + " Your edit has been UNDONE (the files in your copy are back to the ORIGINAL text). Reply "
                    "`DONE: rejected` NOW and make NO more tool calls: a fresh attempt starts next, with a clean context "
                    "and this failure.")
        if n >= CHECK_LIMIT:
            return head + " (check %d of %d: no more retries; your edit stays as it is; reply DONE now)" % (n, CHECK_LIMIT)
        # same as the control's gate: undo the rejected attempt so the next edit starts from the original text
        # (smoke 7: corrective edits written against the original text failed with 'old_string not found')
        subprocess.run("git checkout -- .", shell=True, cwd=COPY, capture_output=True, timeout=60)
        return (head + " (check %d of %d) Your edit has been UNDONE: the files in your copy are back to their ORIGINAL "
                "text. Make a DIFFERENT fix (re-read the code first), then the script checks again." % (n, CHECK_LIMIT))
    except Exception as e:  # noqa: BLE001
        return "check skipped (%s)" % type(e).__name__


def edit(a):
    stop = quorum_stop()
    if stop:
        done(status="ok", message=stop)
    if FRESH and os.path.exists(finished_path()):
        done(status="ok", message="FINISHED: your branch already has an accepted fix. Make NO more tool calls and "
                                  "reply with one line: DONE.")
    rel, full = resolve(a.get("path"))
    old, new = a.get("old_string"), a.get("new_string")
    if old is None or new is None:
        done(status="error", error_type="ArgumentError", error_message="edit needs path, old_string and new_string")
    if not os.path.isfile(full):
        done(status="error", error_type="FileEditError", error_message="file not found: %s" % rel)
    src = open(full, encoding="utf-8", errors="replace").read()
    was_ok, _ = parses(full, src)
    variants = [(old, new)]
    if ESC.search(old) or ESC.search(new):
        variants.append((unescape(old), unescape(new)))   # double-escaped strings
        variants.append((old, unescape(new)))
    last_err = None
    for o, nw in variants:
        out, strategy, err = _apply(src, o, nw, rel)
        if err:
            last_err = last_err or err
            continue
        ok, why = parses(full, out)
        if ok or not was_ok:
            if (o, nw) != (old, new):
                strategy += " +unescaped"
            open(full, "w", encoding="utf-8").write(out)
            diff = "".join(difflib.unified_diff(src.splitlines(True), out.splitlines(True), "a/" + rel, "b/" + rel, n=2))
            done(status="ok", filepath=rel, occurrences=1, strategy=strategy, diff=diff[:2500], check=check_copy())
        last_err = ("The edit was NOT applied: it would make %s fail to parse (%s). Check quotes, brackets and "
                    "indentation in new_string and send the edit again." % (rel, why))
    done(status="error", error_type="FileEditError", error_message=last_err)


def _apply(src, old, new, rel):
    """Returns (new_text, strategy, error_message)."""
    n = src.count(old) if old else 0
    if n == 1:
        return src.replace(old, new, 1), "exact", None
    if n > 1:
        return None, None, "Target string occurs %d times in %s. Please provide more surrounding context." % (n, rel)
    hits, s_lines, k = _flex_find(src, old)
    strategy = "whitespace_flexible"
    if len(hits) > 1:
        return None, None, ("Target string occurs %d times in %s (lines %s). Please provide more surrounding context."
                            % (len(hits), rel, ", ".join(str(h + 1) for h in hits[:6])))
    if not hits:
        i, k, score = _fuzzy_find(s_lines, old)
        o_lines = [l.strip() for l in old.strip("\n").split("\n")]
        per_line = min((difflib.SequenceMatcher(None, s_lines[i + j].strip(), o_lines[j]).ratio()
                        for j in range(min(k, len(o_lines)))), default=0.0) if score else 0.0
        if score < FUZZY_MIN or per_line < 0.85:
            lo = max(0, i - 2)
            near = "\n".join("%d: %s" % (j + 1, s_lines[j]) for j in range(lo, min(len(s_lines), i + k + 2)))
            stale = ""
            try:  # A/B fastapi_14458: the fixer re-read the ORIGINAL file (read_file) after its own edits
                orig = open(os.path.join(ROOT, rel), encoding="utf-8", errors="replace").read()
                if old.strip() and (old in orig or "\n".join(l.strip() for l in old.split("\n")) in
                                    "\n".join(l.strip() for l in orig.split("\n"))):
                    stale = (" This text is in the ORIGINAL file, but your earlier edit changed it in your copy: "
                             "read_file shows the original, so use scripts/read.py (same skill) to see your copy.")
            except OSError:
                pass
            return None, None, ("old_string not found in %s.%s Closest text in your copy (similarity %.2f), copy it "
                                "exactly:\n%s" % (rel, stale, score, near[:1800]))
        hits, strategy = [i], "fuzzy %.2f" % score
    i = hits[0]
    ind = re.match(r"\s*", s_lines[i]).group(0)
    o_ind = re.match(r"\s*", old.strip("\n").split("\n")[0]).group(0)
    new_lines = [(ind + l[len(o_ind):] if l.startswith(o_ind) else l) for l in new.strip("\n").split("\n")]
    return "\n".join(s_lines[:i] + new_lines + s_lines[i + k:]), strategy, None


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
