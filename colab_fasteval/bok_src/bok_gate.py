"""bok gate: the v1.1 submit-gate (check.py 5530ecde820f logic) run on ONE branch copy `_c<N>/` of the repo.

Best-of-3 pack: three fixers edit private git worktrees _c1, _c2, _c3 in parallel; each branch's gate calls this script
through a wrapper (gate_c<N>.py sets BOK_BRANCH). Differences from check.py:
- W = <repo root>/_c<N>; tests run with the copy first on PYTHONPATH (and <copy>/src for src layouts).
- One attempt per branch: the verdict and the branch diff are recorded as a candidate in $HOME/.bok/; nothing is undone.
- Rescue: if the copy has no change but the REPO ROOT has a change that is not the provisional one (a fixer edited the
  root paths instead of its copy), that change is moved into this copy first and judged as this branch's attempt.
- Provisional: the first ACCEPTED diff is also applied to the repo root (if the root is still clean), so a task that
  times out before the selector runs still leaves an accepted patch for the harness's working-tree fallback.
Prints one verdict line and `Reply DONE`."""
import json
import os
import re
import subprocess
import sys
import time

HARNESS_FILES = {"conftest.py", "pytest.ini", "_swegemma_stubs.py", "sitecustomize.py", "usercustomize.py"}
T_PYTEST = 90
FRESH = False  # H3L arms (builder sets True): branch = LoopAgent [fixer, gate]; see tools.py FRESH
PROV_CHECK = False  # H3P arms: provisional root kept by provisional_update (check time and gate time); see tools.py


def find_root():
    cands = [p for p in os.environ.get("PYTHONPATH", "").split(os.pathsep) if p]
    cands += ["/workspace"]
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
                # inside a copy, show-toplevel returns the copy; step out to the main worktree
                if re.search(r"[\\/]_c\d+$", top):
                    top = os.path.dirname(top)
                return top
        except Exception:
            pass
    return cands[0]


ROOT = find_root()
BRANCH = os.environ.get("BOK_BRANCH", "1")
W = os.path.join(ROOT, "_c" + BRANCH)
STATE = os.path.join(os.environ.get("HOME") or "/tmp", ".bok")
os.makedirs(STATE, exist_ok=True)
_pp = [p for p in (os.path.join(W, "src"), W) if os.path.isdir(p)]
_ENV = dict(os.environ, PYTHONDONTWRITEBYTECODE="1",
            PYTHONPATH=os.pathsep.join(_pp + [p for p in os.environ.get("PYTHONPATH", "").split(os.pathsep)
                                              if p and os.path.abspath(p) != os.path.abspath(ROOT)]))


def sh(cmd, timeout=60, cwd=None):
    if "pytest" in cmd:
        subprocess.run("find . -path ./.git -prune -o -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null",
                       shell=True, cwd=cwd or W, capture_output=True, timeout=60)
    try:
        r = subprocess.run(cmd, shell=True, cwd=cwd or W, capture_output=True, text=True, timeout=timeout, env=_ENV)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except subprocess.TimeoutExpired:
        return 124, "TIMEOUT"


class Lock:
    def __init__(self, name):
        self.path = os.path.join(STATE, name + ".lock")

    def __enter__(self):
        for _ in range(600):
            try:
                self.fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                return self
            except FileExistsError:
                try:
                    if time.time() - os.path.getmtime(self.path) > 120:
                        os.unlink(self.path)
                        continue
                except OSError:
                    pass
                time.sleep(0.2)
        return self

    def __exit__(self, *a):
        try:
            os.close(self.fd)
            os.unlink(self.path)
        except Exception:
            pass


def base_ref(cwd):
    rc, _ = sh("git rev-parse -q --verify _swegemma_baseline >/dev/null 2>&1", cwd=cwd)
    return "_swegemma_baseline" if rc == 0 else "HEAD"


def is_test(p):
    b = os.path.basename(p)
    return (b.startswith("test_") or b.endswith("_test.py") or b == "conftest.py"
            or "/tests/" in "/" + p or "/test/" in "/" + p)


