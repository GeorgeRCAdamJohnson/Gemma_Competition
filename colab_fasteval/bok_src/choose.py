"""bok choose: choose one candidate among the three parallel branches and put it in the repo root for submit_patch.

Rule (offline simulation on 3,900 v1.1 attempts, Outputs/_select3_sim.py: best-of-3 13.89 vs single 12.21 per 39 tasks):
1. Gate-ACCEPTED candidates with a non-empty diff; take the largest group of identical diffs (whitespace-insensitive
   +/- lines); ties -> a group with a tests-ran accept, then the earliest finisher.
2. No accepted candidate -> the non-empty candidate with the lowest gate score (fewest new test failures), earliest.
3. A branch that never reached its gate counts as an unverified candidate from its copy's current diff (last resort).
4. Nothing anywhere -> leave the root as it is (it may carry a fixer's stray edit).
Always ends with `Call submit_patch now.`"""
import json
import os
import re
import subprocess
from collections import defaultdict

HARNESS_FILES = {"conftest.py", "pytest.ini", "_swegemma_stubs.py", "sitecustomize.py", "usercustomize.py"}
N = 3


def run(cmd, cwd):
    r = subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True, timeout=120)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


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
            rc, out = run("git rev-parse --show-toplevel", c)
            top = out.strip().splitlines()[0] if rc == 0 and out.strip() else ""
            if top:
                return os.path.dirname(top) if re.search(r"[\\/]_c\d+$", top) else top
        except Exception:
            pass
    return cands[0]


ROOT = find_root()
STATE = os.path.join(os.environ.get("HOME") or "/tmp", ".bok")
os.makedirs(STATE, exist_ok=True)


def base_ref(cwd):
    rc, _ = run("git rev-parse -q --verify _swegemma_baseline >/dev/null 2>&1", cwd)
    return "_swegemma_baseline" if rc == 0 else "HEAD"


def is_test(p):
    b = os.path.basename(p)
    return (b.startswith("test_") or b.endswith("_test.py") or b == "conftest.py"
            or "/tests/" in "/" + p or "/test/" in "/" + p)


def diff_of(cwd, path):
    run("git add -N . >/dev/null 2>&1", cwd)
    rc, names = run("git diff --name-only %s" % base_ref(cwd), cwd)
    files = [n.strip() for n in names.splitlines() if n.strip() and n.strip() not in HARNESS_FILES
             and not os.path.basename(n).startswith(".adk_exec_") and not re.match(r"_c\d+/", n.strip())
             and not is_test(n.strip())]
    if files:
        run("git diff --binary %s -- %s > %s" % (base_ref(cwd), " ".join("'%s'" % f for f in files), path), cwd)
    else:
        open(path, "w").close()
    return os.path.getsize(path)


def norm(path):
    keep = []
    for ln in open(path, errors="replace").read().splitlines():
        if ln.startswith("+++ ") or ln.startswith("--- "):
            keep.append(ln[:4] + ln[4:].strip())
        elif ln[:1] in "+-":
            s = re.sub(r"\s+", "", ln[1:])
            if s:
                keep.append(ln[0] + s)
    return "\n".join(keep)


FEWEST_FILES = False  # H3S arms (builder sets True): tie-break by fewest changed files


def n_files(path):
    try:
        return len(set(re.findall(r"^\+\+\+ b/(\S+)", open(path, errors="replace").read(), re.M))) or 99
    except OSError:
        return 99


def restore_hidden_root():
    """setup.py deleted the root's tracked files so fixers could only edit their copies. Bring them back from the index,
    and remove files fixers created in the root (anything untracked outside the copies that setup did not see)."""
    sp = os.path.join(STATE, "setup.json")
    st = json.load(open(sp)) if os.path.exists(sp) else {}
    if not st.get("hidden"):
        return "root was not hidden"
    rc, out = run("git checkout -f -- :/", ROOT)
    if rc != 0:
        rc, out = run("git checkout -f %s -- ." % st.get("base", "HEAD"), ROOT)
    keep = set(st.get("untracked", []))
    rc2, others = run("git ls-files --others --exclude-standard", ROOT)
    removed = 0
    for p in others.splitlines():
        if p and p not in keep and not re.match(r"_c\d+/", p) and os.path.isfile(os.path.join(ROOT, p)):
            os.unlink(os.path.join(ROOT, p))
            removed += 1
    st["hidden"] = False
    json.dump(st, open(sp, "w"))
    return "root restored (rc %d, %d stray files removed)" % (rc, removed)