def changed_files(cwd):
    sh("git add -N . >/dev/null 2>&1", cwd=cwd)
    rc, names = sh("git diff --name-only %s" % base_ref(cwd), cwd=cwd)
    return rc, [n.strip() for n in names.splitlines() if n.strip() and n.strip() not in HARNESS_FILES
                and not os.path.basename(n).startswith(".adk_exec_") and not re.match(r"_c\d+/", n.strip())]


def save_diff(cwd, files, path):
    if files:
        sh("git diff --binary %s -- %s > %s" % (base_ref(cwd), " ".join("'%s'" % f for f in files), path), cwd=cwd)
    else:
        open(path, "w").close()
    return os.path.getsize(path)


def provisional():
    p = os.path.join(STATE, "provisional.json")
    return json.load(open(p)) if os.path.exists(p) else None


def provisional_update(dpath):
    """FRESH arms: the root holds the latest accepted diff of the FIRST branch that was accepted, so an overflow crash in
    any branch (which ends the whole agent before the selector runs) still leaves a fallback patch for the harness.
    The diff is copied to prov_<branch>.diff so a later update can reverse exactly what was applied. Never raises."""
    try:
        if setup_state().get("hidden") or not os.path.getsize(dpath):
            return False
        with Lock("root"):
            pv = provisional()
            if pv is not None and str(pv.get("branch")) != BRANCH:
                return False
            _, rf = changed_files(ROOT)
            if rf:
                if pv is None:  # root edits that are not ours: leave them
                    return False
                if open(pv["diff"], "rb").read() == open(dpath, "rb").read():
                    return True
                rc, _ = sh("git apply -R '%s'" % pv["diff"], cwd=ROOT)
                if rc != 0:
                    return False
            keep = os.path.join(STATE, "prov_%s.diff" % BRANCH)
            data = open(dpath, "rb").read()
            rc, _ = sh("git apply '%s'" % dpath, cwd=ROOT)
            if rc != 0:
                if rf and pv is not None:
                    sh("git apply '%s'" % pv["diff"], cwd=ROOT)
                return False
            open(keep, "wb").write(data)
            json.dump({"branch": int(BRANCH), "diff": keep}, open(os.path.join(STATE, "provisional.json"), "w"))
            return True
    except Exception:
        return False


def quorum():
    """Branches (other than this one) whose ACCEPTED candidates share one normalized diff, if there are >= 2."""
    import glob
    groups = {}
    for p in glob.glob(os.path.join(STATE, "cand_*.json")):
        try:
            c = json.load(open(p))
        except Exception:
            continue
        if c.get("verdict") == "ACCEPTED" and c.get("size") and str(c.get("branch")) != BRANCH:
            keep = []
            for ln in open(c["diff"], errors="replace").read().splitlines():
                if ln.startswith("+++ ") or ln.startswith("--- "):
                    keep.append(ln[:4] + ln[4:].strip())
                elif ln[:1] in "+-":
                    s = re.sub(r"\s+", "", ln[1:])
                    if s:
                        keep.append(ln[0] + s)
            groups.setdefault("\n".join(keep), []).append(c["branch"])
    best = max(groups.values(), key=len) if groups else []
    return sorted(best) if len(best) >= 2 else None


def copy_hash():
    """Hash of this branch's current source diff (what judge() would look at)."""
    import hashlib
    if not os.path.isdir(W):
        return ""
    _, changed = changed_files(W)
    if not changed:
        return "empty"
    rc, d = sh("git diff --binary %s -- %s" % (base_ref(W), " ".join("'%s'" % f for f in changed)))
    return hashlib.sha1(d.encode("utf-8", "replace")).hexdigest()


def setup_state():
    p = os.path.join(STATE, "setup.json")
    return json.load(open(p)) if os.path.exists(p) else {}


def rescue_hidden_root():
    """Root hidden by setup: any tracked path that exists again in the root, or a new untracked file outside the copies
    and outside the setup-time untracked list, was written by a fixer that dropped its _c<N>/ prefix. Move those files
    into this copy (only if this copy has no edits of its own)."""
    _, mine = changed_files(W)
    if mine:
        return None
    st = setup_state()
    keep = set(st.get("untracked", []))
    with Lock("root"):
        rc, tracked = sh("git ls-files", cwd=ROOT)
        rc2, others = sh("git ls-files --others --exclude-standard", cwd=ROOT)
        # only files that exist in the repo count: new root files are scratch/repro files, not attempts
        cand = [p for p in tracked.splitlines() if p and os.path.isfile(os.path.join(ROOT, p))]
        cand = [p for p in cand if not re.match(r"_c\d+/", p) and os.path.basename(p) not in HARNESS_FILES
                and not os.path.basename(p).startswith(".adk_exec_")]
        if not cand:
            return None
        import shutil
        for p in cand:
            dst = os.path.join(W, p)
            os.makedirs(os.path.dirname(dst) or W, exist_ok=True)
            shutil.copy2(os.path.join(ROOT, p), dst)
            os.unlink(os.path.join(ROOT, p))
        return cand


def rescue_root():
    """If this copy is untouched but the root carries a non-provisional change, move it into this copy."""
    if setup_state().get("hidden"):
        return rescue_hidden_root()
    if (FRESH or PROV_CHECK) and provisional() is not None:  # the root carries an accepted fix on purpose
        return None
    _, mine = changed_files(W)
    if mine:
        return None
    with Lock("root"):
        _, rf = changed_files(ROOT)
        if not rf:
            return None
        prov = provisional()
        rd = os.path.join(STATE, "root_%s.diff" % BRANCH)
        if not save_diff(ROOT, rf, rd):
            return None
        if prov and open(rd, "rb").read() == open(prov["diff"], "rb").read():
            return None
        rc, out = sh("git apply %s" % rd, cwd=W)
        if rc != 0:
            rc, out = sh("git apply --3way %s" % rd, cwd=W)
        if rc == 0:
            sh("git apply -R %s" % rd, cwd=ROOT)
            if prov:
                sh("git apply %s" % prov["diff"], cwd=ROOT)
            return rf
    return None


def pytest_fail_ids(files):
    rc, out = sh("timeout %d python3 -m pytest -q --no-header -p no:cacheprovider -o addopts='' -rfE --maxfail=25 %s"
                 % (T_PYTEST, " ".join(files)), timeout=T_PYTEST + 15)
    ids = set(re.findall(r"^(?:FAILED|ERROR) (\S+)", out, re.M))
    collect_err = ("error" in out.lower() and "collected 0 items" in out) or "ERROR collecting" in out \
        or "ImportError" in out[-2000:]
    return rc, ids, collect_err, out


def comparable(rc, ids, cerr):
    return rc == 0 or (rc == 1 and bool(ids) and not cerr)


def on_original(src, fn):
    import tempfile
    fd, g = tempfile.mkstemp(prefix="_bok_", suffix=".diff")
    os.close(fd)
    if not save_diff(W, src, g):
        os.unlink(g)
        return None
    rc, _ = sh("git apply -R %s" % g)
    if rc != 0:
        os.unlink(g)
        return None
    try:
        out = fn()
    finally:
        rc2, _ = sh("git apply %s" % g)
        if rc2 != 0:
            rc2, _ = sh("git apply --3way %s" % g)
        os.unlink(g)
    return out if rc2 == 0 else None