def main():
    note = restore_hidden_root()
    cands = []
    for i in range(1, N + 1):
        p = os.path.join(STATE, "cand_%d.json" % i)
        if os.path.exists(p):
            c = json.load(open(p))
        else:
            c = {"branch": i, "verdict": "NONE", "kind": "none", "score": 2000, "t": 9e12, "head": "no gate verdict"}
            c["diff"] = os.path.join(STATE, "late_%d.diff" % i)
            cdir = os.path.join(ROOT, "_c%d" % i)
            c["size"] = diff_of(cdir, c["diff"]) if os.path.isdir(cdir) else 0
        cands.append(c)
    acc = [c for c in cands if c["verdict"] == "ACCEPTED" and c["size"] > 0]
    chosen, why = None, ""
    if acc:
        groups = defaultdict(list)
        for c in acc:
            groups[norm(c["diff"])].append(c)
        best = max(groups.values(), key=lambda g: (len(g), any(c["kind"] == "tests" for c in g), -min(c["t"] for c in g)))
        chosen = sorted(best, key=lambda c: (c["kind"] != "tests", c["t"]))[0]
        why = "accepted, %d of %d accepted candidates agree" % (len(best), len(acc))
        if FEWEST_FILES and len(best) == 1 and len(acc) > 1:
            # tie-break (no two accepted candidates agree): prefer the fix that changes the fewest source files
            # (offline replay of 372 H3-family tie-breaks: the pick touches a gold file 238 -> 260, exactly the gold
            # files 202 -> 228; Outputs/_tiebreak_files.py, _tiebreak_r2.py)
            chosen = sorted(acc, key=lambda c: (n_files(c["diff"]), c["kind"] != "tests", c["t"]))[0]
            why += ", tie broken by fewest files (%d)" % n_files(chosen["diff"])
    else:
        rest = [c for c in cands if c["size"] > 0]
        if rest:
            chosen = min(rest, key=lambda c: (c["score"], c["t"]))
            why = "no accepted candidate; lowest gate score"
    summary = note + " | " + "; ".join("b%d %s %s %dB" % (c["branch"], c["verdict"], c["kind"], c["size"]) for c in cands)
    root_now = os.path.join(STATE, "root_before_select.diff")
    rsize = diff_of(ROOT, root_now)
    if chosen is None:
        print("SELECTED: none (%s); root %s. Call submit_patch now." % (summary, "has edits" if rsize else "is clean"))
        return
    if rsize and open(root_now, "rb").read() == open(chosen["diff"], "rb").read():
        print("SELECTED: branch %d (%s) [%s], already in place. Call submit_patch now." % (chosen["branch"], why, summary))
        return
    if rsize:
        rc, out = run("git apply -R %s" % root_now, ROOT)
        if rc != 0:
            print("SELECTED: kept the root edits (could not reset: %s) [%s]. Call submit_patch now." % (out[-200:], summary))
            return
    rc, out = run("git apply %s" % chosen["diff"], ROOT)
    if rc != 0:
        rc, out = run("git apply --3way %s" % chosen["diff"], ROOT)
    if rc != 0:
        if rsize:
            run("git apply %s" % root_now, ROOT)
        print("SELECTED: branch %d failed to apply (%s); root restored [%s]. Call submit_patch now."
              % (chosen["branch"], out[-200:], summary))
        return
    json.dump({"chosen": chosen, "why": why, "cands": cands}, open(os.path.join(STATE, "selection.json"), "w"))
    print("SELECTED: branch %d (%s) [%s]. Call submit_patch now." % (chosen["branch"], why, summary))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("SELECTED: error %s: %s; root left as is. Call submit_patch now." % (type(e).__name__, e))