def judge():
    """Returns (verdict line, kind) with kind in tests / blind / reject."""
    if not os.path.isdir(W):
        return "REJECTED: copy _c%s does not exist (setup did not run)." % BRANCH, "reject"
    rc, changed = changed_files(W)
    if rc != 0:
        return "ACCEPTED: GATE_ERROR git unavailable in _c%s - check skipped." % BRANCH, "blind"
    src = [n for n in changed if n.endswith(".py") and not is_test(n)]
    if not changed:
        return "REJECTED: no change in _c%s - the edit did not land in your copy." % BRANCH, "reject"
    if not src:
        return "REJECTED: only non-source/test files changed (%s)." % ", ".join(changed[:5]), "reject"
    for f in src:
        if os.path.exists(os.path.join(W, f)):
            rc, out = sh("python3 -c \"import ast,sys; ast.parse(open(sys.argv[1]).read(), sys.argv[1])\" '%s'" % f)
            if rc != 0:
                return "REJECTED: syntax error in %s\n%s" % (f, "\n".join(out.strip().splitlines()[-6:])), "reject"
    tdirs = [d for d in ("tests", "test") if os.path.isdir(os.path.join(W, d))]
    if not tdirs:
        return "ACCEPTED: syntax OK; no tests/ directory to check against.", "blind"
    picked = []
    for f in src:
        stem = os.path.splitext(os.path.basename(f))[0]
        key = stem.lstrip("_")
        dotted = os.path.splitext(f)[0].replace("/", ".")
        if dotted.startswith("src."):
            dotted = dotted[4:]
        rc, out = sh("ls %s 2>/dev/null | grep -E 'test_?%s(\\.py|_)' | head -2"
                     % (" ".join(d + "/*" for d in tdirs), re.escape(key)))
        cands = [c for c in out.split() if c.endswith(".py")]
        if not cands:
            rc, out = sh("grep -rlE '(from|import) +%s\\b|from +%s +import +%s\\b' %s --include='test_*.py' 2>/dev/null "
                         "| head -2" % (re.escape(dotted), re.escape(".".join(dotted.split(".")[:-1]) or dotted),
                                        re.escape(stem), " ".join(tdirs)))
            cands = [c for c in out.split() if c.endswith(".py")]
        for c in cands:
            if c not in picked:
                picked.append(c)
    picked = picked[:2]
    if not picked:
        return "ACCEPTED: syntax OK; no existing test file covers %s." % ", ".join(src), "blind"
    rc_p, fail_p, cerr_p, out_p = pytest_fail_ids(picked)
    if rc_p == 0:
        return "ACCEPTED: syntax OK; existing tests pass (%s)." % ", ".join(picked), "tests"
    res = on_original(src, lambda: pytest_fail_ids(picked))
    if res is None:
        return "REJECTED: could not compare with the original code.", "reject"
    rc_b, base_fail, cerr_b, _ = res
    if not comparable(rc_b, base_fail, cerr_b):
        keep = on_original(src, lambda: [f for f in picked if comparable(*pytest_fail_ids([f])[:3])])
        if keep is None:
            return "REJECTED: could not compare with the original code.", "reject"
        if not keep:
            return "ACCEPTED: syntax OK; the existing tests do not run on the original code either.", "blind"
        picked = keep
        rc_p, fail_p, cerr_p, out_p = pytest_fail_ids(picked)
        if rc_p == 0:
            return "ACCEPTED: syntax OK; existing tests pass (%s)." % ", ".join(picked), "tests"
        res = on_original(src, lambda: pytest_fail_ids(picked))
        if res is None:
            return "REJECTED: could not compare with the original code.", "reject"
        rc_b, base_fail, cerr_b, _ = res
        if not comparable(rc_b, base_fail, cerr_b):
            return "ACCEPTED: syntax OK; the existing tests do not complete on the original code.", "blind"
    if not comparable(rc_p, fail_p, cerr_p):
        return ("REJECTED: pytest did not complete normally on the edited code (exit %s).\n%s"
                % (rc_p, "\n".join(out_p.strip().splitlines()[-10:])), "reject")
    new = sorted(fail_p - base_fail)
    if not new:
        return "ACCEPTED: syntax OK; no NEW test failures vs the original code (%s)." % ", ".join(picked), "tests"
    return ("REJECTED: the edit makes %d existing test(s) fail that passed on the original code: %s"
            % (len(new), ", ".join(new[:4])), "reject:%d" % len(new))


def score(msg, kind):
    if msg.startswith("ACCEPTED"):
        return 0
    m = re.search(r"makes (\d+) existing test", msg)
    if m:
        return int(m.group(1))
    if "syntax error" in msg:
        return 900
    if "pytest did not complete" in msg:
        return 500
    return 1000


def record(msg, kind, rescued):
    dpath = os.path.join(STATE, "cand_%s.diff" % BRANCH)
    if os.path.isdir(W):
        _, changed = changed_files(W)
        size = save_diff(W, [n for n in changed if not is_test(n)], dpath)
    else:
        open(dpath, "w").close()
        size = 0
    cand = {"branch": int(BRANCH), "verdict": msg.split(":", 1)[0], "kind": kind.split(":")[0],
            "score": score(msg, kind), "diff": dpath, "size": size, "t": time.time(), "rescued": bool(rescued),
            "head": msg.split("\n", 1)[0][:300]}
    json.dump(cand, open(os.path.join(STATE, "cand_%s.json" % BRANCH), "w"))
    if FRESH or PROV_CHECK:
        if cand["verdict"] == "ACCEPTED" and size:
            provisional_update(dpath)
        return cand
    if cand["verdict"] == "ACCEPTED" and size and not setup_state().get("hidden"):
        with Lock("root"):
            if provisional() is None:
                _, rf = changed_files(ROOT)
                if not rf:
                    rc, _ = sh("git apply %s" % dpath, cwd=ROOT)
                    if rc == 0:
                        json.dump({"branch": int(BRANCH), "diff": dpath},
                                  open(os.path.join(STATE, "provisional.json"), "w"))
    return cand


if __name__ == "__main__":
    try:
        if not os.path.isdir(W):  # setup agent did not run: make the copies now (never hiding the root), then rescue
            import contextlib
            import io
            import runpy
            os.environ["BOK_NO_HIDE"] = "1"
            with contextlib.redirect_stdout(io.StringIO()):
                runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "setup.py"), run_name="__main__")
        fin = os.path.join(STATE, "finished_%s" % BRANCH)
        if FRESH and os.path.exists(fin):
            print("FINISHED: branch %s already has an accepted fix.\nReply exactly: FINISHED" % BRANCH)
            sys.exit(0)
        q = quorum()
        if q:  # two other branches already agree on an accepted fix: the selector will take it; skip the tests
            if FRESH:
                open(fin, "w").close()
                print("SKIPPED: branches %s already agree on an accepted fix.\nReply exactly: FINISHED"
                      % ", ".join(map(str, q)))
                sys.exit(0)
            print("SKIPPED: branches %s already agree on an accepted fix.\nGate %s done. Reply DONE (no tool calls)."
                  % (", ".join(map(str, q)), BRANCH))
            sys.exit(0)
        rescued = rescue_root() if os.path.isdir(W) else None
        msg = kind = None
        cp = os.path.join(STATE, "check_%s.json" % BRANCH)
        if not rescued and os.path.exists(cp):  # the edit script already judged this exact copy state
            try:
                c = json.load(open(cp))
                if c.get("hash") and c["hash"] == copy_hash():
                    msg, kind = c["msg"], c["kind"]
            except Exception:
                msg = kind = None
        if msg is None:
            msg, kind = judge()
        lr = os.path.join(STATE, "last_reject_%s.txt" % BRANCH)
        if FRESH and msg.startswith("REJECTED: no change") and os.path.exists(lr):
            # the in-branch check already rejected and undid this attempt: report that failure, not "no change"
            msg, kind = open(lr).read().strip() or msg, "reject"
        if FRESH and os.path.exists(lr):
            os.unlink(lr)
        cand = record(msg, kind, rescued)
        if FRESH:
            head = msg.split("\n", 1)[0][:400]
            if msg.startswith("ACCEPTED") or "only non-source/test files changed" in msg:
                open(fin, "w").close()
                print("%s\nReply exactly: FINISHED" % head)
            else:
                sh("git checkout -- .", cwd=W)  # the control's gate also undoes a rejected attempt
                print("%s\nReply exactly: RETRY: %s" % (head, head.replace("REJECTED: ", "", 1)[:300]))
            sys.exit(0)
        note = " (your edits were found outside _c%s and moved into it)" % BRANCH if rescued else ""
        print("%s%s\nGate %s done. Reply DONE (no tool calls)." % (msg.split("\n", 1)[0], note, BRANCH))
    except Exception as e:  # never crash the agent loop
        if FRESH:
            print("REJECTED: GATE_ERROR (%s: %s).\nReply exactly: FINISHED" % (type(e).__name__, e))
        else:
            print("REJECTED: GATE_ERROR (%s: %s).\nGate %s done. Reply DONE (no tool calls)." % (type(e).__name__, e, BRANCH))
